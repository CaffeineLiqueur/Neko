"""互动面板：BB 鼠的聊天卡片，带小尖角指向宠物。

内容只有两类按钮：
- 和它互动：摸摸头、夸夸它、陪它玩等（会影响心情，但面板上不显示任何数值）；
- 玩一玩：蹦一蹦、绕屏一圈（纯表演，不涉及数值）。
"""

from __future__ import annotations

import sys
from typing import Any, Dict, List, Optional

from PyQt5.QtCore import Qt, QPoint, QRect, QRectF, QPointF, pyqtSignal, QEvent
from PyQt5.QtGui import QPixmap, QPainter, QPainterPath, QColor, QPen, QPolygonF, QLinearGradient
from PyQt5.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .style_kit import tint

PANEL_WIDTH = 300
# 小尖角：宽（伸向宠物）和高
TAIL_WIDTH = 12
TAIL_HEIGHT = 18
# 卡片四周留给投影的透明边
SHADOW = 10
CORNER_RADIUS = 18

CHIP_COLUMNS = 3


def _rounded_pixmap(source: QPixmap, size: int, radius: int) -> QPixmap:
    """把宠物当前画面裁成圆角方图，用作面板头像。"""
    scaled = source.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    canvas = QPixmap(size, size)
    canvas.fill(Qt.transparent)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, size, size), radius, radius)
    painter.setClipPath(path)
    painter.drawPixmap((size - scaled.width()) // 2, (size - scaled.height()) // 2, scaled)
    painter.end()
    return canvas


def _fun_icon(kind: str, color: str, size: int = 48) -> QPixmap:
    """玩法卡片的小图标（2 倍尺寸绘制，显示时按 1/2 缩放更清晰）。"""
    canvas = QPixmap(size, size)
    canvas.fill(Qt.transparent)
    canvas.setDevicePixelRatio(2.0)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color), 1.6)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    painter.setPen(pen)
    s = size / 2.0  # 逻辑坐标：24×24
    if kind == "jump":
        # 一条起跳的弧线 + 落点
        path = QPainterPath(QPointF(3, 20))
        path.quadTo(QPointF(9, -2), QPointF(16, 15))
        painter.drawPath(path)
        # 箭头
        painter.drawLine(QPointF(16, 15), QPointF(11.5, 13.5))
        painter.drawLine(QPointF(16, 15), QPointF(18.5, 18.5))
        painter.drawLine(QPointF(18, 20), QPointF(22, 20))
    else:
        # 绕一圈：圆角框 + 逆时针的箭头
        painter.drawRoundedRect(QRectF(3, 4, 18, 17), 5, 5)
        painter.setBrush(QColor(color))
        painter.setPen(Qt.NoPen)
        painter.drawPolygon(QPolygonF([QPointF(7, 2.5), QPointF(12, 4), QPointF(8.5, 8.5)]))
        painter.setBrush(Qt.NoBrush)
    painter.end()
    return canvas


class ActionCard(QFrame):
    """玩一玩的大卡片按钮：图标 + 标题 + 一句说明。"""

    clicked = pyqtSignal()

    def __init__(self, kind: str, title: str, subtitle: str, parent=None):
        super().__init__(parent)
        self.setObjectName("actionCard")
        self.setProperty("hover", False)
        self.setCursor(Qt.PointingHandCursor)
        self._icon_kind = kind
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 11, 12, 10)
        layout.setSpacing(5)
        # 第一行：主题色圆徽里的图标 + 标题；第二行：一句说明
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)
        self.icon_label = QLabel()
        self.icon_label.setObjectName("iconBadge")
        self.icon_label.setFixedSize(34, 34)
        self.icon_label.setAlignment(Qt.AlignCenter)
        top.addWidget(self.icon_label, 0, Qt.AlignVCenter)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("cardTitle")
        top.addWidget(self.title_label, 0, Qt.AlignVCenter)
        top.addStretch()
        layout.addLayout(top)
        # 说明放在标题下方，左边留出图标的宽度，和标题左对齐
        subtitle_row = QHBoxLayout()
        subtitle_row.setContentsMargins(34 + 8, 0, 0, 0)
        subtitle_row.setSpacing(0)
        self.subtitle_label = QLabel(subtitle)
        self.subtitle_label.setObjectName("cardSubtitle")
        self.subtitle_label.setWordWrap(True)
        subtitle_row.addWidget(self.subtitle_label)
        layout.addLayout(subtitle_row)
        self.apply_theme()

    def apply_theme(self) -> None:
        from .style_kit import palette

        ui = palette()
        self._icon_normal = _fun_icon(self._icon_kind, ui["accent"])
        self._icon_hover = _fun_icon(self._icon_kind, "#fffdf7")
        self.icon_label.setPixmap(self._icon_normal)

    def _set_hover(self, hover: bool) -> None:
        self.setProperty("hover", hover)
        for widget in (self, self.title_label, self.subtitle_label):
            widget.style().unpolish(widget)
            widget.style().polish(widget)
        self.icon_label.setPixmap(self._icon_hover if hover else self._icon_normal)

    def enterEvent(self, event):
        self._set_hover(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._set_hover(False)
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        # 卡片自己处理点击，不交给对话框去拖动
        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.pos()):
            self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


class SectionTitle(QFrame):
    """分区标题：左侧一小段主色竖条 + 文字。"""

    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        bar = QLabel()
        bar.setObjectName("sectionBar")
        bar.setFixedSize(3, 12)
        label = QLabel(text)
        label.setObjectName("sectionLabel")
        layout.addWidget(bar, 0, Qt.AlignVCenter)
        layout.addWidget(label, 0, Qt.AlignVCenter)
        layout.addStretch()


class MoodDialog(QDialog):
    interactionRequested = pyqtSignal(str)
    funRequested = pyqtSignal(str)

    def __init__(self, parent=None, interaction_options: Optional[List[Dict[str, str]]] = None):
        super().__init__(parent)
        self._is_mac = sys.platform == "darwin"
        # macOS 上 Qt.Popup + WA_TranslucentBackground 会崩溃，改用 Tool 窗口
        # 并手动处理点击外部关闭的行为
        if self._is_mac:
            # 与桌宠主窗一致：避免 Qt.Tool（NSPanel）在失焦时被系统隐藏
            self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
            self.setAttribute(Qt.WA_TranslucentBackground, True)
            # 不抢前台，避免部分 macOS/Qt 版本在 activateWindow + 透明无边框时崩溃
            self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        else:
            self.setWindowFlags(Qt.Popup | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
            self.setAttribute(Qt.WA_TranslucentBackground, True)
        self._interaction_options = interaction_options or []
        self._drag_offset: Optional[QPoint] = None
        self._event_filter_installed = False  # 跟踪事件过滤器状态
        self._tail_side: Optional[str] = None  # "left" / "right"：尖角指向宠物的一侧
        self._tail_center_y = SHADOW + 36.0  # 尖角在面板里的纵向位置，对准宠物中心
        self._build_ui()

    # ---------- 外观 ----------
    def _panel_path(self, body: QRect) -> QPainterPath:
        """圆角卡片 + 指向宠物的小尖角。"""
        path = QPainterPath()
        path.addRoundedRect(QRectF(body), CORNER_RADIUS, CORNER_RADIUS)
        if self._tail_side == "left":
            base_x = float(body.left())
            apex_x = base_x - TAIL_WIDTH
        else:
            base_x = float(body.right() + 1)
            apex_x = base_x + TAIL_WIDTH
        top = self._tail_center_y - TAIL_HEIGHT / 2
        bottom = top + TAIL_HEIGHT
        # 尖角底边向卡片内部多压 1px，描边后接缝处不会留线
        inset = 1.0 if self._tail_side == "left" else -1.0
        path.addPolygon(QPolygonF([QPointF(apex_x, (top + bottom) / 2), QPointF(base_x + inset, top), QPointF(base_x + inset, bottom)]))
        path.closeSubpath()
        return path

    def _tail_polygon(self, body: QRect) -> QPolygonF:
        inset = 1.0 if self._tail_side == "left" else -1.0
        if self._tail_side == "left":
            base_x, apex_x = float(body.left()), float(body.left() - TAIL_WIDTH)
        else:
            base_x, apex_x = float(body.right() + 1), float(body.right() + 1 + TAIL_WIDTH)
        top = self._tail_center_y - TAIL_HEIGHT / 2
        bottom = top + TAIL_HEIGHT
        return QPolygonF([QPointF(apex_x, (top + bottom) / 2), QPointF(base_x + inset, top), QPointF(base_x + inset, bottom)])

    def _body_rect(self) -> QRect:
        if self._tail_side == "left":
            return QRect(SHADOW + TAIL_WIDTH, SHADOW, self.width() - SHADOW * 2 - TAIL_WIDTH, self.height() - SHADOW * 2)
        if self._tail_side == "right":
            return QRect(SHADOW, SHADOW, self.width() - SHADOW * 2 - TAIL_WIDTH, self.height() - SHADOW * 2)
        return QRect(SHADOW, SHADOW, self.width() - SHADOW * 2, self.height() - SHADOW * 2)

    def paintEvent(self, event):
        from .style_kit import palette

        ui = palette()
        body = self._body_rect()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        path = self._panel_path(body)
        # 柔和投影：几圈由粗到细、逐渐变淡的描边
        painter.setBrush(Qt.NoBrush)
        for width, alpha in ((18, 0.025), (12, 0.035), (6, 0.05)):
            painter.setPen(QPen(QColor(0, 0, 0, int(255 * alpha)), width))
            painter.drawPath(path)
        painter.setPen(QPen(QColor(ui["border"]), 1))
        # 底色：卡片色到背景色的柔和渐变，避免整块一个颜色显得平
        gradient = QLinearGradient(body.topLeft(), body.bottomRight())
        gradient.setColorAt(0.0, QColor(ui["card"]))
        gradient.setColorAt(1.0, QColor(ui["bg"]))
        painter.setBrush(gradient)
        painter.drawPath(path)
        if self._tail_side:
            painter.setPen(Qt.NoPen)
            painter.drawPolygon(self._tail_polygon(body))
        painter.end()

    def set_tail_side(self, side: Optional[str]) -> None:
        if side not in ("left", "right", None):
            side = None
        if side == self._tail_side:
            return
        self._tail_side = side
        outer = self.layout()
        if outer is not None:
            left = SHADOW + (TAIL_WIDTH if side == "left" else 0)
            right = SHADOW + (TAIL_WIDTH if side == "right" else 0)
            outer.setContentsMargins(left, SHADOW, right, SHADOW)
        self.update()

    def _build_ui(self) -> None:
        container = QFrame(self)
        container.setObjectName("panel")
        container.setFixedWidth(PANEL_WIDTH)
        container.setStyleSheet(self._panel_style())

        outer = QVBoxLayout(self)
        outer.setContentsMargins(SHADOW, SHADOW, SHADOW, SHADOW)
        outer.addWidget(container)

        layout = QVBoxLayout(container)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(10)

        # 头部色带：头像 + 名字 + 关闭
        header_frame = QFrame()
        header_frame.setObjectName("header")
        header = QHBoxLayout(header_frame)
        header.setContentsMargins(10, 9, 6, 9)
        header.setSpacing(10)
        self.avatar_label = QLabel()
        self.avatar_label.setObjectName("avatar")
        self.avatar_label.setFixedSize(50, 50)
        self.avatar_label.setAlignment(Qt.AlignCenter)
        header.addWidget(self.avatar_label, 0, Qt.AlignVCenter)
        text_column = QVBoxLayout()
        text_column.setSpacing(1)
        self.name_label = QLabel("宠物")
        self.name_label.setObjectName("nameLabel")
        self.mood_label = QLabel("")
        self.mood_label.setObjectName("moodLabel")
        self.mood_label.setWordWrap(True)
        text_column.addWidget(self.name_label)
        text_column.addWidget(self.mood_label)
        header.addLayout(text_column, 1)
        self.close_button = QPushButton("×", self)
        self.close_button.setObjectName("closeBtn")
        self.close_button.setCursor(Qt.PointingHandCursor)
        self.close_button.clicked.connect(self.hide)
        header.addWidget(self.close_button, 0, Qt.AlignTop)
        layout.addWidget(header_frame)

        # 和它互动
        layout.addWidget(SectionTitle("和它互动"))
        self.chip_grid = QGridLayout()
        self.chip_grid.setContentsMargins(0, 0, 0, 0)
        self.chip_grid.setHorizontalSpacing(6)
        self.chip_grid.setVerticalSpacing(6)
        layout.addLayout(self.chip_grid)
        index = 0
        for item in self._interaction_options:
            button = QPushButton(item["label"])
            button.setObjectName("chipBtn")
            button.setCursor(Qt.PointingHandCursor)
            button.clicked.connect(lambda checked=False, action_id=item["id"]: self.interactionRequested.emit(action_id))
            self.chip_grid.addWidget(button, index // CHIP_COLUMNS, index % CHIP_COLUMNS)
            index += 1
        for column in range(CHIP_COLUMNS):
            self.chip_grid.setColumnStretch(column, 1)

        # 玩一玩
        layout.addWidget(SectionTitle("玩一玩"))
        fun_row = QHBoxLayout()
        fun_row.setContentsMargins(0, 0, 0, 0)
        fun_row.setSpacing(10)
        self.jump_card = ActionCard("jump", "蹦一蹦", "原地跳三下")
        self.jump_card.clicked.connect(lambda: self.funRequested.emit("jump"))
        self.lap_card = ActionCard("lap", "绕屏一圈", "绕着屏幕跑")
        self.lap_card.clicked.connect(lambda: self.funRequested.emit("lap"))
        fun_row.addWidget(self.jump_card, 1)
        fun_row.addWidget(self.lap_card, 1)
        layout.addLayout(fun_row)

    def _panel_style(self) -> str:
        """互动面板样式：按当前外观主题的 UI 色板生成。"""
        from .style_kit import palette

        ui = palette()
        soft = tint(ui["accent"], 0.10)       # 淡淡的主题色底
        soft_line = tint(ui["accent"], 0.30)  # 主题色描边
        return f"""
    QFrame#panel {{
        background: transparent;
    }}
    QFrame#header {{
        background: {soft};
        border: 1px solid {soft_line};
        border-radius: 14px;
    }}
    QLabel#avatar {{
        background: {ui['card']};
        border: 2px solid {ui['accent']};
        border-radius: 16px;
        padding: 2px;
    }}
    QLabel#nameLabel {{
        color: {ui['ink']};
        font-size: 16px;
        font-weight: 700;
    }}
    QLabel#moodLabel {{
        color: {ui['ink_soft']};
        font-size: 11px;
    }}
    QLabel#sectionBar {{
        background: {ui['accent']};
        border-radius: 1px;
    }}
    QLabel#sectionLabel {{
        color: {ui['ink']};
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton#closeBtn {{
        background: transparent;
        border: none;
        border-radius: 13px;
        color: {ui['ink_soft']};
        font-size: 18px;
        min-width: 26px;
        max-width: 26px;
        min-height: 26px;
        max-height: 26px;
        padding: 0;
    }}
    QPushButton#closeBtn:hover {{
        background: {tint(ui['ink'], 0.08)};
        color: {ui['ink']};
    }}
    QPushButton#chipBtn {{
        background: {soft};
        border: 1px solid {soft_line};
        border-radius: 16px;
        padding: 5px 2px;
        color: {ui['ink']};
        font-size: 12px;
        min-height: 22px;
    }}
    QPushButton#chipBtn:hover {{
        background: {ui['accent']};
        border-color: {ui['accent']};
        color: #fffdf7;
        font-weight: 600;
    }}
    QPushButton#chipBtn:pressed {{
        background: {ui['accent_hover']};
        border-color: {ui['accent_hover']};
    }}
    QFrame#actionCard {{
        background: {ui['card']};
        border: 1px solid {soft_line};
        border-radius: 16px;
    }}
    QFrame#actionCard[hover="true"] {{
        background: qlineargradient(x1: 0, y1: 0, x2: 1, y2: 1, stop: 0 {ui['accent']}, stop: 1 {ui['accent_hover']});
        border-color: {ui['accent_hover']};
    }}
    QLabel#iconBadge {{
        background: {soft};
        border-radius: 17px;
        padding: 5px;
    }}
    QFrame#actionCard[hover="true"] QLabel#iconBadge {{
        background: rgba(255, 253, 247, 0.22);
    }}
    QLabel#cardTitle {{
        color: {ui['ink']};
        font-size: 15px;
        font-weight: 700;
    }}
    QLabel#cardSubtitle {{
        color: {ui['ink_soft']};
        font-size: 11px;
    }}
    QFrame#actionCard[hover="true"] QLabel#cardTitle,
    QFrame#actionCard[hover="true"] QLabel#cardSubtitle {{
        color: #fffdf7;
    }}
"""

    def apply_theme(self) -> None:
        """主题切换后重画样式和图标。"""
        container = self.findChild(QFrame, "panel")
        if container is not None:
            container.setStyleSheet(self._panel_style())
        for card in (self.jump_card, self.lap_card):
            card.apply_theme()
        self.update()

    def set_pet_avatar(self, pixmap: QPixmap) -> None:
        if pixmap is None or pixmap.isNull():
            return
        self.avatar_label.setPixmap(_rounded_pixmap(pixmap, 42, 14))

    def update_view(self, view_data: Dict[str, Any]) -> None:
        self.name_label.setText(view_data.get("pet_name", "宠物"))
        label = str(view_data.get("label") or "").strip()
        self.mood_label.setText(f"{label} · 想玩点什么？" if label else "想玩点什么？")

    def show_at(self, global_pos: QPoint, pet_rect: Optional[QRect] = None) -> None:
        screen = QApplication.desktop().availableGeometry()
        self.adjustSize()
        if pet_rect is not None:
            # 尖角指向宠物：面板放右边时尖角在左侧，放左边时尖角在右侧
            prefer_right_x = pet_rect.right() + 8 - SHADOW - TAIL_WIDTH
            prefer_left_x = pet_rect.left() - 8 - TAIL_WIDTH - PANEL_WIDTH - SHADOW
            panel_width = self.width()
            if prefer_right_x + panel_width - SHADOW <= screen.right() + 1:
                side = "left"
                target_x = prefer_right_x
            elif prefer_left_x + SHADOW >= screen.left():
                side = "right"
                target_x = prefer_left_x
            else:
                side = None
                target_x = pet_rect.center().x() - panel_width // 2
            self.set_tail_side(side)
            target_y = pet_rect.center().y() - self.height() // 2
            # 尖角对准宠物的中心，太靠上/靠下时收进卡片范围内
            lo, hi = float(SHADOW + 30), float(self.height() - SHADOW - 30)
            self._tail_center_y = min(max(float(pet_rect.center().y() - target_y), lo), max(lo, hi))
        else:
            self.set_tail_side(None)
            self._tail_center_y = SHADOW + 36.0
            target_x = global_pos.x() + 12
            target_y = global_pos.y() + 12
        self.update()

        target_x = max(screen.x(), min(target_x, screen.right() - self.width()))
        target_y = max(screen.y(), min(target_y, screen.bottom() - self.height()))
        self.move(target_x, target_y)
        # macOS 上显示时安装事件过滤器
        if self._is_mac and not self._event_filter_installed:
            QApplication.instance().installEventFilter(self)
            self._event_filter_installed = True
        self.show()
        self.raise_()
        if not self._is_mac:
            self.activateWindow()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = event.globalPos() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton and self._drag_offset is not None:
            self.move(event.globalPos() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_offset = None
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def eventFilter(self, obj, event):
        """macOS 上监听全局鼠标点击，点击对话框外部则关闭。"""
        if self._is_mac and self.isVisible():
            if event.type() == QEvent.MouseButtonPress:
                pet = self.parent()
                if pet is not None and isinstance(obj, QWidget):
                    if obj is pet or pet.isAncestorOf(obj):
                        # 点击仍落在桌宠窗口上（含用右键再次呼出面板）：勿当成「点外部」关闭，
                        # 否则会与 show 打架并可能触发闪退。
                        return False
                click_pos = event.globalPos()
                dialog_rect = self.rect()
                dialog_top_left = self.mapToGlobal(dialog_rect.topLeft())
                global_rect = QRect(dialog_top_left, dialog_rect.size())
                if not global_rect.contains(click_pos):
                    self.hide()
                    return True  # 过滤该事件
        return super().eventFilter(obj, event)

    def hideEvent(self, event):
        """隐藏时移除事件过滤器。"""
        if self._is_mac and self._event_filter_installed:
            QApplication.instance().removeEventFilter(self)
            self._event_filter_installed = False
        super().hideEvent(event)
