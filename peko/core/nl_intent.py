"""
聊天框本地意图识别：把一句话解析为「天气 / 城市纠错 / 安慰」等本地动作。

设计要点
--------
- 只在「明确的命令句式」下触发，普通闲聊一律返回 None，交由聊天走 AI，避免劫持对话。
- 解析为纯 Python（不依赖 Qt），便于单元测试。
- 天气查询只读、需联网，实际取数由调用方（聊天侧）异步完成，这里只返回意图。
"""
from __future__ import annotations

import re
from typing import Any, Dict, Optional

# 天气查询触发词（只读查询，不落盘）
_WEATHER_WORDS = ("天气", "气温", "下雨", "下雪", "多少度", "冷不冷", "热不热", "带伞", "穿什么", "刮风")
# 城市纠错：明确动词（不校验城市表，用户意图明确）；口语词需命中城市表防误伤
_CITY_SET_VERB = ("城市改成", "城市改为", "城市设为", "城市设置成", "设置城市为", "设置城市",
                  "把城市改成", "把城市改为", "城市改", "定位到")
_CITY_SET_CASUAL = ("我住在", "我现在在", "我当前在", "我在", "搬到", "搬去", "现在在")

# 显式指定城市的天气查询（一次性查看，不改默认/IP 定位城市）：
# 「帮我查看宁波的天气」「查一下杭州天气」「看看北京天气」「宁波天气怎么样」
# 候选城市字符集排除天气动词碎片（看/查/询），否则「查看」会被拆成 查+看(城市) 误匹配。
_WEATHER_CITY_RE = re.compile(
    r"(?:帮我)?(?:查(?:看|一下|询)?|看看|看)\s*([^天气气温怎么样的看查阅]{1,8}?)\s*(?:的)?\s*天气"
)
_WEATHER_CITY_FIRST_RE = re.compile(
    r"([^天气气温怎么样的你看查阅]{1,8}?)\s*(?:的)?\s*天气(?:怎么样|如何|怎样)"
)
# 这些词不是城市，命中时退化为「查默认城市天气」（交给 _parse_weather）
_WEATHER_CITY_NON_CITY = ("今天", "明天", "后天", "现在", "这儿", "这里", "我们", "本地", "当地")


def _parse_weather(t: str) -> Optional[Dict[str, Any]]:
    """天气查询：只读，不落盘。放在最后匹配，避免劫持「提醒我带伞」这类待办句。"""
    if any(w in t for w in _WEATHER_WORDS):
        return {"action": "ask_weather"}
    return None


def _parse_weather_city(t: str) -> Optional[Dict[str, Any]]:
    """显式指定城市的天气查询（如「帮我查看宁波的天气」）。

    与 ask_weather（用默认/IP 定位城市）的区别：这里一次性查「句子中指定的城市」，
    不改动默认城市配置。城市名从句子里抽取；若抽到的不是城市（如「今天」），
    则退化成默认城市查询（交给 _parse_weather）。
    """
    m = _WEATHER_CITY_RE.search(t) or _WEATHER_CITY_FIRST_RE.search(t)
    if not m:
        return None
    cand = (m.group(1) or "").strip().rstrip("的")
    if not cand or cand in _WEATHER_CITY_NON_CITY:
        return None
    try:
        from .weather import match_city, normalize_city
    except Exception:
        return None
    name = match_city(cand) or normalize_city(cand)
    if not name:
        return None
    return {"action": "ask_weather_city", "city": name}


def _parse_comfort(t: str) -> Optional[Dict[str, Any]]:
    """安慰打气：压力大 / 被指责 / 低气压时的情绪陪伴。返回 {action:comfort}。

    放在意图链最后，避免劫持「提醒我带伞」这类任务型语句；命中即安慰，
    文案由 comfort 模块（语库 / AI）生成。
    """
    try:
        from .comfort import should_comfort
    except Exception:
        return None
    if should_comfort(t):
        return {"action": "comfort"}
    return None


def _parse_set_city(t: str) -> Optional[Dict[str, Any]]:
    """纠正城市（解决 IP 定位不准）。返回 {action:set_city, city}。

    - 明确动词（「城市改成 XX」）直接信任用户，不做城市表校验；
    - 口语（「我在 XX」）必须命中内置城市表，避免「我在上班」被误设成城市。
    - 含天气查询词时交给天气意图，不做设置（「我在宁波下雨吗」=查天气）。
    """
    if any(w in t for w in _WEATHER_WORDS):
        return None
    try:
        from .weather import match_city
    except Exception:
        return None

    for verb in _CITY_SET_VERB:
        if verb in t:
            rest = t[t.index(verb) + len(verb):]
            name = match_city(rest)
            if name:
                return {"action": "set_city", "city": name}
            return None

    for verb in _CITY_SET_CASUAL:
        if t.startswith(verb):
            rest = t[len(verb):]
            name = match_city(rest)
            if name:
                return {"action": "set_city", "city": name}
            # 命中口语动词但不是城市（如「我在吃饭」）→ 交给 AI，不误设
            return None
    return None


def parse(text: str) -> Optional[Dict[str, Any]]:
    """把一句话解析为本地意图；非命令句式返回 None。"""
    t = (text or "").strip()
    if not t:
        return None
    return (
        _parse_weather_city(t)
        or _parse_weather(t)
        or _parse_set_city(t)
        or _parse_comfort(t)
    )



