#!/bin/bash
# 双击本文件即可完成 Peko 的「首次启动」。
#
# 为什么要这一步：macOS 会给「从网上下载」的文件打 com.apple.quarantine
# 隔离标记，而 Peko 是 ad-hoc 签名（个人项目，没买 Apple 开发者证书），
# 过不了系统的公证（notarization），直接双击 Peko.app 会被 Gatekeeper 拦。
# 本脚本只做一件事：清掉隔离标记，再启动 Peko。成功一次后，以后直接
# 双击 Peko.app 即可，不用再点本脚本。

cd "$(dirname "$0")" || exit 1

# 找到 .app（可能带架构后缀）
APP=""
for candidate in Peko.app Peko-Intel.app Peko-AppleSilicon.app; do
    if [ -d "$candidate" ]; then APP="$candidate"; break; fi
done
if [ -z "$APP" ]; then
    APP="$(/bin/ls -d ./*.app 2>/dev/null | head -n 1)"
fi

if [ -z "$APP" ]; then
    /usr/bin/osascript -e 'display dialog "没找到 Peko.app。" & return & "请把「首次运行.command」和 Peko.app 放在同一个文件夹里，再双击一次。" buttons {"好"} default button "好" with icon caution' >/dev/null 2>&1 || true
    echo "没找到 Peko.app，请把本脚本和 Peko.app 放在同一个文件夹里再运行。"
    read -r -p "按回车关闭窗口…" _ || true
    exit 1
fi

# 原生弹窗说明接下来要做什么，新用户一眼就懂
/usr/bin/osascript -e 'display dialog "即将解除 macOS 的下载限制并启动 Peko。" & return & return & "这一步只需做一次。" & return & "之后直接双击 Peko.app 就能打开。" buttons {"开始"} default button "开始" with icon note' >/dev/null 2>&1 || true

echo "==> 正在解除系统隔离标记：$APP"
if /usr/bin/xattr -cr "$APP"; then
    echo "    隔离标记已清除"
else
    echo "    清除失败，请手动在「终端」执行：xattr -cr \"$APP\""
fi

echo "==> 正在启动 Peko …"
/usr/bin/open "$APP"

/usr/bin/osascript -e 'display dialog "Peko 已启动。" & return & "以后直接双击 Peko.app 就行。" & return & "这个脚本留着或删掉都可以。" buttons {"好"} default button "好" with icon note' >/dev/null 2>&1 || true

echo ""
echo "如果 Peko 已经出现，这个窗口可以关掉；以后直接双击 Peko.app 就行。"
sleep 1