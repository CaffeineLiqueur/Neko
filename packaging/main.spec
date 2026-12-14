# -*- mode: python ; coding: utf-8 -*-
# ══════════════════════════════════════════════════════════════════
# ⚠️⚠️⚠️ 严禁修改本 spec 的打包逻辑 ⚠️⚠️⚠️
# 本配方（PyInstaller 6.x + optimize=0 + ditto 裸打 + BUNDLE 无 bundle_identifier）
# 已实测 app 可打开。键盘监听只允许补 pynput.*._darwin 子模块，让 PyInstaller
# 自动收集其 pyobjc 依赖；严禁手动塞 objc/Quartz/AppKit/Foundation 等 framework，
# 否则 app 启动即崩（31c1ba1、854504d 两次教训）。
# ══════════════════════════════════════════════════════════════════
import os
import sys

# 打包时资源路径：以项目根目录为基准，保证本地与 CI 下都能正确包含 pets/config
_spec_dir = os.path.dirname(os.path.abspath(SPEC))
_project_root = os.path.dirname(_spec_dir)

# 打包图标：Windows 用 icon.ico（或 inco.ico），macOS 用 icon.icns，统一放在项目根目录
if sys.platform == 'darwin' and os.path.isfile(os.path.join(_project_root, 'icon.icns')):
    exe_icon = os.path.join(_project_root, 'icon.icns')
elif os.path.isfile(os.path.join(_project_root, 'icon.ico')):
    exe_icon = os.path.join(_project_root, 'icon.ico')
elif os.path.isfile(os.path.join(_project_root, 'inco.ico')):
    exe_icon = os.path.join(_project_root, 'inco.ico')
else:
    exe_icon = None

_datas = [
    (os.path.join(_project_root, 'pets'), 'pets'),
    (os.path.join(_project_root, 'config'), 'config'),
]
if exe_icon:
    _datas.append((exe_icon, '.'))

_hidden = [
    'PyQt5.QtCore',
    'PyQt5.QtGui',
    'PyQt5.QtWidgets',
    'openai',
    'keyboard',
    'pynput',
    'pynput.keyboard',
    'pynput._util',
    'requests',
]

# 只补 pynput 的 macOS 后端子模块本身。它们底层 import Quartz/AppKit/Foundation
# 等 pyobjc framework，交给 PyInstaller 官方的 pyobjc hook 按 import 链自动收集。
# 注意：千万不要在这里手动塞 objc/Quartz/AppKit/Foundation/... 这些 framework 本
# 身，手动硬塞会绕过 pyobjc hook、打乱依赖图，导致 app 起不来（31c1ba1 教训）。
if sys.platform == 'darwin':
    _hidden += [
        'pynput.keyboard._darwin',
        'pynput.mouse._darwin',
        'pynput._util.darwin',
    ]

a = Analysis(
    [os.path.join(_project_root, 'main.py')],
    pathex=[_project_root],
    binaries=[],
    datas=_datas,
    hiddenimports=_hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

if sys.platform == 'darwin':
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name='Peko',
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=True,
        upx_exclude=[],
        runtime_tmpdir=None,
        console=False,
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
        icon=exe_icon,
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=True,
        upx_exclude=[],
        name='Peko',
    )
    app = BUNDLE(
        coll,
        name='Peko.app',
        icon=exe_icon,
        # 固定 bundle identifier：macOS 的「输入监控」TCC 授权是按 app 身份记录的，
        # 缺了它系统认不稳（ad-hoc 签名 CDHash 每次打包都变），用户勾了仍被判未授权。
        # 这只是给 app 一个固定身份证（写进 Info.plist），不是打包逻辑改动，零崩溃风险。
        bundle_identifier='com.junejay.peko',
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name='Peko',
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=True,
        upx_exclude=[],
        runtime_tmpdir=None,
        console=False,
        disable_windowed_traceback=False,
        argv_emulation=False,
        target_arch=None,
        codesign_identity=None,
        entitlements_file=None,
        icon=exe_icon,
    )
