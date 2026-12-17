"""
Peko 设置页：导航式设置窗口。

左侧分类导航（模式 / AI / 天气 / 动作参数 / 宠物），右侧对应面板。
- AI：内嵌 AiSettingsPanel（URL / Key / 模型 + 测试连接 + 保存），不再弹窗。
- 动作参数：内嵌 ActionParamsPanel，右侧直接调各动作参数。
- 托盘菜单只保留高频项 + 设置入口；模式 / 摧毁文件 / 安慰我 留在托盘。

后期新增设置项：加一个分类 + 一个面板即可，不影响托盘。
"""
import re
import sys

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QWidget, QLabel, QListWidget,
    QListWidgetItem, QStackedWidget, QPushButton, QLineEdit, QMessageBox,
    QButtonGroup, QScrollArea,
)


def _font_family() -> str:
    """跨平台字体（已收敛到 style_kit.font_family）。"""
    from .style_kit import font_family
    return font_family()


def _build_style(ui: dict) -> str:
    """按外观主题的 UI 色板生成设置页全局样式。"""
    return f"""
    QDialog {{
        background-color: {ui['bg']};
        font-family: '{_font_family()}';
    }}
    QLabel {{ color: {ui['ink']}; font-size: 14px; }}
    QLabel#page_title {{ font-size: 23px; font-weight: 600; color: {ui['ink']}; }}
    QLabel#hint {{ color: {ui['ink_soft']}; font-size: 12px; line-height: 1.5; }}
    QLabel#desc {{ color: {ui['ink_soft']}; font-size: 12px; }}
    QListWidget {{
        background-color: {ui['border']};
        border: none;
        border-radius: 12px;
        padding: 6px;
        outline: 0;
    }}
    QListWidget::item {{
        padding: 12px 18px;
        border-radius: 8px;
        color: {ui['ink']};
        font-size: 14px;
    }}
    QListWidget::item:hover {{ background-color: {ui['bg']}; }}
    QListWidget::item:selected {{
        background-color: {ui['accent']};
        color: {ui['card']};
        font-weight: 600;
    }}
    QWidget#page {{
        background-color: {ui['card']};
        border: 1px solid {ui['border']};
        border-radius: 14px;
    }}
    QPushButton {{
        background-color: {ui['card']};
        border: 1.5px solid {ui['border']};
        border-radius: 10px;
        padding: 10px 24px;
        color: {ui['ink']};
        font-size: 14px;
        font-family: '{_font_family()}';
    }}
    QPushButton:hover {{ background-color: {ui['bg']}; }}
    QPushButton:pressed {{ background-color: {ui['border']}; }}
    QPushButton#primary {{
        background-color: {ui['accent']};
        color: {ui['card']};
        font-weight: 600;
        border: none;
    }}
    QPushButton#primary:hover {{ background-color: {ui['accent_hover']}; }}
    QPushButton:checked {{
        background-color: {ui['accent']};
        color: {ui['card']};
        border-color: {ui['accent']};
        font-weight: 600;
    }}
    QRadioButton {{ color: {ui['ink']}; font-size: 15px; spacing: 8px; }}
    QLineEdit {{
        background-color: {ui['card']};
        border: 1.5px solid {ui['border']};
        border-radius: 8px;
        padding: 9px 12px;
        color: {ui['ink']};
        font-size: 14px;
    }}
    QLineEdit:focus {{ border-color: {ui['accent']}; }}
    QWidget#section {{
        background-color: {ui['bg']};
        border: 1px solid {ui['border']};
        border-radius: 12px;
    }}
    QLabel#section_title {{ font-size: 15px; font-weight: 600; color: {ui['ink']}; }}
    QPushButton#pill {{
        background-color: {ui['card']};
        border: 1.5px solid {ui['border']};
        border-radius: 16px;
        padding: 7px 16px;
        color: {ui['ink_soft']};
        font-size: 13px;
    }}
    QPushButton#pill:hover {{ border-color: {ui['accent']}; color: {ui['ink']}; }}
    QPushButton#pill:checked {{
        background-color: {ui['accent']};
        border-color: {ui['accent']};
        color: {ui['card']};
        font-weight: 600;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 2px 0;
    }}
    QScrollBar::handle:vertical {{
        background-color: {ui['border']};
        border-radius: 4px;
        min-height: 30px;
    }}
    QScrollBar::handle:vertical:hover {{
        background-color: {ui['ink_soft']};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: transparent;
    }}
"""


def _current_style() -> str:
    """设置页全局样式：色板统一走 style_kit.palette（含唯一兜底）。"""
    from .style_kit import palette
    return _build_style(palette())

NAV_ITEMS = ("互动", "AI", "天气", "动作参数", "宠物", "外观")

# 互动页各分段用到的选项，按钮按这个顺序排
_MODE_PILLS = (
    ("自动模式", "_on_auto_mode"),
    ("操控模式", "_on_control_mode"),
    ("跟随鼠标", "_on_follow_mouse_mode"),
    ("分身模式", "_on_clone_mode"),
)


_EMOJI_RE = re.compile(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]")


def _strip_emoji(text: str) -> str:
    """去掉文案里的 emoji：Qt5 在 Windows 上只能画出单色符号，留着反而难看。"""
    return _EMOJI_RE.sub("", text).strip()


class SettingsDialog(QDialog):
    """设置主页面：左侧分类导航 + 右侧面板。传入 TrayIcon 实例。"""

    def __init__(self, tray, parent=None):
        super().__init__(parent)
        self.tray = tray
        self.setWindowTitle("Peko 设置")
        self.resize(920, 620)
        self.setMinimumSize(840, 560)
        self.setStyleSheet(_current_style())
        self._build_pages()
        self.setup_ui()

    # ---------- 工具 ----------
    def _pet(self):
        try:
            return self.tray.registry.current()
        except Exception:
            return None

    def _label(self, text, obj="desc", wrap=True):
        label = QLabel(text, self)
        label.setObjectName(obj)
        label.setWordWrap(wrap)
        return label

    def _page(self):
        page = QWidget(self)
        page.setObjectName("page")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)
        return page, layout

    def _section(self, parent, title: str, desc: str = ""):
        """一个分段卡片（参考 KuroCat 设置页的分组框），返回内部布局。"""
        box = QWidget(parent)
        box.setObjectName("section")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(10)
        head = QLabel(title, box)
        head.setObjectName("section_title")
        layout.addWidget(head)
        if desc:
            layout.addWidget(self._label(desc, "desc"))
        return box, layout

    def _pill_row(self, parent, options, on_pick):
        """一行胶囊按钮，单选。options 是 (文字, 标识) 序列；返回 {标识: 按钮}。"""
        row = QHBoxLayout()
        row.setSpacing(8)
        group = QButtonGroup(parent)
        group.setExclusive(True)
        buttons = {}
        for label, key in options:
            btn = QPushButton(label, parent)
            btn.setObjectName("pill")
            btn.setCheckable(True)
            btn.clicked.connect(lambda _=False, k=key: on_pick(k))
            group.addButton(btn)
            row.addWidget(btn)
            buttons[key] = btn
        row.addStretch(1)
        return row, buttons

    @staticmethod
    def _check_one(buttons, key) -> None:
        """按 key 勾选一个按钮，其余取消；key 为 None 时全部取消。
        互斥按钮组默认不允许把勾选的那个取消，需要先临时关掉互斥。"""
        group = next(iter(buttons.values())).group() if buttons else None
        exclusive = bool(group and group.exclusive())
        if key is None and exclusive:
            group.setExclusive(False)
        for k, btn in buttons.items():
            btn.blockSignals(True)
            btn.setChecked(k == key)
            btn.blockSignals(False)
        if key is None and exclusive:
            group.setExclusive(True)

    # ---------- 构建 ----------
    def _build_pages(self):
        self._pages = {
            "interact": self._build_interact_page(),
            "ai": self._build_ai_page(),
            "weather": self._build_weather_page(),
            "params": self._build_params_page(),
            "pet": self._build_pet_page(),
            "appearance": self._build_appearance_page(),
        }

    def setup_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(26, 22, 26, 20)
        root.setSpacing(16)

        title = QLabel("Peko 设置", self)
        title.setObjectName("page_title")
        root.addWidget(title)

        body = QHBoxLayout()
        body.setSpacing(16)

        self.nav = QListWidget(self)
        self.nav.setFixedWidth(180)
        self.nav.setFocusPolicy(Qt.NoFocus)
        self.nav.currentRowChanged.connect(self._on_nav_changed)
        for label in NAV_ITEMS:
            QListWidgetItem(label, self.nav)
        body.addWidget(self.nav)

        self.stack = QStackedWidget(self)
        for page in self._pages.values():
            self.stack.addWidget(page)
        body.addWidget(self.stack, 1)
        root.addLayout(body, 1)

        self.nav.setCurrentRow(0)
        self._refresh_all()

    def _on_nav_changed(self, row: int):
        if 0 <= row < self.stack.count():
            self.stack.setCurrentIndex(row)

    def _refresh_all(self):
        self._refresh_interact()
        self._refresh_weather()
        self._refresh_pet()
        self._refresh_appearance()

    # ---------- 面板：互动 ----------
    def _build_interact_page(self):
        """模式、敲键盘、跟班、特效集中在这里（原先散落在托盘菜单里）。"""
        page, layout = self._page()
        scroll = QScrollArea(page)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        # 只留竖向滚动：胶囊行本身可伸缩，横向滚动条只会白白占掉一截宽度
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { background: transparent; }")
        inner = QWidget(scroll)
        inner.setObjectName("interact_inner")
        inner.setStyleSheet("#interact_inner { background: transparent; }")
        scroll.setWidget(inner)
        layout.addWidget(scroll, 1)
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(0, 0, 12, 0)
        layout.setSpacing(12)
        layout.addWidget(self._label("互动", "page_title"))
        layout.addWidget(self._label("选择桌宠的行为方式，改动立即生效。"))

        tray = self.tray

        # 移动模式
        box, lay = self._section(inner, "移动模式", "四选一；分身模式会在桌面上多出几只同样的桌宠。")
        row, self.mode_pills = self._pill_row(box, _MODE_PILLS, self._pick_mode)
        lay.addLayout(row)
        layout.addWidget(box)

        # 敲键盘
        box, lay = self._section(inner, "敲键盘", "跟着你的键盘节奏敲键盘；造型可随时更换。")
        self.bongo_btn = QPushButton("开启敲键盘模式", box)
        self.bongo_btn.setObjectName("pill")
        self.bongo_btn.setCheckable(True)
        self.bongo_btn.clicked.connect(self._toggle_bongo)
        lay.addWidget(self.bongo_btn, 0, Qt.AlignLeft)
        from ..core import bongo_modes
        styles = tuple((m.label, m.key) for m in bongo_modes.list_modes())
        row, self.bongo_style_pills = self._pill_row(box, styles, self._pick_bongo_style)
        lay.addLayout(row)
        layout.addWidget(box)

        # 跟班
        box, lay = self._section(inner, "召唤跟班", "叫一只小一号的桌宠跟在身后。")
        from .follower import SCALE_OPTIONS
        opts = (("不召唤", None),) + tuple(SCALE_OPTIONS)
        row, self.follower_pills = self._pill_row(box, opts, self._pick_follower)
        lay.addLayout(row)
        layout.addWidget(box)

        # 特效
        box, lay = self._section(inner, "特效装饰", "挂在桌宠身上的动态特效。")
        from .effects import EFFECTS
        effects = tuple((_strip_emoji(info["name"]), key) for key, info in EFFECTS.items())
        row, self.effect_pills = self._pill_row(box, effects, self._pick_effect)
        lay.addLayout(row)
        layout.addWidget(box)

        # 快捷互动
        box, lay = self._section(inner, "快捷互动")
        row = QHBoxLayout()
        row.setSpacing(10)
        for text, slot in (
            ("安慰我", tray._on_comfort),
            ("摧毁文件…", tray._on_destroy_file),
            ("查看天气", tray._on_weather),
        ):
            btn = QPushButton(text, box)
            btn.clicked.connect(slot)
            row.addWidget(btn)
        row.addStretch(1)
        lay.addLayout(row)
        layout.addWidget(box)
        layout.addStretch(1)
        return page

    def _pick_mode(self, key: str) -> None:
        getattr(self.tray, key)()
        self._refresh_interact()

    def _toggle_bongo(self, checked: bool) -> None:
        self.tray._on_bongo_mode(checked)
        self._refresh_interact()

    def _pick_bongo_style(self, key: str) -> None:
        self.tray._on_bongo_style(key)
        self._refresh_interact()

    def _pick_follower(self, scale) -> None:
        if scale is None:
            self.tray._dismiss_follower()
        else:
            self.tray._on_summon_follower(scale)
        self._refresh_interact()

    def _pick_effect(self, key: str) -> None:
        self.tray._on_set_effect(key)
        self._refresh_interact()

    def _refresh_interact(self) -> None:
        """把托盘里的真实状态同步到这一页的按钮上。"""
        tray = self.tray
        pet = tray.registry.current() if tray.registry else None
        bongo_on = getattr(tray, "_bongo_mode_action", None) is not None and tray._bongo_mode_action.isChecked()
        in_clone = len(getattr(tray, "clone_pets", []) or []) > 0
        if bongo_on:
            mode = None
        elif in_clone:
            mode = "_on_clone_mode"
        elif pet is not None and getattr(pet, "follow_mouse_mode", False):
            mode = "_on_follow_mouse_mode"
        elif pet is not None and getattr(pet, "control_mode", False):
            mode = "_on_control_mode"
        else:
            mode = "_on_auto_mode"
        self._check_one(self.mode_pills, mode)
        self.bongo_btn.blockSignals(True)
        self.bongo_btn.setChecked(bongo_on)
        self.bongo_btn.setText("关闭敲键盘模式" if bongo_on else "开启敲键盘模式")
        self.bongo_btn.blockSignals(False)

        from ..core import bongo_modes
        self._check_one(self.bongo_style_pills, bongo_modes.current_key())

        follower = getattr(tray, "_follower", None)
        active_scale = getattr(follower, "scale", None) if follower is not None and follower.isVisible() else None
        self._check_one(self.follower_pills, active_scale)

        self._check_one(self.effect_pills, tray._get_effect_config())

    # ---------- 面板：AI ----------
    def _build_ai_page(self):
        page, layout = self._page()
        layout.addWidget(self._label("AI 聊天", "page_title"))
        layout.addWidget(self._label("填好 URL / Key / 模型名，桌宠就能陪你聊天、安慰你。"))
        layout.addSpacing(4)
        from .api_settings_dialog import AiSettingsPanel
        self.ai_panel = AiSettingsPanel(page)
        layout.addWidget(self.ai_panel, 1)
        layout.addStretch(0)
        return page

    # ---------- 面板：天气 ----------
    def _build_weather_page(self):
        page, layout = self._page()
        layout.addWidget(self._label("天气", "page_title"))
        layout.addWidget(self._label("播报当前城市天气；也可指定常用城市。"))

        btn_weather = QPushButton("查看天气", self)
        btn_weather.setObjectName("primary")
        btn_weather.clicked.connect(self._show_weather)
        layout.addWidget(btn_weather, 0, Qt.AlignLeft)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.city_edit = QLineEdit(self)
        self.city_edit.setPlaceholderText("输入城市名，如 杭州")
        row.addWidget(self.city_edit, 1)
        btn_city = QPushButton("记住这个城市", self)
        btn_city.clicked.connect(self._remember_city)
        row.addWidget(btn_city)
        layout.addLayout(row)
        layout.addWidget(self._label(
            "IP 自动定位可能不准，手动指定后会以你填的城市为准（一次到位）。", "hint"))
        layout.addStretch(1)
        return page

    def _show_weather(self):
        from .weather_report import report_weather
        pet = self._pet()
        if pet:
            report_weather(pet)

    def _remember_city(self):
        city = self.city_edit.text().strip()
        if not city:
            QMessageBox.warning(self, "提示", "请先输入城市名。")
            return
        try:
            from ..core.weather import WeatherService
            svc = WeatherService()
            msg = svc.set_city_by_user(city)
            QMessageBox.information(self, "已记住", msg)
        except Exception as e:
            QMessageBox.warning(self, "提示", f"设置失败：{e}")

    def _refresh_weather(self):
        try:
            from ..core.weather import WeatherService
            svc = WeatherService()
            city = svc.get_city()
            if city:
                self.city_edit.setText(city)
        except Exception:
            pass

    # ---------- 面板：动作参数 ----------
    def _build_params_page(self):
        page, layout = self._page()
        layout.addWidget(self._label("动作参数", "page_title"))
        layout.addWidget(self._label("用滑动条实时调整帧率、切换间隔、移动速度与大小（可针对单个动作）。"))
        layout.addSpacing(4)
        from .action_params_dialog import ActionParamsPanel
        self.params_panel = ActionParamsPanel(parent=page, pet=self._pet())
        layout.addWidget(self.params_panel, 1)
        return page

    # ---------- 面板：宠物 ----------
    def _build_pet_page(self):
        page, layout = self._page()
        layout.addWidget(self._label("宠物", "page_title"))
        layout.addWidget(self._label("切换当前宠物："))

        self.pet_current = self._label("", "desc")
        layout.addWidget(self.pet_current)

        self.pet_buttons = QVBoxLayout()
        self.pet_buttons.setSpacing(8)
        layout.addLayout(self.pet_buttons)
        layout.addStretch(1)
        return page

    def _refresh_pet(self):
        try:
            from ..core.pet_manager import get_available_pets, get_pet
            pids = get_available_pets()
        except Exception:
            pids = []
        pet = self._pet()
        current_id = ""
        try:
            current_id = pet.pet_package.get("id", "")
        except Exception:
            pass
        self.pet_current.setText(f"当前宠物：{current_id or '未知'}")

        while self.pet_buttons.count():
            item = self.pet_buttons.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        for pid in pids:
            try:
                pkg = get_pet(pid)
                name = pkg.get("name", pid)
            except Exception:
                name = pid
            btn = QPushButton(name, self)
            btn.setEnabled(pid != current_id)
            btn.clicked.connect(lambda _=False, id=pid: self._switch_pet(id))
            self.pet_buttons.addWidget(btn)

    def _switch_pet(self, pet_id: str):
        if self.tray.on_switch_pet:
            try:
                self.tray.on_switch_pet(pet_id)
            except Exception:
                pass
        self._refresh_pet()

    # ---------- 面板：外观 ----------
    def _build_appearance_page(self):
        page, layout = self._page()
        layout.addWidget(self._label("外观", "page_title"))
        layout.addWidget(self._label("切换全局主题：气泡、设置页、对话框、托盘菜单一起换色。"))

        layout.addSpacing(6)
        layout.addWidget(self._label("主题：", "desc"))
        self.bubble_group = QButtonGroup(self)
        self.bubble_group.setExclusive(True)
        theme_row = QHBoxLayout()
        theme_row.setSpacing(8)
        try:
            from ..core import appearance as appearance_mod
            themes = appearance_mod.list_themes()
        except Exception:
            themes = [("pet", "跟随宠物")]
        for key, label in themes:
            btn = QPushButton(label, page)
            btn.setCheckable(True)
            btn.clicked.connect(lambda _=False, k=key: self._apply_theme(k))
            self.bubble_group.addButton(btn)
            theme_row.addWidget(btn)
        theme_row.addStretch(1)
        layout.addLayout(theme_row)
        layout.addWidget(self._label("选择后立即生效并保持；重启后继续使用该主题。", "hint"))

        layout.addStretch(1)
        return page

    def _apply_theme(self, key: str):
        """切换全局主题：持久化 + 刷新设置页自身 + 总线广播 theme_changed。

        宠物气泡与托盘菜单的刷新由各自订阅 core.bus 的 theme_changed 完成，
        新增可主题化组件只需自行订阅，无需再改这里。
        """
        try:
            from ..core import appearance as appearance_mod
            appearance_mod.save_appearance(theme=key)
        except Exception:
            pass
        # 刷新设置页自身配色
        self.setStyleSheet(_current_style())
        # 内嵌面板（AI 表单 / 动作参数）
        for panel in (getattr(self, "ai_panel", None), getattr(self, "params_panel", None)):
            if panel is not None and hasattr(panel, "apply_theme"):
                try:
                    panel.apply_theme()
                except Exception:
                    pass
        # 广播：宠物气泡 + 侧面操作面板 + 托盘菜单各自订阅刷新
        try:
            from ..core.bus import bus
            bus.emit("theme_changed", key)
        except Exception:
            pass

    def _refresh_appearance(self):
        try:
            from ..core import appearance as appearance_mod
            theme = appearance_mod.get_theme()
            themes = appearance_mod.list_themes()
            for i, btn in enumerate(self.bubble_group.buttons()):
                key = themes[i][0] if i < len(themes) else ""
                if key == theme:
                    btn.blockSignals(True)
                    btn.setChecked(True)
                    btn.blockSignals(False)
                    break
        except Exception:
            pass

