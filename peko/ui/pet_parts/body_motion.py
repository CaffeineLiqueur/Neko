"""身体动势：用弹簧给整张帧图加一点「活的」变形。

序列帧只能表达画好的动作，画不出来的东西由这里用代码补：
- 拖动时以头顶为轴轻微摆动，松手时纵向压扁再弹回；
- 待机时缓慢呼吸（约 30fps 重绘，离开待机自动停）。

Qt5 的 QWidget 不支持图形变换，所以在合成帧图时用 QPainter 直接变形。
弹簧复用 cat_physics 里从 KuroCat 移植的内核。没有任何动势时定时器自动停。
"""
import math

from PyQt5.QtCore import QDateTime, QPointF, Qt, QTimer
from PyQt5.QtGui import QPainter, QPixmap

from ..cat_physics import SCRUFF, SQUASH, Spring1D, step_channels

TICK_MS = 16                      # 约 60fps，只在有动势时运行
TICK_DT = TICK_MS / 1000.0

MAX_TILT_DEG = 14.0               # 摆动角度上限
TILT_DEG_PER_PX_S = 0.012         # 拖动 1000px/s 时摆 12°
DRAG_STILL_MS = 40                # 多久没移动就视为停住、摆角归零
GRAB_PIVOT_RATIO = 0.18           # 旋转轴在画布高度的位置（角色头顶附近）
GROUND_RATIO = 0.84               # 脚底所在的地面线（与 tools/normalize_frames.py 的 GROUND_Y/CANVAS 一致）
GRAB_STRETCH = 1.06               # 抓起瞬间纵向略微拉长
LAND_SQUASH_MIN = 0.18            # 静止松手也压扁 18%（「被放下」）
LAND_SQUASH_MAX = 0.30            # 快速甩下最多压扁 30%
LAND_SPEED_SPAN = 1500.0          # 下落多快压到最大（px/s）
WIDTH_GAIN = 0.6                  # 压扁时横向变宽的比例，保持「体积」

BREATH_AMPLITUDE = 0.012          # 呼吸时纵向起伏的幅度（1.2%）
BREATH_PERIOD_MS = 3200           # 一次呼吸的时长
BREATH_STATE = "stand"           # 只有待机时呼吸


def breath_scale(now_ms: float, phase_ms: float = 0.0) -> float:
    """呼吸的纵向比例：随时间在 1 ± BREATH_AMPLITUDE 之间平滑起伏。"""
    return 1.0 + BREATH_AMPLITUDE * math.sin(2.0 * math.pi * (now_ms + phase_ms) / BREATH_PERIOD_MS)


def tilt_target_for_velocity(vx: float) -> float:
    """拖动横向速度（px/s）→ 摆动目标角（度）。

    以头顶为轴，身体底部滞后于运动方向：向右拖时顺时针摆，所以取正值。
    """
    return max(-MAX_TILT_DEG, min(MAX_TILT_DEG, vx * TILT_DEG_PER_PX_S))


def land_squash_for_speed(vy: float) -> float:
    """松手时的下落速度（px/s）→ 压扁到的纵向比例。"""
    impact = min(1.0, max(0.0, float(vy)) / LAND_SPEED_SPAN)
    amount = LAND_SQUASH_MIN + (LAND_SQUASH_MAX - LAND_SQUASH_MIN) * impact
    return 1.0 - amount


def squash_width(sy: float) -> float:
    """纵向比例 → 横向比例：压扁变宽、拉长变窄。"""
    return 1.0 + (1.0 - sy) * WIDTH_GAIN


def compose_deformed(canvas_size, pixmap: QPixmap, tilt_deg: float, sy: float, sx: float) -> QPixmap:
    """把帧图画到 canvas_size 的透明画布上：绕头顶旋转、绕脚底（地面线）缩放。"""
    width = max(1, canvas_size.width())
    height = max(1, canvas_size.height())
    out = QPixmap(width, height)
    out.fill(Qt.transparent)
    painter = QPainter(out)
    painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
    # 与 QLabel(AlignCenter) 一致：帧图居中
    x = (width - pixmap.width()) / 2.0
    y = (height - pixmap.height()) / 2.0
    painter.translate(width / 2.0, height * GRAB_PIVOT_RATIO)
    painter.rotate(tilt_deg)
    painter.translate(-width / 2.0, -height * GRAB_PIVOT_RATIO)
    painter.translate(width / 2.0, height * GROUND_RATIO)
    painter.scale(sx, sy)
    painter.translate(-width / 2.0, -height * GROUND_RATIO)
    painter.drawPixmap(QPointF(x, y), pixmap)
    painter.end()
    return out


class BodyMotionMixin:
    """挂到 DesktopPet 上，提供拎起摆动与落地回弹。"""

    def _init_body_motion(self) -> None:
        self._tilt_spring = Spring1D(0.0, SCRUFF.stiffness, SCRUFF.damping)
        self._squash_spring = Spring1D(1.0, SQUASH.stiffness, SQUASH.damping)
        self._motion_dragging = False
        self._drag_vx = 0.0
        self._drag_vy = 0.0
        self._drag_last_pos = None
        self._drag_last_ms = 0
        self._motion_frame = None  # 最近一帧已缩放的原图，动势变化时拿它重新合成
        self._breathing = False    # 是否正在呼吸（待机时持续，约 30fps 重绘）
        self._breath_tick = 0
        self._motion_timer = QTimer(self)
        self._motion_timer.setInterval(TICK_MS)
        self._motion_timer.timeout.connect(self._body_motion_tick)

    def _body_motion_is_idle(self) -> bool:
        return abs(self._tilt_spring.value) < 0.05 and abs(self._squash_spring.value - 1.0) < 0.002

    def _motion_scale_y(self) -> float:
        """当前的纵向比例：弹簧值 × 呼吸起伏。"""
        sy = self._squash_spring.value
        if self._breathing:
            sy *= breath_scale(self._now_ms())
        return sy

    def _breath_should_run(self) -> bool:
        """只有「待机、可见、没被拎着、没在退出」时才呼吸。"""
        return (
            getattr(self, "current_state", None) == BREATH_STATE
            and self._motion_frame is not None
            and not self._motion_dragging
            and not getattr(self, "_exit_animating", False)
            and self.isVisible()
        )

    def _sync_breathing(self) -> None:
        """update_frame 末尾调用：按当前状态开/关呼吸。"""
        should = self._breath_should_run()
        if should and not self._breathing:
            self._breathing = True
            self._motion_start()
        elif not should and self._breathing:
            self._breathing = False

    def _compose_body_frame(self, scaled_pixmap: QPixmap) -> QPixmap:
        """update_frame 末尾调用：有动势或呼吸时返回变形后的帧，否则原样返回。"""
        self._motion_frame = scaled_pixmap
        self._sync_breathing()
        if self._body_motion_is_idle() and not self._breathing:
            return scaled_pixmap
        tilt = self._tilt_spring.value
        sy = self._motion_scale_y()
        return compose_deformed(self.label.size(), scaled_pixmap, tilt, sy, squash_width(sy))

    def is_dragging(self) -> bool:
        """当前是否正被鼠标拖着（左键按下到松手之间）。拖拽中其他逻辑不应抢着切动作或移动。"""
        return bool(getattr(self, "_motion_dragging", False))

    def _motion_start(self) -> None:
        if not self._motion_timer.isActive():
            self._motion_timer.start()

    def _now_ms(self) -> int:
        return QDateTime.currentMSecsSinceEpoch()

    def _body_motion_grab(self, global_pos) -> None:
        """左键按下：略微拉长，像被提起来。"""
        self._motion_dragging = True
        self._drag_last_pos = (global_pos.x(), global_pos.y())
        self._drag_last_ms = self._now_ms()
        self._drag_vx = 0.0
        self._drag_vy = 0.0
        self._tilt_spring.target = 0.0
        self._squash_spring.value = GRAB_STRETCH
        self._motion_start()

    def _body_motion_drag(self, global_pos) -> None:
        """拖动中：按移动速度决定摆角。"""
        if not self._motion_dragging or self._drag_last_pos is None:
            return
        now = self._now_ms()
        dt = (now - self._drag_last_ms) / 1000.0
        x, y = global_pos.x(), global_pos.y()
        if dt > 0.0:
            vx = (x - self._drag_last_pos[0]) / dt
            vy = (y - self._drag_last_pos[1]) / dt
            # 事件间隔抖动大，做一次平滑
            self._drag_vx = 0.5 * self._drag_vx + 0.5 * vx
            self._drag_vy = 0.5 * self._drag_vy + 0.5 * vy
        self._drag_last_pos = (x, y)
        self._drag_last_ms = now
        self._tilt_spring.target = tilt_target_for_velocity(self._drag_vx)
        self._motion_start()

    def _body_motion_land(self, global_pos) -> None:
        """松手：按落下的速度压扁，再由弹簧弹回。"""
        if self._motion_dragging and self._drag_last_pos is not None and global_pos is not None:
            dt = (self._now_ms() - self._drag_last_ms) / 1000.0
            if 0.0 < dt < 0.2:
                vy = (global_pos.y() - self._drag_last_pos[1]) / dt
                self._drag_vy = 0.5 * self._drag_vy + 0.5 * vy
        self._motion_dragging = False
        self._drag_last_pos = None
        self._tilt_spring.target = 0.0
        self._squash_spring.value = land_squash_for_speed(self._drag_vy)
        self._squash_spring.velocity = 0.0
        self._motion_start()

    def _repaint_body_frame(self) -> None:
        frame = self._motion_frame
        if frame is None or frame.isNull():
            return
        tilt = self._tilt_spring.value
        sy = self._motion_scale_y()
        self.label.setPixmap(compose_deformed(self.label.size(), frame, tilt, sy, squash_width(sy)))

    def _body_motion_tick(self) -> None:
        if not self._motion_dragging and self._now_ms() - self._drag_last_ms > DRAG_STILL_MS:
            self._tilt_spring.target = 0.0
        step_channels((self._tilt_spring, self._squash_spring), TICK_DT)

        # 呼吸条件不成立了（离开待机/被隐藏）就停下来
        if self._breathing and not self._breath_should_run():
            self._breathing = False
        self._breath_tick += 1

        settled = (
            not self._motion_dragging
            and self._tilt_spring.converged(0.05)
            and self._squash_spring.converged(0.002)
        )
        if settled and not self._breathing:
            self._motion_timer.stop()
            # 归位后换回原样显示
            if self._motion_frame is not None:
                self.label.setPixmap(self._motion_frame)
            return
        # 呼吸很慢，隔一帧重绘一次（约 30fps）就够了；弹簧运动时每帧都画
        if settled and self._breathing and self._breath_tick % 2:
            return
        self._repaint_body_frame()
