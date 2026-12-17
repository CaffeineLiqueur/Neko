"""
统一宠物动画帧的尺寸与落点。

问题：各动画的画布虽然一样大，但里面画的角色大小、脚底位置各不相同，
切换动画时角色会突然放大缩小、上下跳动；个别素材画布还不是正方形，
被窗口硬拉后变形。

做法（按 pet_config.json 里引用的帧逐动画处理，未引用的文件不碰）：
1. 量出同一动画所有帧里「非透明像素」的并集外接框，即角色实际占的区域。
2. "scale" 类动画：整体缩放到统一高度 TARGET_H；"keep" 类（带火焰、锅、
   马桶等道具，外接框不代表角色身高）保持原比例。
3. 把外接框的「底边中点」放到同一条地面线上（GROUND_Y），所有动画落脚一致。
   同一动画内各帧使用同一变换，帧与帧之间的跳跃、起伏原样保留。
4. 重新贴到 1000x1000 的透明画布上，画布不再有多余边距。

用法（项目根目录）：
    python tools/normalize_frames.py                     # 处理 pets/BB
    python tools/normalize_frames.py --dry-run           # 只看计划，不改文件
    python tools/normalize_frames.py --preview out.png   # 输出处理前后对比图
    python tools/normalize_frames.py --target-height 700

weather 下的天气素材按等比缩放显示，不在此处理。
原始素材在 git 里，处理结果不满意可 `git checkout -- pets/BB` 回退。
"""
import argparse
import json
import os

from PIL import Image, ImageDraw

CANVAS = 1000          # 输出画布边长
GROUND_Y = 840         # 地面线：所有动画的脚底都对齐到这里（站立/走路素材的原始值附近）
ALPHA_THRESHOLD = 8    # alpha 低于此值视为透明

# 各动画的处理方式：scale = 按角色高度统一缩放；keep = 保持原比例，只对齐落点。
# 带道具的动画用 keep，否则火焰、锅、马桶会把角色算高，缩放后角色反而变小。
# 新增动画时在这里补一行；没写的默认按 scale 处理。
RULES = {
    "angry_fire": "keep",   # 头顶火焰
    "cooking": "keep",      # 厨师帽 + 锅
    "constipated": "keep",  # 马桶
    "sulk": "keep",         # 周围的生气符号
    "lieDown": "keep",      # 躺着，高度天然矮
    "sleep": "keep",        # 被子
}
# 对单个动画的额外缩放系数（在统一缩放之后再乘），用于手工微调。
SCALE_OVERRIDE = {}


def union_bbox(paths):
    """所有帧非透明区域的并集外接框 (left, top, right, bottom)。"""
    box = None
    for p in paths:
        with Image.open(p) as im:
            alpha = im.convert("RGBA").getchannel("A")
        alpha = alpha.point(lambda v: 255 if v > ALPHA_THRESHOLD else 0)
        b = alpha.getbbox()
        if b is None:
            continue
        box = b if box is None else (min(box[0], b[0]), min(box[1], b[1]),
                                     max(box[2], b[2]), max(box[3], b[3]))
    return box


def frame_heights(paths):
    """每一帧各自的外接框高度。"""
    out = []
    for p in paths:
        with Image.open(p) as im:
            alpha = im.convert("RGBA").getchannel("A")
        b = alpha.point(lambda v: 255 if v > ALPHA_THRESHOLD else 0).getbbox()
        if b:
            out.append(b[3] - b[1])
    return out


def plan_animation(name, frame_paths, target_h):
    """返回 (bbox, scale, x0, y0, new_w, new_h)，不改动文件。"""
    rule = RULES.get(name, "scale")
    bbox = union_bbox(frame_paths)
    if bbox is None:
        return None
    w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    # 缩放系数按「单帧角色高度」的中间值算，不能用并集高度：带跳跃的动画
    # 并集会把跳起来的那段也算成身高，整体被放大过头。
    heights = sorted(frame_heights(frame_paths))
    body_h = heights[len(heights) // 2] if heights else h
    scale = (target_h / body_h) if rule == "scale" else 1.0
    scale *= SCALE_OVERRIDE.get(name, 1.0)
    # 缩放后要能完整放进画布，放不下就缩小到刚好放下
    scale = min(scale, (CANVAS - 4) / w, (CANVAS - 4) / h)
    new_w, new_h = max(1, round(w * scale)), max(1, round(h * scale))
    x0 = CANVAS // 2 - new_w // 2      # 水平居中
    y0 = GROUND_Y - new_h              # 底边贴地面线
    return bbox, scale, x0, y0, new_w, new_h


def apply_animation(frame_paths, plan):
    bbox, scale, x0, y0, new_w, new_h = plan
    resample = Image.LANCZOS if scale < 1 else Image.BICUBIC
    for p in frame_paths:
        with Image.open(p) as im:
            crop = im.convert("RGBA").crop(bbox)
        scaled = crop.resize((new_w, new_h), resample)
        canvas = Image.new("RGBA", (CANVAS, CANVAS), (0, 0, 0, 0))
        canvas.paste(scaled, (x0, y0), scaled)
        canvas.save(p)


def collect_jobs(pet_dir, cfg):
    """按配置收集要处理的帧；同一批帧被多个动画引用时只处理一次。"""
    jobs = {}
    for name, anim in cfg.get("animations", {}).items():
        paths = [os.path.join(pet_dir, p) for p in anim.get("frames", [])]
        paths = [p for p in paths if os.path.isfile(p) and "weather" not in p.replace("\\", "/")]
        if paths:
            jobs.setdefault(tuple(sorted(paths)), (name, paths))
    return list(jobs.values())


def write_preview(path, jobs, before):
    """每个动画一行：左=处理前，右=处理后。所有图按同一比例缩略，便于直接比较大小。"""
    T = 150
    sheet = Image.new("RGBA", (2 * T + 150, len(jobs) * (T + 6)), (255, 255, 255, 255))
    d = ImageDraw.Draw(sheet)
    for i, (name, paths) in enumerate(jobs):
        y = i * (T + 6)
        d.text((4, y + T // 2), name, fill=(0, 0, 0, 255))
        sheet.paste(before[name].resize((T, T), Image.LANCZOS), (150, y))
        with Image.open(paths[0]) as im:
            after = im.convert("RGBA").resize((T, T), Image.LANCZOS)
        sheet.paste(after, (150 + T, y))
    sheet.save(path)


def main():
    ap = argparse.ArgumentParser(description="统一宠物动画帧的尺寸与落点")
    ap.add_argument("--pet-dir", default=os.path.join("pets", "BB"), help="宠物包目录")
    ap.add_argument("--target-height", type=int, default=660, help="纯身体动画统一到的角色高度")
    ap.add_argument("--dry-run", action="store_true", help="只打印计划，不改文件")
    ap.add_argument("--preview", help="输出处理前后对比图到该路径")
    args = ap.parse_args()

    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    pet_dir = args.pet_dir if os.path.isabs(args.pet_dir) else os.path.join(root, args.pet_dir)
    with open(os.path.join(pet_dir, "pet_config.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    jobs = collect_jobs(pet_dir, cfg)

    before = {}
    if args.preview:
        for name, paths in jobs:
            with Image.open(paths[0]) as im:
                before[name] = im.convert("RGBA").copy()

    for name, paths in sorted(jobs):
        plan = plan_animation(name, paths, args.target_height)
        if plan is None:
            print(f"[{name}] 没有可见像素，跳过")
            continue
        bbox, scale, x0, y0, w, h = plan
        print(f"[{RULES.get(name, 'scale'):5}] {name:<14} {len(paths):>2} 帧  "
              f"缩放 x{scale:.2f}  角色 {w}x{h}  落点 ({x0},{y0})")
        if not args.dry_run:
            apply_animation(paths, plan)

    if args.preview:
        write_preview(args.preview, sorted(jobs), before)
        print(f"对比图已输出: {args.preview}")


if __name__ == "__main__":
    main()
