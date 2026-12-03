from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLineEdit, QPushButton, QLabel,
    QFrame,
)
from PyQt5.QtGui import QFont
import sys


def _dialog_font():
    """跨平台字体（已收敛到 style_kit.app_font）。"""
    from .style_kit import app_font
    return app_font(14, True)


def _dialog_styles() -> str:
    """对话框样式：按当前外观主题的 UI 色板生成（容器 + 控件）。"""
    from .style_kit import palette
    ui = palette()
    return f"""
    QFrame#dialogContainer {{
        background-color: {ui['card']};
        border: 2px solid {ui['accent']};
        border-radius: 15px;
        padding: 10px;
    }}
    QLineEdit {{
        font-size: 14px;
        border: 1px solid {ui['border']};
        border-radius: 8px;
        padding: 5px;
        background: {ui['card']};
        color: {ui['ink']};
        selection-background-color: {ui['accent']};
    }}
    QLineEdit:focus {{
        border-color: {ui['accent']};
    }}
    QPushButton#sendBtn {{
        font-size: 14px;
        background-color: {ui['accent']};
        color: #ffffff;
        border-radius: 10px;
        padding: 5px 15px;
    }}
    QPushButton#sendBtn:hover {{
        background-color: {ui['accent_hover']};
    }}
    QPushButton#quickBtn {{
        font-size: 12px;
        background-color: {ui['bg']};
        color: {ui['accent']};
        border: 1px solid {ui['accent']};
        border-radius: 8px;
        padding: 3px 10px;
    }}
    QPushButton#quickBtn:hover {{
        background-color: {ui['border']};
    }}
    QLabel#hintLabel {{
        font-size: 11px;
        color: {ui['ink_soft']};
    }}
    QPushButton#closeBtn {{
        font-size: 16px;
        font-weight: 300;
        background: transparent;
        color: {ui['ink_soft']};
        border: none;
        border-radius: 10px;
        padding: 2px 8px;
        min-width: 28px;
        min-height: 28px;
    }}
    QPushButton#closeBtn:hover {{
        background-color: {ui['border']};
        color: {ui['ink']};
    }}
"""


class InputDialog(QDialog):
    def __init__(self, parent, on_submit):
        """
        与宠物对话对话框：四周圆角、右上角 × 关闭。
        """
        super().__init__(parent)
        self._on_submit = on_submit
        self.setWindowTitle("与宠物对话")
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)

        # 圆角容器
        container = QFrame(self)
        container.setObjectName("dialogContainer")
        container.setStyleSheet(_dialog_styles())

        main_layout = QVBoxLayout(container)
        main_layout.setSpacing(10)
        main_layout.setContentsMargins(10, 10, 10, 10)

        # 标题行：左侧标题 + 右侧 × 关闭
        header_layout = QHBoxLayout()
        header_layout.setContentsMargins(0, 0, 0, 4)
        title_label = QLabel("与宠物对话")
        title_label.setFont(_dialog_font())
        try:
            from .style_kit import palette
            title_label.setStyleSheet(f"color: {palette()['ink']};")
        except Exception:
            title_label.setStyleSheet("color: black;")
        header_layout.addWidget(title_label)
        header_layout.addStretch()
        close_btn = QPushButton("×", self)
        close_btn.setObjectName("closeBtn")
        close_btn.setCursor(Qt.PointingHandCursor)
        # 关掉 autoDefault：否则对话框内按 Enter 会被 QDialog 转成「点击默认按钮」，
        # 可能直接关掉窗口而不是发送消息（本文件只让发送按钮当默认按钮）
        close_btn.setAutoDefault(False)
        close_btn.clicked.connect(self.reject)
        header_layout.addWidget(close_btn)
        main_layout.addLayout(header_layout)

        # 输入框
        self.input_field = QLineEdit(self)
        self.input_field.setPlaceholderText("想说的话…")
        self.input_field.setFocusPolicy(Qt.ClickFocus)
        # Enter 直接发送（QLineEdit 只在连了 returnPressed 时才会把回车当提交，
        # 否则回车被输入框吞掉，表现为「只有点发送按钮才有反应」）
        self.input_field.returnPressed.connect(self._submit_by_hotkey)
        main_layout.addWidget(self.input_field)

        # 发送按钮
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        send_btn = QPushButton("发送", self)
        send_btn.setObjectName("sendBtn")
        send_btn.setCursor(Qt.PointingHandCursor)
        send_btn.setAutoDefault(True)
        send_btn.setDefault(True)
        send_btn.clicked.connect(lambda: self.submit_text(on_submit))
        btn_layout.addWidget(send_btn)
        main_layout.addLayout(btn_layout)

        # 将容器铺满对话框
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(container)

        # 仅剩标题行 + 输入框 + 发送按钮，高度收窄
        self.setFixedSize(320, 150)

    def showEvent(self, event) -> None:
        """打开即聚焦输入框，Enter 才能直接落在这条路径上。"""
        super().showEvent(event)
        self.input_field.setFocus(Qt.ActiveWindowFocusReason)

    def _submit_by_hotkey(self) -> None:
        """回车提交：与点击「发送」按钮完全同一条路径。"""
        self.submit_text(self._on_submit)

    def submit_text(self, on_submit=None):
        """
        处理用户输入并调用回调函数。
        """
        text = self.input_field.text().strip()
        callback = on_submit or self._on_submit
        if text and callback:
            callback(self, text)  # 调用回调函数
        self.close()
