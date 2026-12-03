"""PetAnim 捕猎物理层单测：只测确定性 part（_mix / note_mouse_speed），
不起 QTimer，不依赖时间。捕猎的动力学数值本身在 test_cat_physics 里覆盖。
"""
import time
import unittest

from peko.ui.pet_anim import (
    EYE_OPEN,
    PetAnim,
    Pose,
)


class PetAnimHuntTests(unittest.TestCase):
    def test_note_mouse_speed_records(self):
        anim = PetAnim()
        anim.note_mouse_speed(3000.0)
        self.assertEqual(anim._mouse_speed, 3000.0)

    def test_note_mouse_speed_resets_idle_timer(self):
        """明显滑动也算活动，打断待机计时。"""
        anim = PetAnim()
        anim._last_key = time.monotonic() - 100.0
        anim.note_mouse_speed(300.0)
        self.assertGreater(anim._last_key, time.monotonic() - 1.0)

    def test_mix_neutral_when_calm(self):
        anim = PetAnim()
        anim._hunt.value = 0.0
        anim._dizzy_t = 0.0
        base = Pose(rot=2.0, dy=1.0, scale=1.05, eye=EYE_OPEN)
        self.assertEqual(anim._mix(base), base)

    def test_mix_hunt_crouches(self):
        """捕猎只压低身体，眼睛保持原状态，不再切成小圆瞳。"""
        anim = PetAnim()
        anim._hunt.value = 0.8
        anim._dizzy_t = 0.0
        out = anim._mix(Pose(dy=-1.0, scale=1.0, eye=EYE_OPEN))
        self.assertEqual(out.eye, EYE_OPEN)   # 眼睛不随捕猎变
        self.assertLess(out.scale, 1.0)       # 压低：缩小
        self.assertGreater(out.dy, -1.0)      # 下沉：dy 变大


if __name__ == "__main__":
    unittest.main()