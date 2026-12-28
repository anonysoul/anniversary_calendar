"""Pure domain logic for anniversary/birthday calculations, timers, and reminders."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import datetime
import logging
import re
from typing import Any

from . import lunar

_LOGGER = logging.getLogger(__name__)

_SECONDS_PER_MINUTE = 60
_SECONDS_PER_HOUR = 3600
_SECONDS_PER_DAY = 86400
_SECONDS_PER_YEAR = _SECONDS_PER_DAY * 365


@dataclass(frozen=True)
class AnniversaryItem:
    """A single upcoming (or today's) anniversary/birthday entry."""

    date: str  # YYYYMMDD
    name: str
    days: int
    solar: bool

    def to_dict(self) -> dict[str, Any]:
        return {"date": self.date, "name": self.name, "days": self.days}


@dataclass(frozen=True)
class TimedEvent:
    """A past or future exact-timestamp anniversary entry."""

    name: str
    date: str  # YYYY-MM-DD HH:MM:SS
    interval: int
    description: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "date": self.date,
            "interval": self.interval,
            "description": self.description,
        }


@dataclass(frozen=True)
class DueNotification:
    """A reminder that matches a configured notification rule today."""

    days: int
    names: tuple[str, ...]
    date: str
    solar: bool

    def format_message(self) -> str:
        joined = ",".join(self.names)
        if self.days == 0:
            return f"今天是 {joined}"
        return f"距离 {joined}还有{self.days}天"


@dataclass(frozen=True)
class NextEvent:
    """The single nearest upcoming anniversary or birthday across all sources."""

    name: str
    date: str  # YYYY-MM-DD
    month_day: str  # M月D日
    days: int
    display: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "date": self.date,
            "month_day": self.month_day,
            "days": self.days,
            "display": self.display,
        }


@dataclass(frozen=True)
class AnniversarySnapshot:
    """Complete computed sensor state & attribute snapshot for a point in time."""

    native_value: str
    attributes: dict[str, Any]
    localized_attributes: dict[str, Any]


def is_leap_year(year: int) -> bool:
    """Return True if Gregorian year is a leap year."""
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def parse_date_key(key: str) -> tuple[int | None, int, int]:
    """Parse an MMDD or YYYYMMDD key into (birth_year | None, month, day)."""
    cleaned = str(key).strip()
    if len(cleaned) == 8 and cleaned.isdigit():
        year, month, day = int(cleaned[:4]), int(cleaned[4:6]), int(cleaned[6:8])
    elif len(cleaned) == 4 and cleaned.isdigit():
        year, month, day = None, int(cleaned[:2]), int(cleaned[2:4])
    else:
        raise ValueError(f"日期键格式应为 MMDD 或 YYYYMMDD，实际为: {key!r}")

    if not (1 <= month <= 12 and 1 <= day <= 31):
        raise ValueError(f"日期超出有效范围: {key!r}")
    return year, month, day


def parse_notify_times(
    raw: str | Sequence[datetime.time | str] | None,
    default: datetime.time = datetime.time(9, 0, 0),
) -> list[datetime.time]:
    """Parse notify_times from comma-separated string or sequence of time/str."""
    items: list[datetime.time | str]
    if raw is None:
        items = []
    elif isinstance(raw, str):
        items = [part.strip() for part in raw.split(",") if part.strip()]
    else:
        items = list(raw)

    result: list[datetime.time] = []
    for item in items:
        if isinstance(item, datetime.time):
            result.append(item)
            continue
        try:
            result.append(datetime.time.fromisoformat(str(item).strip()))
        except ValueError:
            _LOGGER.warning("notify_times 格式错误，跳过：%s", item)

    return result or [default]


def format_anniversary_label(name: str, age: int | None) -> str:
    """Format a birthday/anniversary label with age or anniversary count."""
    if age is None or age < 0:
        return name
    unit = "岁" if "生日" in name else "周年"
    return f"{name} {age}{unit}"


def format_duration(total_seconds: int) -> str:
    """Format elapsed/remaining seconds as 'X年X天X小时X分钟X秒'."""
    seconds = max(0, int(total_seconds))
    years, rem = divmod(seconds, _SECONDS_PER_YEAR)
    days, rem = divmod(rem, _SECONDS_PER_DAY)
    hours, rem = divmod(rem, _SECONDS_PER_HOUR)
    minutes, secs = divmod(rem, _SECONDS_PER_MINUTE)
    return f"{years}年{days}天{hours}小时{minutes}分钟{secs}秒"


def _normalize_names(value: Sequence[str] | str) -> list[str]:
    if isinstance(value, str):
        return [value] if value.strip() else []
    return [str(v) for v in value if str(v).strip()]


def _next_solar_date(today: datetime.date, month: int, day: int) -> datetime.date:
    """Return the next occurrence (>= today) of a Gregorian month/day."""
    year = today.year + (1 if (month, day) < (today.month, today.day) else 0)
    if month == 2 and day == 29:
        while not is_leap_year(year):
            year += 1
    return datetime.date(year, month, day)


def _next_lunar_date(
    today_lunar: lunar.LunarDate, month: int, day: int
) -> tuple[int, datetime.date]:
    """Return (target_lunar_year, solar_date) for the next lunar occurrence (>= today)."""
    year = today_lunar.year + (
        1 if (month, day) < (today_lunar.month, today_lunar.day) else 0
    )
    return year, lunar.lunar_to_solar(year, month, day)


def match_today_anniversaries(
    today_solar: datetime.date,
    today_lunar: lunar.LunarDate,
    solar_anniversaries: Mapping[str, Sequence[str]],
    lunar_anniversaries: Mapping[str, Sequence[str]],
) -> list[str]:
    """Return names of all configured anniversaries falling on today."""
    lunar_mmdd = f"{today_lunar.month:02d}{today_lunar.day:02d}"
    solar_mmdd = f"{today_solar.month:02d}{today_solar.day:02d}"
    matched: list[str] = []

    for key, value in lunar_anniversaries.items():
        if str(key).strip()[-4:] == lunar_mmdd:
            matched.extend(_normalize_names(value))

    for key, value in solar_anniversaries.items():
        if str(key).strip()[-4:] == solar_mmdd:
            matched.extend(_normalize_names(value))

    return matched


def calculate_upcoming_anniversaries(
    today_solar: datetime.date,
    today_lunar: lunar.LunarDate,
    solar_anniversaries: Mapping[str, Sequence[str]],
    lunar_anniversaries: Mapping[str, Sequence[str]],
    limit: int | None = None,
) -> list[AnniversaryItem]:
    """Return all configured solar & lunar anniversaries sorted by days remaining (>= 0)."""
    items: list[AnniversaryItem] = []

    for key, value in lunar_anniversaries.items():
        try:
            birth_year, month, day = parse_date_key(key)
            target_lunar_year, target_solar = _next_lunar_date(today_lunar, month, day)
        except ValueError as err:
            _LOGGER.warning("农历纪念日配置无效 %s: %s", key, err)
            continue

        diff = (target_solar - today_solar).days
        if diff < 0:
            continue
        age = (target_lunar_year - birth_year) if birth_year is not None else None
        date_str = target_solar.strftime("%Y%m%d")
        for name in _normalize_names(value):
            items.append(
                AnniversaryItem(
                    date=date_str,
                    name=format_anniversary_label(name, age),
                    days=diff,
                    solar=False,
                )
            )

    for key, value in solar_anniversaries.items():
        try:
            birth_year, month, day = parse_date_key(key)
            target_solar = _next_solar_date(today_solar, month, day)
        except ValueError as err:
            _LOGGER.warning("公历纪念日配置无效 %s: %s", key, err)
            continue

        diff = (target_solar - today_solar).days
        if diff < 0:
            continue
        age = (target_solar.year - birth_year) if birth_year is not None else None
        date_str = target_solar.strftime("%Y%m%d")
        for name in _normalize_names(value):
            items.append(
                AnniversaryItem(
                    date=date_str,
                    name=format_anniversary_label(name, age),
                    days=diff,
                    solar=True,
                )
            )

    items.sort(key=lambda item: (item.days, item.date, item.name))
    return items[:limit] if limit is not None else items


def _advance_one_year(dt: datetime.datetime) -> datetime.datetime:
    """Advance a datetime by one calendar year, handling Feb 29 safely."""
    next_year = dt.year + 1
    try:
        return dt.replace(year=next_year)
    except ValueError:
        # Feb 29 -> Feb 28 on non-leap years
        return dt.replace(year=next_year, day=28)


def calculate_timed_events(
    now: datetime.datetime,
    calculate_age_items: Sequence[Mapping[str, Any]],
) -> tuple[list[TimedEvent], list[TimedEvent]]:
    """Compute past and future exact-timestamp anniversary entries."""
    # Compare using naive local wall clock to match stored 'YYYY-MM-DD HH:MM:SS' strings.
    now_naive = now.replace(tzinfo=None)
    past_events: list[TimedEvent] = []
    future_events: list[TimedEvent] = []

    for item in calculate_age_items:
        raw_date = str(item.get("date", "")).strip()
        name = str(item.get("name", "")).strip()
        if not raw_date or not name:
            continue

        try:
            target = datetime.datetime.strptime(raw_date, "%Y-%m-%d %H:%M:%S")
        except ValueError as err:
            _LOGGER.warning("calculate_age 日期格式错误 %s: %s", raw_date, err)
            continue

        future_name = name
        if now_naive > target:
            elapsed = int((now_naive - target).total_seconds())
            past_events.append(
                TimedEvent(
                    name=name,
                    date=raw_date,
                    interval=elapsed,
                    description=format_duration(elapsed),
                )
            )
            counter = 0
            while now_naive > target:
                target = _advance_one_year(target)
                counter += 1
            unit = "周岁" if "生日" in name else "周年"
            future_name = f"{name} {counter}{unit}"

        if target > now_naive:
            remaining = int((target - now_naive).total_seconds())
            future_events.append(
                TimedEvent(
                    name=future_name,
                    date=target.strftime("%Y-%m-%d %H:%M:%S"),
                    interval=remaining,
                    description=format_duration(remaining),
                )
            )

    past_events.sort(key=lambda ev: (ev.interval, ev.date, ev.name))
    future_events.sort(key=lambda ev: (ev.interval, ev.date, ev.name))
    return past_events, future_events


def find_due_notifications(
    today_solar: datetime.date,
    today_lunar: lunar.LunarDate,
    solar_anniversaries: Mapping[str, Sequence[str]],
    lunar_anniversaries: Mapping[str, Sequence[str]],
    notify_principles: Mapping[str, Sequence[Mapping[str, Any]]],
) -> list[DueNotification]:
    """Return all notifications whose lead time matches today."""
    due: list[DueNotification] = []

    for rule_key, items in notify_principles.items():
        day_offsets = {part.strip() for part in str(rule_key).split("|") if part.strip()}
        for item in items:
            raw_date = str(item.get("date", "")).strip()
            if not raw_date:
                continue
            is_solar = bool(item.get("solar", True))
            mmdd = raw_date[-4:]

            try:
                _, month, day = parse_date_key(mmdd)
                if is_solar:
                    target_solar = _next_solar_date(today_solar, month, day)
                    matched_names = [
                        n
                        for k, names in solar_anniversaries.items()
                        if str(k).strip()[-4:] == mmdd
                        for n in _normalize_names(names)
                    ]
                else:
                    _, target_solar = _next_lunar_date(today_lunar, month, day)
                    matched_names = [
                        n
                        for k, names in lunar_anniversaries.items()
                        if str(k).strip()[-4:] == mmdd
                        for n in _normalize_names(names)
                    ]
            except ValueError as err:
                _LOGGER.warning("notify_principles 日期解析失败 %s: %s", raw_date, err)
                continue

            if not matched_names:
                continue

            diff = (target_solar - today_solar).days
            if str(diff) in day_offsets:
                due.append(
                    DueNotification(
                        days=diff,
                        names=tuple(matched_names),
                        date=raw_date,
                        solar=is_solar,
                    )
                )

    return due


def find_next_event(
    today_solar: datetime.date,
    upcoming_anniversaries: Sequence[AnniversaryItem],
    future_events: Sequence[TimedEvent],
) -> NextEvent | None:
    """Pick the single nearest event across both recurring anniversaries/birthdays and timed events."""
    candidates: list[tuple[int, datetime.date, str]] = []

    for item in upcoming_anniversaries:
        try:
            target = datetime.date(
                int(item.date[:4]), int(item.date[4:6]), int(item.date[6:8])
            )
        except ValueError:
            continue
        candidates.append((item.days, target, item.name))

    for ev in future_events:
        try:
            target = datetime.datetime.strptime(ev.date, "%Y-%m-%d %H:%M:%S").date()
        except ValueError:
            continue
        days = (target - today_solar).days
        if days < 0:
            continue
        candidates.append((days, target, ev.name))

    if not candidates:
        return None

    days, target, raw_name = min(candidates, key=lambda c: (c[0], c[1], c[2]))
    # Keep overview badge concise by omitting 'N周年' suffixes (pop-up keeps them).
    name = re.sub(r"(?:\s+\d+周年|\(\d+周年\))$", "", raw_name)
    month_day = f"{target.month}月{target.day}日"
    display = f"今日 · {name}" if days == 0 else f"{name} · {month_day}（{days}天后）"
    return NextEvent(
        name=name,
        date=target.isoformat(),
        month_day=month_day,
        days=days,
        display=display,
    )


def build_snapshot(
    now: datetime.datetime,
    solar_anniversaries: Mapping[str, Sequence[str]],
    lunar_anniversaries: Mapping[str, Sequence[str]],
    calculate_age_items: Sequence[Mapping[str, Any]],
    show_detail: bool = True,
) -> AnniversarySnapshot:
    """Build the complete sensor state and attribute snapshot."""
    today_solar = now.date()
    today_lunar = lunar.solar_to_lunar(today_solar)

    solar_desc = lunar.format_solar_date(today_solar)
    week_desc = lunar.format_weekday(today_solar)
    lunar_desc = today_lunar.format_chinese()

    attributes: dict[str, Any] = {
        "solar": solar_desc,
        "week": week_desc,
        "lunar": lunar_desc,
    }
    localized: dict[str, Any] = {
        "今天": solar_desc,
        "星期": week_desc,
        "农历": lunar_desc,
    }

    today_names = match_today_anniversaries(
        today_solar, today_lunar, solar_anniversaries, lunar_anniversaries
    )
    today_str = ",".join(today_names)
    if today_str:
        attributes["anniversary"] = today_str
        localized["纪念日"] = today_str

    upcoming = calculate_upcoming_anniversaries(
        today_solar, today_lunar, solar_anniversaries, lunar_anniversaries
    )
    attributes["anniversaries"] = [item.to_dict() for item in upcoming]
    attributes["next_anniversaries"] = [item.to_dict() for item in upcoming[1:]]
    localized["接下来的纪念日"] = [
        f"距离纪念日 {item.name}-{item.date} 还有 {item.days} 天 "
        for item in upcoming[1:]
    ]

    nearest_state: str | None = None
    if upcoming:
        first = upcoming[0]
        attributes["nearest_anniversary"] = first.name
        localized["最近的纪念日"] = first.name
        attributes["nearest_anniversary_date"] = first.date
        localized["最近的纪念日日期"] = first.date
        attributes["nearest_anniversary_days"] = first.days
        localized["最近的纪念日还有"] = "今天" if first.days == 0 else f"{first.days}天"
        nearest_state = first.name if first.days == 0 else f"{first.name} ({first.days}天)"

    past_events, future_events = calculate_timed_events(now, calculate_age_items)
    if calculate_age_items:
        for idx, ev in enumerate(past_events, start=1):
            localized[f"{idx}.过去纪念日"] = ev.name
            localized[f"{idx}.过去纪念日日期"] = ev.date
            localized[f"{idx}.已经过去"] = ev.description
        for idx, ev in enumerate(future_events, start=1):
            localized[f"{idx}.未来纪念日"] = ev.name
            localized[f"{idx}.未来纪念日日期"] = ev.date
            localized[f"{idx}.还有"] = ev.description
        attributes["past_dates"] = [ev.to_dict() for ev in past_events]
        attributes["future_dates"] = [ev.to_dict() for ev in future_events]

    next_event = find_next_event(today_solar, upcoming, future_events)
    if next_event is not None:
        attributes["next_event"] = next_event.to_dict()
        localized["下个纪念日或生日"] = next_event.display

    if show_detail:
        localized["data"] = attributes

    native_value = today_str or nearest_state or (next_event.display if next_event else solar_desc)
    return AnniversarySnapshot(
        native_value=native_value,
        attributes=attributes,
        localized_attributes=localized,
    )
