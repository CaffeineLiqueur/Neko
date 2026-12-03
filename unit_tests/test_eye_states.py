"""眼睛状态绘制的冒烟测试：每个 eye 状态画一遍不崩，且确实落笔。

眼睛绘制是纯 QPainter，不起窗口，用离屏 QImage 接住即可。
"""
import unittest

from PyQt5.QtCore import Qt
from PyQt5.QtGui import QImage, QPainter
from PyQt5.QtWidgets import QApplication

from peko.core.bongo_modes import get_mode
from peko.ui.bongo import BongoRenderer
from peko.ui.pet_anim import (
    EYE_BLINK,
    EYE_CLOSED,
    EYE_HALF,
    EYE_OPEN,
    EYE_WIDE,
    Pose,
)

_app = QApplication.instance() or QApplication([])

# 和 test_bongo_layout 一致：造型必须写死，否则读用户托盘里的选择。
_MODE = get_mode("paws")


def _paint_eyes(eye: str) -> QImage:
    r = BongoRenderer(mode=_MODE)
    r.set_pose(Pose(eye=eye))
    img = QImage(int(r.canvas_w), int(r.canvas_h), QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    painter = QPainter(img)
    r._paint_eyes(painter)
    painter.end()
    return img


def _has_opaque(img: QImage) -> bool:
    for y in range(img.height()):
        for x in range(img.width()):
            if img.pixelColor(x, y).alpha() > 0:
                return True
    return False


class EyeRenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = BongoRenderer(mode=_MODE)
        cls.r.set_pose(Pose(eye=EYE_OPEN))

    def test_body_valid_and_two_eye_boxes(self):
        self.assertTrue(self.r._body.isValid())
        self.assertEqual(2, len(self.r._eye_boxes()))

    def test_all_eye_states_paint_without_crash(self):
        for eye in (EYE_OPEN, EYE_BLINK, EYE_HALF, EYE_CLOSED, EYE_WIDE):
            _paint_eyes(eye)  # 抛异常就是失败

    def test_open_repaints_eyes(self):
        """EYE_OPEN 也会重绘：复刻原眼珠（竖椭圆 + 上缘高光），不再直接吃
        原素材——这样瞳孔才能随视线偏移。"""
        self.assertTrue(_has_opaque(_paint_eyes(EYE_OPEN)))


if __name__ == "__main__":
    unittest.main()