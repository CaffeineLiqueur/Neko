# KuroCat 行为移植开发计划

范围：BB 鼠键盘模式的交互与行为升级。KuroCat-Workshop（网页皮肤工坊）不在本计划内。
基线：Peko 当前实现，16,699 行 Python，Qt 单套跨平台。

## 0. 结论摘要

1. 不重构。现有渲染能力（`QSvgRenderer` 按元素渲染、`QPainter` 位图合成、`EYE_BOXES` 程序化重绘眼睛）足以承载 KuroCat 全部行为，缺的是物理层与判定层。
2. 四个行为里「没人理就睡」已经具备。`pet_anim.py` 已有 `typing → idle(1.5s) → sleepy(16s)` 状态链，只需补阈值与分级。
3. 核心四个行为不需要生成任何素材。眼睛是代码画的（5 种状态），身体姿态靠 `Pose.rot/dy/scale`，拎后颈靠窗口跟随加旋转弹簧。
4. Seedream 的定位是做新皮肤，不是修补 BB 鼠。用 `layer_decomposition` 把设计稿拆成 1 底图 + N 透明层，再走矢量化落地。这是独立阶段 P4，不阻塞行为开发。

## 1. 现状盘点

| KuroCat 能力 | Peko 现状 | 缺口性质 |
|---|---|---|
| 视线跟随 | 无，`Pose` 没有 gaze 字段 | 物理 + 绘制，无素材 |
| 捕猎（速度阈值 + 能量积分） | 无 | 物理 + 交互，无素材 |
| boba 圆瞳 / 螺旋眼 | `_paint_eyes` 已有五态 | 绘制分支，无素材 |
| 摸头（悬停位移积分） | 左键按下即整窗拖动 | 判定改造，无素材 |
| 拎后颈（悬挂摆动） | 整窗拖动，无姿态 | 判定 + 弹簧，无素材 |
| 困倦 / 团成球 | 已有 sleepy（16s 闭眼 + z） | 阈值与姿态微调 |
| 耳朵收拢 / 尾巴甩 | body.svg 是整块描摹路径，无独立组 | 需要素材 |

关键代码事实：

- `Pose` 是 frozen dataclass，只有 `rot / dy / scale / eye / bubble / bub` 六个字段，`_tick` 里靠 `pose != self._pose` 决定是否重绘。
- 眼睛用脸灰覆盖后重画，`EYE_BOXES` 是量出来的归一化比例，不依赖素材分层。
- `body.svg` 里 `head` 组是空的，27 条 path 全在 `body` 组，主轮廓从耳朵连到脚。独立头、耳、尾在现有素材上做不出来。

## 2. 素材策略

| 需求 | 手段 | 是否用 Seedream |
|---|---|---|
| 眼睛神态（含 boba、螺旋眼、笑眼） | 扩展 `_paint_eyes` 分支 | 否 |
| 视线跟随 | 眼珠相对眼眶平移，复用现有绘制 | 否 |
| 身体压低 / 团球 / 拎起倾斜 | `Pose` 加字段 + 弹簧 | 否 |
| 耳朵收拢、尾巴甩动 | 覆盖式透明 PNG 叠加 | 可选，风险高（露原图描边） |
| 全新宠物皮肤 | 生成设计稿 → 拆层 → 矢量化 | 是，主力用途 |

覆盖式叠加的风险：眼睛能覆盖是因为周围是纯色脸灰（`FACE_GRAY`）；耳朵和尾巴的边缘是描边加透明背景，叠加会露出原图轮廓，只有重新设计整只宠物才能解决。

## 3. 分阶段计划

### P0 物理内核（1 个新文件 + 1 个测试文件，约 180 + 120 行）

新建 `peko/ui/cat_physics.py`，纯 Python，不 import Qt。

- `Spring1D` / `Spring2D`：半隐式欧拉，默认刚度 260、阻尼 22，带吸附规则（`abs(target-value) < 1e-5 and abs(vel) < 1e-4` 时直接归位），否则无法收敛到静止、帧率降不下来。
- `step(dt)` 入口做 dt 夹取（0~0.15）与子步拆分（`dt > 1/28` 时拆最多 4 步，每步上限 1/30），保证掉帧时动画速度不变。
- 通道常量表集中在此文件，包含捕猎、拎后颈、视线、睡意的阈值与弹簧参数。

验收：`unit_tests/test_cat_physics.py` 纯函数测试，`pytest` 可跑，覆盖收敛、超调、dt 抖动、子步等价性。

### P1 交互判定（改 `peko/ui/pet.py`，约 120 行）

- `mousePressEvent`（860 行）改为两段式：先记 `press_pos` 与时间，启动 150ms 单次定时器；位移超过 5px 或超时才转入窗口拖动。
- 判定命中区域：头部上半区（画布 0.18~0.55 高度，水平居中 0.6 宽度）为「摸头 / 拎后颈」候选，其余区域直接拖动。
- `mouseMoveEvent`（876 行）：摸头分支把位移增量喂给 `pet_energy`，拎后颈分支把 `dx/dy` 喂给 `scruff_swing`。
- `mouseReleaseEvent`（882 行）：放下时给 `drop_timer = 0.16`，注入一次向下冲击（`dy` 速度负向、`scale` 瞬时收缩）。
- 复用 `_auto_actions.resume()` 作为活动时间戳来源，喂给睡意通道。

验收：手抖 2px 不再拖走窗口；按住不动 150ms 进摸头；按下即拖仍能正常移动。

### P2 姿态与表情接线（改 `peko/ui/pet_anim.py` + `peko/ui/bongo.py`，约 150 行）

- `Pose` 增加 `gaze_x / gaze_y / hunt / scruff_tilt / pet_smile` 五个字段，保持 frozen 语义。
- `PetAnim._sample` 之后接一层 `PoseMixer`：关键帧表输出的数值字段作为底座，弹簧通道叠加在上面，输出最终 Pose。
- 新增两个眼睛状态：`EYE_HUNT`（放大的圆瞳，瞳孔占比 0.9）与 `EYE_DIZZY`（螺旋线，用 `QPainterPath.arcTo` 叠两圈），在 `_paint_eyes` 追加分支。
- 视线跟随在 `_paint_eyes` 里实现：瞳孔按 `gaze_x/gaze_y` 平移，幅度限制在眼眶内 35%。
- 捕猎姿态映射：`hunt` 乘到 `scale`（-4%）、`dy`（-3px）、爪子摆幅、呼吸周期（70ms → 45ms）。

注意：加弹簧字段后 `pose != self._pose` 会每帧成立，这正是需要的行为（动画期间本就该逐帧重绘），但静止时必须靠 P0 的吸附规则收敛回相同值，否则定时器永远停不下来。

### P3 帧率与功耗（改 `peko/ui/bongo.py`，约 80 行）

- `PawMotion.FRAME_MS = 16`（836 行）改为动态间隔，新增 `_desired_interval()`：
  - 不可见或全屏遮挡 → 250ms
  - 有按键 / 鼠标位移 / 任一弹簧未收敛 / 拖动后 2.5s 内 → 16ms
  - 睡意大于 0.5 → 100ms
  - 其余 → 50ms
- 定时器改为 `setInterval` 动态重排，不要新建多个 QTimer。
- `MouseTracker`（25ms）在无位移时跳过 emit，避免空转唤醒重绘。

验收：静止 10 分钟，任务管理器 CPU 占用相比基线下降，且动起来时手感无差别。

### P4 素材（可选，独立排期）

- 用 Seedream 生成新皮肤设计稿 → `layer_decomposition` 拆层 → 取 `body` 层走 `trace_body.py` 矢量化 → 按现有元素约定落地。
- 只有这一步需要外部 API 与美术判断，且不影响 P0~P3 的验收。

## 4. Seedream 素材生成流程（P4 展开）

能力边界（已确认）：文生图、图生图、`layer_decomposition`（1 张底图 + 最多 16 个透明 PNG 图层，带 `name` / `bounding_box` / `z_index`）、透明背景、普通生成 2K。

### 4.1 能做的三件事

1. 新皮肤设计稿：`--prompt` 描述风格与构图，`--size 2K`，`--background transparent`。适合一次性出整套形象。
2. 现有形象拆层：把 `body.svg` 用 `QSvgRenderer` 渲染成 2 倍 PNG（透明底），喂 `--layer_decomposition true`，拿回分层结果，检查 `name` 是否命中 `body / head / eyes / ears / tail / paws`。
3. 单件补件：针对耳朵、尾巴这类缺失部件，以现有图作参考图做图生图，只保留目标部件、其余全透明。

### 4.2 不能做的

拆开现有 `body.svg` 的整块 path。描摹路径的拓扑在 SVG 里是连续的，图像拆层拿到的是位图遮罩，无法反向裁切矢量路径。所以「给 BB 鼠加一只能动的耳朵」这件事，靠拆层做不到，只能重新设计整只形象。

### 4.3 落地步骤

1. 用 `scripts/preview_pet_anim.py` 的渲染路径把目标素材输出为 2 倍透明 PNG（避免直接截图，带窗口底色）。
2. 调 `layer_decomposition`，落地前先 `--dry-run` 确认请求体。
3. 从返回的图层里挑出需要的层，按 `bounding_box` 写进 SVG 骨架：`<image>` 的 `x/y/width/height` 必须精确等于部件外沿，透明矩形 `<rect fill="none">` 负责给 `boundsOnElement` 供 bbox。
4. 若走矢量化，用 `scripts/trace_body.py`（vtracer），输出后核对 `EYE_BOXES` 比例是否需要重量。
5. 视觉验收：叠加层与原图边缘误差控制在 1px 内，键帽高亮与爪落点不受影响。

### 4.4 成本判断

这套流程的成本不在 API 调用，在矢量化后的接缝处理与比例重量。仅当确实需要新形象时才走 P4，不要为了"补齐耳朵"去做一次全身重绘。

## 5. 回归与测试

现有 17 个测试文件可直接复用，重点关注 `test_bongo_controller.py` / `test_bongo_modes.py` / `test_pet_bond.py`。

新增：

| 文件 | 覆盖 |
|---|---|
| `unit_tests/test_cat_physics.py` | 弹簧收敛、超调、吸附归位、子步等价性 |
| `unit_tests/test_interaction_judge.py` | 两段式判定、命中分区、摸头积分 |
| `unit_tests/test_frame_pacing.py` | `_desired_interval()` 分支组合 |

手工回归清单：手抖不拖窗、按住 150ms 进摸头、快甩进捕猎、甩太久进眩晕、45 秒后困、任意输入即醒、拖动放下有回弹、静止 CPU 下降。

## 6. 里程碑

| 里程碑 | 内容 | 判定 |
|---|---|---|
| M0 | 本计划评审通过 | 拍板 |
| M1 | P0 完成 | `pytest unit_tests/test_cat_physics.py` 全绿 |
| M2 | P1 + P2 完成 | 四个行为肉眼可见，且不破坏现有键盘模式 |
| M3 | P3 完成 | 静止 CPU 占用低于基线，动态手感不变 |
| M4 | P4（可选） | 新形象可切换，比例与命中区正确 |

## 7. 风险

| 风险 | 影响 | 应对 |
|---|---|---|
| 弹簧全通道接入导致每帧重绘 | CPU 不降反升 | 严格实现吸附归位；只在需要时启动 P3 |
| `Pose` 加字段破坏 frozen 语义 | 缓存失效、表情错位 | 新增字段全部有默认值，构造仍走关键字 |
| 两段式判定改坏拖窗 | 桌宠无法移动 | 保留「超过 5px 立即转拖动」的快速路径 |
| 素材拆层后比例漂移 | 眼睛/爪子错位 | 以 `EYE_BOXES` 为基准重新取样，不靠肉眼 |
| Qt 定时器精度抖动 | 弹簧震荡 | 全部走 `step(dt)` 真实 delta，不用固定步长 |
