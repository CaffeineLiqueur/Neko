"""cat_physics 物理内核单测：纯函数，不实例化 Qt 窗口。

测四点：
1. 弹簧半隐式欧拉能收敛、能被吸附归位；
2. 子步拆分规则（1/28 阈值、4 步上限、dt 夹取）；
3. 子步推进与手动拆分结果一致（掉帧时运动速度不变）；
4. 通道常量表自洽（阈值单调、参数为正）。
"""
import unittest

from peko.ui.cat_physics import (
    DEFAULT_SPRING,
    DIZZY,
    DIZZY_FROM_HUNT,
    DIZZY_SPIRAL,
    DIZZY_STARS,
    GAZE,
    HUNT,
    HUNT_DECAY,
    HUNT_SPAN,
    HUNT_SPEED,
    MAX_DT,
    PET_DECAY_DELAY,
    PET_ENERGY_CAP,
    PET_HEAD_BONUS,
    PET_SMILE_AT,
    SCRUFF,
    SLEEP_SPAN,
    SLEEP_START,
    SLEEP_YAWN,
    SLEEP_Z_AT,
    SNAP_POS,
    SNAP_VEL,
    Spring1D,
    Spring2D,
    hunt_dynamics,
    step_channels,
    substeps,
)


class Spring1DTests(unittest.TestCase):
    def test_default_params_converge(self):
        """默认 260/22 追 0 -> 1，反复小步应收敛到目标。"""
        s = Spring1D(stiffness=DEFAULT_SPRING.stiffness, damping=DEFAULT_SPRING.damping)
        s.target = 1.0
        for _ in range(2000):
            s.step(1.0 / 60.0)
        self.assertAlmostEqual(s.value, 1.0, places=4)
        self.assertTrue(s.converged())

    def test_step_moves_toward_target(self):
        s = Spring1D()
        s.target = 1.0
        s.step(1.0 / 60.0)
        self.assertGreater(s.value, 0.0)
        self.assertLess(s.value, 1.0)

    def test_underdamped_overshoots(self):
        """阻尼很小时会冲到目标另一侧，这是「弹簧感」的来源。"""
        s = Spring1D(stiffness=260.0, damping=2.0)
        s.target = 1.0
        peak = 0.0
        for _ in range(120):
            s.step(1.0 / 240.0)
            peak = max(peak, s.value)
        self.assertGreater(peak, 1.0)

    def test_settle_snaps_to_target(self):
        """settle 立即归位，状态被强制打断时用。"""
        s = Spring1D()
        s.target = 3.0
        s.step(0.01)
        s.settle()
        self.assertEqual(s.value, 3.0)
        self.assertEqual(s.velocity, 0.0)

    def test_snap_when_close_and_slow(self):
        """几乎到位且几乎静止时，一步之后应被吸附到精确目标。"""
        s = Spring1D()
        s.target = 1.0
        s.value = 1.0 - SNAP_POS * 0.5
        s.velocity = SNAP_VEL * 0.5
        s.step(1.0 / 60.0)
        self.assertEqual(s.value, 1.0)
        self.assertEqual(s.velocity, 0.0)

    def test_converged_false_while_moving(self):
        s = Spring1D()
        s.target = 1.0
        self.assertFalse(s.converged())

    def test_noop_when_already_at_target(self):
        s = Spring1D()
        s.step(0.01)
        self.assertEqual(s.value, 0.0)
        self.assertEqual(s.velocity, 0.0)


class Spring2DTests(unittest.TestCase):
    def test_sets_target_and_converges(self):
        g = Spring2D(stiffness=GAZE.stiffness, damping=GAZE.damping)
        g.target = (0.4, -0.2)
        for _ in range(2000):
            g.step(1.0 / 60.0)
        self.assertAlmostEqual(g.value[0], 0.4, places=4)
        self.assertAlmostEqual(g.value[1], -0.2, places=4)
        self.assertTrue(g.converged())

    def test_axes_independent(self):
        g = Spring2D()
        g.target = (1.0, 0.0)
        for _ in range(500):
            g.step(1.0 / 60.0)
        self.assertGreater(abs(g.value[0]), abs(g.value[1]))


class SubstepTests(unittest.TestCase):
    def test_small_dt_is_single_step(self):
        self.assertEqual(substeps(1.0 / 60.0), 1)
        # 正好等于 1/28 时还不拆（严格大于才拆）
        self.assertEqual(substeps(1.0 / 28.0), 1)

    def test_large_dt_splits(self):
        self.assertEqual(substeps(0.1), 3)   # ceil(0.1*30)=3

    def test_substeps_capped_at_four(self):
        self.assertEqual(substeps(1.0), 4)   # ceil(30)=30 -> min(4,30)

    def test_step_channels_clamps_dt(self):
        """挂起恢复后的 1 秒帧，推进结果应和喂 0.15 完全一致。"""
        s = Spring1D()
        s.target = 1.0
        step_channels([s], 1.0)

        t = Spring1D()
        t.target = 1.0
        step_channels([t], MAX_DT)

        self.assertEqual(s.value, t.value)
        self.assertEqual(s.velocity, t.velocity)

    def test_step_channels_matches_manual_substeps(self):
        """拆子步推进 == 手动按同样步数推进，掉帧不会改运动速度。"""
        a = Spring1D(stiffness=HUNT.stiffness, damping=HUNT.damping)
        b = Spring1D(stiffness=HUNT.stiffness, damping=HUNT.damping)
        for s in (a, b):
            s.target = 1.0
        total = 0.1
        n = substeps(total)
        for _ in range(n):
            b.step(total / n)
        step_channels([a], total)
        self.assertEqual(a.value, b.value)
        self.assertEqual(a.velocity, b.velocity)

    def test_zero_and_negative_dt_noop(self):
        s = Spring1D()
        s.target = 1.0
        step_channels([s], -0.5)
        self.assertEqual(s.value, 0.0)
        step_channels([s], 0.0)
        self.assertEqual(s.value, 0.0)


class ChannelConstantTests(unittest.TestCase):
    def test_spring_params_positive(self):
        for params in (HUNT, DIZZY, GAZE, SCRUFF, DEFAULT_SPRING):
            self.assertGreater(params.stiffness, 0.0)
            self.assertGreater(params.damping, 0.0)

    def test_hunt_values_positive(self):
        self.assertGreater(HUNT_SPEED, 0.0)
        self.assertGreater(HUNT_SPAN, 0.0)
        self.assertGreater(HUNT_DECAY, 0.0)

    def test_sleep_thresholds_monotonic(self):
        self.assertLess(SLEEP_YAWN, SLEEP_START)
        self.assertGreater(SLEEP_SPAN, 0.0)
        self.assertGreater(SLEEP_Z_AT, 0.0)

    def test_dizzy_thresholds_monotonic(self):
        self.assertGreater(DIZZY_FROM_HUNT, 0.0)
        self.assertLess(DIZZY_STARS, DIZZY_SPIRAL)

    def test_pet_thresholds_consistent(self):
        self.assertGreater(PET_ENERGY_CAP, PET_HEAD_BONUS)
        self.assertGreater(PET_SMILE_AT, 0.0)
        self.assertLess(PET_SMILE_AT, 1.0)
        self.assertGreater(PET_DECAY_DELAY, 0.0)


class HuntDynamicsTests(unittest.TestCase):
    def _hunt(self):
        return Spring1D(stiffness=HUNT.stiffness, damping=HUNT.damping)

    def test_fast_mouse_charges_hunt(self):
        h = self._hunt()
        for _ in range(40):
            hunt_dynamics(h, 0.0, speed=3000.0, dt=1.0 / 40.0)
        self.assertGreater(h.value, 0.3)

    def test_slow_mouse_decays_hunt(self):
        h = self._hunt()
        for _ in range(40):
            hunt_dynamics(h, 0.0, speed=3000.0, dt=1.0 / 40.0)
        before = h.value
        for _ in range(80):
            hunt_dynamics(h, 0.0, speed=0.0, dt=1.0 / 40.0)
        self.assertLess(h.value, before)

    def test_glimpse_not_overreacting(self):
        """快甩一下（一帧）只是轻微警觉，不能一下拉满。"""
        h = self._hunt()
        hunt_dynamics(h, 0.0, speed=4000.0, dt=1.0 / 40.0)
        self.assertLess(h.value, 0.2)

    def test_sustained_hunt_accumulates_dizzy(self):
        h = self._hunt()
        dizzy = 0.0
        # 高速持续 1 秒，hunt 应该越过阈值，dizzy 开始累计
        for _ in range(40):
            dizzy = hunt_dynamics(h, dizzy, speed=4000.0, dt=1.0 / 40.0)
        self.assertGreater(dizzy, 0.0)

    def test_dizzy_drains_fast_when_hunt_drops(self):
        h = self._hunt()
        dizzy = 3.0
        for _ in range(80):  # 泄速率 dt*2 = 0.05/步，80 步泄 4.0 足够清零
            dizzy = hunt_dynamics(h, dizzy, speed=0.0, dt=1.0 / 40.0)
        self.assertEqual(dizzy, 0.0)
        # 而后 hunt 也泄到接近 0
        self.assertLess(h.value, 0.05)

    def test_from_threshold_to_eye_state(self):
        """hunt 越过 DIZZY_FROM_HUNT 就该切圆瞳 / 眩晕，衔接 PetAnim._mix。"""
        h = self._hunt()
        dizzy = 0.0
        for _ in range(400):  # 10 秒连续追着甩，够攒到冒星
            dizzy = hunt_dynamics(h, dizzy, speed=4000.0, dt=1.0 / 40.0)
        self.assertGreater(h.value, DIZZY_FROM_HUNT)
        self.assertGreater(dizzy, DIZZY_STARS)


if __name__ == "__main__":
    unittest.main()