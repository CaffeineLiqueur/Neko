"""桌面宠物的物理内核：弹簧与强度通道常量（纯 Python，不 import Qt）。

对照 KuroCat 原生端 ``Sources/CatPhysics.swift`` 移植，弹簧公式与行为阈值
保持原样。真正要搬的是「姿态是一堆标量弹簧叠加出来的」这套思路，而不是
照抄状态机字段。

为什么用弹簧：KuroCat 没有「状态」概念，捕猎 / 拎后颈 / 视线 / 睡意各自
一颗弹簧，目标值由输入改写、当前值由本模块推进，绘制层只读当前值。这样
才有平滑过渡，也才能用「弹簧还没收敛」当自适应帧率的判据。

模块不 import Qt，单元测试能脱离 GUI 直接跑。
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Tuple, Union

# --------------------------------------------------------------------------- #
# 弹簧
# --------------------------------------------------------------------------- #

# 吸附阈值：目标与当前值足够接近、速度足够慢时直接归位，避免无穷逼近，
# 也让「是否收敛」能被稳定判定（降帧判据依赖它）。
SNAP_POS = 1e-5
SNAP_VEL = 1e-4


class Spring1D:
    """一维带阻尼弹簧（半隐式欧拉）。

    每步推进：

        velocity += ((target - value) * stiffness - velocity * damping) * dt
        value    += velocity * dt

    阻尼项用的是**更新前**的速度（半隐式欧拉，即 symplectic Euler），
    dt 到 1/30 仍稳定不发散。
    """

    __slots__ = ("value", "target", "velocity", "stiffness", "damping")

    def __init__(self, value: float = 0.0, stiffness: float = 260.0, damping: float = 22.0) -> None:
        self.value = float(value)
        self.target = float(value)
        self.velocity = 0.0
        self.stiffness = float(stiffness)
        self.damping = float(damping)

    def step(self, dt: float) -> None:
        if self.value == self.target and self.velocity == 0.0:
            return
        force = (self.target - self.value) * self.stiffness
        self.velocity += (force - self.velocity * self.damping) * dt
        self.value += self.velocity * dt
        if abs(self.target - self.value) < SNAP_POS and abs(self.velocity) < SNAP_VEL:
            self.value = self.target
            self.velocity = 0.0

    def settle(self) -> None:
        """立刻归位到目标（用于状态被强制打断时的硬切）。"""
        self.value = self.target
        self.velocity = 0.0

    def converged(self, eps: float = 0.02) -> bool:
        """是否收敛到目标附近。eps 默认 0.02，和 KuroCat 的降帧判据一致。"""
        return abs(self.target - self.value) < eps and abs(self.velocity) < eps


class Spring2D:
    """二维弹簧：视线跟随（eyeGaze）这类两轴独立、共用参数的通道。"""

    __slots__ = ("x", "y")

    def __init__(self, stiffness: float = 260.0, damping: float = 22.0) -> None:
        self.x = Spring1D(stiffness=stiffness, damping=damping)
        self.y = Spring1D(stiffness=stiffness, damping=damping)

    @property
    def value(self) -> Tuple[float, float]:
        return self.x.value, self.y.value

    @property
    def target(self) -> Tuple[float, float]:
        return self.x.target, self.y.target

    @target.setter
    def target(self, xy: Tuple[float, float]) -> None:
        self.x.target = float(xy[0])
        self.y.target = float(xy[1])

    def step(self, dt: float) -> None:
        self.x.step(dt)
        self.y.step(dt)

    def settle(self) -> None:
        self.x.settle()
        self.y.settle()

    def converged(self, eps: float = 0.02) -> bool:
        return self.x.converged(eps) and self.y.converged(eps)


# --------------------------------------------------------------------------- #
# 推进入口：dt 夹取 + 子步拆分
# --------------------------------------------------------------------------- #

# 单帧 delta 上限。挂起恢复 / 调试器断点后的第一帧 total_dt 可能几十秒，
# 不夹住的话弹簧一步跨出天文数字，画面瞬移。
MAX_DT = 0.15
# 超过 1/28 秒这一帧就拆子步，每个子步压到 <= 1/30 秒，最多拆 4 步。
# 拆 4 步是硬上限：帧率自适应降到 4fps（0.25s）时也不至于在物理上钻牛角。
SUBSTEP_WHEN_GT = 1.0 / 28.0
SUBSTEP_MAX_DT = 1.0 / 30.0
SUBSTEP_LIMIT = 4

Pipe = Union[Spring1D, Spring2D]


def substeps(total_dt: float) -> int:
    """给定一帧总时长，返回该拆成几个子步。"""
    if total_dt <= SUBSTEP_WHEN_GT:
        return 1
    return min(SUBSTEP_LIMIT, math.ceil(total_dt / SUBSTEP_MAX_DT))


def step_channels(channels: Iterable[Pipe], total_dt: float) -> None:
    """推进一批通道。

    先夹 dt、再拆子步，让掉帧时动画速度仍然「真实」——降压到 4fps 时
    猫的尾巴不会因为帧稀了而越甩越慢。
    """
    total_dt = max(0.0, min(float(total_dt), MAX_DT))
    if total_dt <= 0.0:
        return
    n = substeps(total_dt)
    dt = total_dt / n
    for _ in range(n):
        for ch in channels:
            ch.step(dt)


# --------------------------------------------------------------------------- #
# 通道常量表
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class SpringParams:
    """一颗弹簧的刚度 / 阻尼。数值对照 KuroCat CatPhysics.swift。"""

    stiffness: float
    damping: float


DEFAULT_SPRING = SpringParams(260.0, 22.0)

# 各通道弹簧参数。
# scruff 在原端是 scruffSwing 通道，未单独标参，暂用默认（待真机校准）。
HUNT = SpringParams(85.0, 16.0)       # 捕猎能量积分
DIZZY = SpringParams(75.0, 14.0)      # 快甩过头后的眩晕
TAIL_TAP = SpringParams(180.0, 17.0)  # 尾巴随打字摆动
GAZE = SpringParams(260.0, 22.0)      # 视线跟随（Spring2D）
SQUASH = SpringParams(320.0, 18.0)    # 身体 Q 弹：按键/快甩注入冲量后回弹
SCRUFF = SpringParams(260.0, 22.0)    # 拎后颈悬挂摆动

# —— 捕猎阈值（px/s 与能量）——
HUNT_SPEED = 1500.0        # 鼠标速度超过它才往捕猎能量上叠
HUNT_SPAN = 1800.0         # (speed - HUNT_SPEED) / HUNT_SPAN 决定加成，封顶 1
HUNT_GAIN = 0.40           # 每次 step 基础能量增量（乘 dt）
HUNT_GAIN_BOOST = 1.25     # 速度加成系数
HUNT_DECAY = 1.15          # 停手后每秒泄能速率

# —— 眩晕阈值 ——
DIZZY_FROM_HUNT = 0.42     # 捕猎强度超过它才开始累计眩晕时长
DIZZY_STARS = 6.8          # 累计多少秒开始冒星
DIZZY_SPIRAL = 10.0        # 累计多少秒转螺旋眼

# —— 摸头阈值 ——
PET_ENERGY_PER_PX = 1.0 / 26.0   # 位移能量系数
PET_ENERGY_CAP = 0.35            # 单次位移能量上限
PET_HEAD_BONUS = 0.08            # 头部每次额外保底
PET_DECAY_DELAY = 0.28           # 松手多久后开始衰减（秒）
PET_DECAY = 1.4                  # 每秒衰减速率
PET_SMILE_AT = 0.45              # headIntensity 超过它才画弯眼

# —— 睡意阈值 ——
SLEEP_YAWN = 42.0     # 无输入多少秒打哈欠
SLEEP_START = 45.0    # 无输入多少秒开始困
SLEEP_SPAN = 35.0     # 困到满的线性时长（秒）
SLEEP_RATE = 1.5      # sleepiness 逼近目标的速率（指数逼近，不是弹簧）
SLEEP_Z_AT = 0.8      # sleepiness 超过它每 2.6s 冒一个 z


# --------------------------------------------------------------------------- #
# 通道动力学（纯函数，供 PetAnim._tick 调用）
# --------------------------------------------------------------------------- #


def hunt_dynamics(hunt: "Spring1D", dizzy_time: float, speed: float, dt: float) -> float:
    """捕猎通道的一帧推进：改写 hunt 的目标并 step，返回新的眩晕累计时长。

    参数都是标量 / 弹簧，纯函数、无 Qt、无时钟，方便直接单测。

    ``dizzy_time`` 是「捕猎强度超过 DIZZY_FROM_HUNT 的累计秒数」——攒满
    DIZZY_SPIRAL 就转螺旋眼；强度跌回阈值以下则快速泄掉（负 2 倍速率），
    这样偶尔快甩一下只会轻微警觉，持续追着甩才会晕。
    """
    if speed > HUNT_SPEED:
        boost = min(1.0, (speed - HUNT_SPEED) / HUNT_SPAN)
        hunt.target = min(1.0, hunt.target + (HUNT_GAIN + boost * HUNT_GAIN_BOOST) * dt)
    else:
        hunt.target = max(0.0, hunt.target - HUNT_DECAY * dt)
    hunt.step(dt)
    if hunt.value > DIZZY_FROM_HUNT:
        return dizzy_time + dt
    return max(0.0, dizzy_time - dt * 2.0)