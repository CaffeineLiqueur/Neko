"""玩一玩：蹦一蹦、绕屏一圈。

这类互动不改变任何数值，回报纯粹是画面和一句话。
序列帧里没有跳跃和跑圈的素材，所以：
- 蹦一蹦：窗口本身沿抛物线上下移动，起跳压扁、落地再压扁，由弹簧弹回；
- 绕屏一圈：先下到底边，顺时针沿底边向左、左边向上、顶边向右、右边向下跑一圈，最后回到出发位置。
两者都复用「临时冻结走路位移、用动画驱动位置」的做法（与 destroy_show 相同）。
"""
from typing import Callable, Dict, Optional, Tuple

from PyQt5.QtCore import QPoint, QRect, QTimer, QVariantAnimation, Qt
from PyQt5.QtGui import QPixmap, QPixmapCache, QTransform
from PyQt5.QtWidgets import QApplication

JUMP_COUNT = 3
JUMP_DURATION_MS = 460
JUMP_GAP_MS = 90                  # 两次跳跃之间落地停顿
JUMP_HEIGHT_RATIO = 0.55          # 最高跳到身体高度的 55%
JUMP_MIN_HEIGHT_PX = 24.0
TAKEOFF_SQUASH = 0.82             # 起跳前蹲一下
LAND_SQUASH = 0.70                # 落地压扁
JUMP_STAR_MS = 1200               # 最后一次落地冒星星的时长

LAP_PX_PER_SECOND = 900
LAP_MIN_LEG_MS = 120
LAP_STATE = "walk_left"           # 全程只用朝左的动作图，拐角靠旋转图片转向
# 从底边出发顺时针跑一圈，每个拐角图片向右转 90°。Qt 的 rotate(90) 把「朝左」转成「朝上」
LAP_ROTATION = {"left": 0, "up": 90, "right": 180, "down": 270}
# (角在屏幕的哪两侧, 沿这条边跑的方向)：底边向左 → 左边向上 → 顶边向右 → 右边向下
LAP_ROUTE = (
    (("left", "bottom"), "left"),
    (("left", "top"), "up"),
    (("right", "top"), "right"),
    (("right", "bottom"), "down"),
)

_UNSET = object()


class FunActionsMixin:
    """挂到 DesktopPet 上，提供不涉及数值的玩法动作。"""

    # ---------- 对外 ----------
    def is_fun_action_running(self) -> bool:
        return getattr(self, "_fun_anim", None) is not None

    def fun_jump(self, jumps: int = JUMP_COUNT, duration_ms: int = JUMP_DURATION_MS) -> None:
        if self._begin_fun_action("蹦蹦！"):
            return
        self._fun_jumps_left = max(1, int(jumps))
        self._jump_duration_ms = max(1, int(duration_ms))
        self._run_jump()

    def fun_run_lap(self, px_per_second: float = LAP_PX_PER_SECOND) -> None:
        if self._begin_fun_action("我绕屏幕跑一圈，马上回来！"):
            return
        pet_w, pet_h = self.width(), self.height()
        screen = QApplication.desktop().availableGeometry()
        start = QPoint(self.pos())
        speed = max(1.0, float(px_per_second))
        self._lap_home = QPoint(start)
        self._fun_base_size = (pet_w, pet_h)
        previous = self._lap_center(QRect(start, self.size()))

        def leg(target: QPoint, direction: str) -> None:
            # 横向跑用原尺寸，竖向跑交换宽高，旋转后的图才能完整贴着屏幕边
            size = (pet_w, pet_h) if direction in ("left", "right") else (pet_h, pet_w)
            distance = abs(target.x() - previous.x()) + abs(target.y() - previous.y())
            legs.append((target, size, LAP_ROTATION[direction], max(LAP_MIN_LEG_MS, int(distance / speed * 1000.0))))
            return target

        legs = []

        def corner_target(side_x: str, side_y: str, direction: str) -> QPoint:
            size = (pet_w, pet_h) if direction in ("left", "right") else (pet_h, pet_w)
            corner_x = screen.right() if side_x == "right" else screen.left()
            corner_y = screen.bottom() if side_y == "bottom" else screen.top()
            left = corner_x - (size[0] - 1) if side_x == "right" else corner_x
            top = corner_y - (size[1] - 1) if side_y == "bottom" else corner_y
            return self._lap_center(QRect(left, top, size[0], size[1]))

        # 先竖直下到底边（横坐标不变，太靠边时收进来）
        size = (pet_h, pet_w)  # 竖着跑时窗口交换宽高
        # 出发点要同时容得下横竖两种尺寸，太靠边时收进来
        half = max(pet_w, pet_h) // 2
        center_x = max(screen.left() + half, min(previous.x(), screen.right() - half + 1))
        previous = leg(QPoint(center_x, self._lap_center(QRect(0, screen.bottom() - size[1] + 1, size[0], size[1])).y()), "down")
        # 顺时针沿四条边跑一圈，回到底边的出发点
        for (side_x, side_y), direction in LAP_ROUTE:
            previous = leg(corner_target(side_x, side_y, direction), direction)
        previous = leg(QPoint(center_x, previous.y()), "left")
        home_center = self._lap_center(QRect(start, self.size()))
        leg(home_center, self._lap_direction(home_center.x() - previous.x(), home_center.y() - previous.y()))
        total_ms = sum(leg[3] for leg in legs) + 300
        self._pause_auto_for_interaction(total_ms)
        self._run_lap_leg(legs, 0)

    def cancel_fun_actions(self) -> None:
        """被打断（例如被鼠标拖起）时收尾：还原走路速度，不再继续后续动作。"""
        if not self.is_fun_action_running():
            return
        self._fun_token += 1
        anim = self._fun_anim
        self._fun_anim = None
        anim.stop()
        anim.deleteLater()
        self._restore_frozen_speeds()
        self._restore_lap_pose(keep_center=True)
        # 不能停在「走路」状态，否则恢复的速度会让它自己继续走
        if self.current_state in ("walk_left", "walk_right", "walk_up", "walk_down"):
            self.current_state = "stand"
            self.current_frame_index = 0
            self._apply_state_frame_rate()
            self.update_frame()

    # ---------- 内部 ----------
    def _init_fun_actions(self) -> None:
        self._fun_anim: Optional[QVariantAnimation] = None
        self._fun_token = 0
        self._frozen_speeds: Dict[str, object] = {}
        self._fun_jumps_left = 0
        self._jump_duration_ms = JUMP_DURATION_MS
        self._fun_base_size: Optional[Tuple[int, int]] = None  # 绕屏时的原始窗口尺寸
        self._fun_sprite_rotation = 0  # 绕屏时动作图的旋转角度
        self._lap_home = QPoint()

    def _begin_fun_action(self, bubble_text: str) -> bool:
        """准备工作。返回 True 表示现在不能开始。"""
        if self.is_fun_action_running() or self.is_dragging() or getattr(self, "_exit_animating", False) or not self.isVisible():
            return True
        # 先占住自动调度，结束时 _resume_after_manual_interaction 统一恢复
        self._pause_auto_for_interaction(1500)
        if self.current_state not in ("stand", "listen"):
            self.current_state = "stand"
            self.current_frame_index = 0
            self._apply_state_frame_rate()
            self.update_frame()
        self.update_bubble(bubble_text, duration=1800)
        return False

    def _end_fun_action(self, token: Optional[int] = None) -> None:
        if token is not None and token != self._fun_token:
            return
        self._fun_token += 1
        self._fun_anim = None
        self._restore_frozen_speeds()
        self._restore_lap_pose(keep_center=False)
        self._resume_after_manual_interaction()

    def _animate_pos(self, end: QPoint, duration_ms: int, on_done: Callable[[], None], lift: Optional[Callable[[float], float]] = None) -> None:
        """把窗口从当前位置平滑移动到 end，期间气泡跟着走。

        lift(progress) 返回此刻向上抬起多少像素（用于跳跃）；不传就是直线移动。
        """
        self._fun_token += 1
        token = self._fun_token
        start = QPoint(self.pos())
        anim = QVariantAnimation(self)
        anim.setDuration(max(1, int(duration_ms)))
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        self._fun_anim = anim

        def on_tick(progress, start=start, end=end, token=token):
            if token != self._fun_token:
                return
            x = start.x() + (end.x() - start.x()) * progress
            y = start.y() + (end.y() - start.y()) * progress
            if lift is not None:
                y -= lift(progress)
            self.move(int(round(x)), int(round(y)))
            self._position_bubble_window()

        def on_finished(token=token, on_done=on_done):
            anim.deleteLater()
            if token == self._fun_token:
                on_done()

        anim.valueChanged.connect(on_tick)
        anim.finished.connect(on_finished)
        anim.start()

    def _squash_to(self, scale: float) -> None:
        self._squash_spring.value = scale
        self._squash_spring.velocity = 0.0
        self._motion_start()

    # ----- 蹦一蹦 -----
    def _run_jump(self, token: Optional[int] = None) -> None:
        """token 不等于当前值说明停顿期间被打断过，不再继续跳。"""
        if token is not None and token != self._fun_token:
            return
        base = QPoint(self.pos())
        height = max(JUMP_MIN_HEIGHT_PX, self.height() * JUMP_HEIGHT_RATIO)

        def parabola(progress: float, height=height) -> float:
            return height * 4.0 * progress * (1.0 - progress)

        self._squash_to(TAKEOFF_SQUASH)  # 起跳前蹲一下
        self._animate_pos(base, self._jump_duration_ms, lambda: self._on_jump_landed(base), lift=parabola)

    def _on_jump_landed(self, base: QPoint) -> None:
        self.move(base.x(), base.y())
        self._squash_to(LAND_SQUASH)  # 落地压扁
        self._fun_jumps_left -= 1
        token = self._fun_token
        if self._fun_jumps_left > 0:
            QTimer.singleShot(JUMP_GAP_MS, lambda token=token: self._run_jump(token))
            return
        self._show_jump_stars()
        QTimer.singleShot(JUMP_GAP_MS, lambda token=token: self._end_fun_action(token))

    def _show_jump_stars(self) -> None:
        """最后落地时冒一会儿星星；用户本来就开着特效时不打扰。"""
        if self.get_effect() != "none" or not self.set_effect("star"):
            return

        def restore():
            if self.get_effect() == "star":
                self.set_effect("none")

        QTimer.singleShot(JUMP_STAR_MS, restore)

    # ----- 绕屏一圈 -----
    def _freeze_walk_speed(self, state: str) -> None:
        """走路动作自带的逐帧位移先冻结，位置改由动画驱动，否则会走过头。"""
        cfg = self._state_config.setdefault(state, {})
        if state not in self._frozen_speeds:
            self._frozen_speeds[state] = cfg.get("moveSpeed", _UNSET)
        cfg["moveSpeed"] = 0

    def _restore_frozen_speeds(self) -> None:
        for state, original in getattr(self, "_frozen_speeds", {}).items():
            cfg = self._state_config.get(state)
            if cfg is not None and cfg.get("moveSpeed") == 0:
                if original is _UNSET:
                    cfg.pop("moveSpeed", None)
                else:
                    cfg["moveSpeed"] = original
        self._frozen_speeds = {}

    @staticmethod
    def _lap_direction(dx: float, dy: float) -> str:
        """位移的主方向：左右优先（横向图更常见），零位移按向左处理。"""
        if abs(dx) >= abs(dy):
            return "right" if dx > 0 else "left"
        return "down" if dy > 0 else "up"

    @staticmethod
    def _lap_center(rect: QRect) -> QPoint:
        """几何中心（统一用左上角 + 尺寸一半，和回来时的摆放保持一致）。"""
        return rect.topLeft() + QPoint(rect.width() // 2, rect.height() // 2)

    def _enter_walk_state(self, state: str) -> bool:
        if not self.animations.get(state):
            return False
        self._freeze_walk_speed(state)
        self.current_state = state
        self.current_frame_index = 0
        self._apply_state_frame_rate()
        self.update_frame()
        return True

    def _apply_lap_pose(self, size: Tuple[int, int], rotation: int) -> None:
        """换到本段跑动时的窗口尺寸和图片朝向；窗口大小变了就以中心为基准重新摆放。"""
        center = self._lap_center(self.geometry())
        if (self.width(), self.height()) != size:
            self.setFixedSize(size[0], size[1])
            self.label.setFixedSize(self.size())
            self.move(center.x() - size[0] // 2, center.y() - size[1] // 2)
        if self._fun_sprite_rotation != rotation:
            self._fun_sprite_rotation = rotation

    def _restore_lap_pose(self, keep_center: bool) -> None:
        """绕屏结束或被打断：窗口换回原尺寸、图片转正。"""
        base = getattr(self, "_fun_base_size", None)
        if base is None:
            return
        center = self.geometry().center()
        home = self._lap_home
        self._fun_sprite_rotation = 0
        self._fun_base_size = None
        if (self.width(), self.height()) != base:
            self.setFixedSize(base[0], base[1])
            self.label.setFixedSize(self.size())
            if keep_center:
                self.move(center.x() - base[0] // 2, center.y() - base[1] // 2)
            else:
                self.move(home)
        self.update_frame()

    def _fun_frame_pixmap(self, path: str, keep_aspect: bool) -> Optional[QPixmap]:
        """绕屏时按原始窗口尺寸取一帧朝左的动作图，再旋转到当前朝向；其余时候返回 None。"""
        base = getattr(self, "_fun_base_size", None)
        rotation = getattr(self, "_fun_sprite_rotation", 0)
        if base is None or rotation == 0:
            return None
        key = f"fun:{path}:{base[0]}x{base[1]}:{int(keep_aspect)}:{rotation}"
        found = QPixmapCache.find(key)
        pixmap = found[1] if isinstance(found, tuple) else found
        if pixmap is None or pixmap.isNull():
            source = QPixmap(path)
            if source.isNull():
                return None
            mode = Qt.KeepAspectRatio if keep_aspect else Qt.IgnoreAspectRatio
            upright = source.scaled(base[0], base[1], mode, Qt.SmoothTransformation)
            pixmap = upright.transformed(QTransform().rotate(rotation), Qt.SmoothTransformation)
            QPixmapCache.insert(key, pixmap)
        return self._compose_body_frame(pixmap)

    def _run_lap_leg(self, legs, index: int, token: Optional[int] = None) -> None:
        if token is not None and token != self._fun_token:
            return
        if index >= len(legs):
            self._end_fun_action()
            return
        target, size, rotation, duration_ms = legs[index]
        self._apply_lap_pose(size, rotation)
        if not self._enter_walk_state(LAP_STATE):
            self._end_fun_action()
            return

        def on_arrived():
            self._run_lap_leg(legs, index + 1)

        self._animate_pos(QPoint(target.x() - size[0] // 2, target.y() - size[1] // 2), duration_ms, on_arrived)
