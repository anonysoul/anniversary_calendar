"""Pure, stateless Chinese lunar/solar calendar conversion utilities (1900-2049)."""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
import datetime
from datetime import timedelta, timezone

_CHINA_TZ = timezone(timedelta(hours=8))
_LUNAR_START_DATE = datetime.date(1900, 1, 31)
_MIN_YEAR = 1900
_MAX_YEAR = 2049

# Bit-packed lunar year table for 1900..2049:
#   bits 0..3:  leap month number (0 if no leap month, 1..12 otherwise)
#   bits 4..15: month lengths for months 12..1 (1=30 days, 0=29 days)
#   bit 16:     leap month length (1=30 days, 0=29 days)
_YEAR_INFOS: tuple[int, ...] = (
    0x04BD8,  # 1900
    0x04AE0, 0x0A570, 0x054D5, 0x0D260, 0x0D950,  # 1905
    0x16554, 0x056A0, 0x09AD0, 0x055D2, 0x04AE0,  # 1910
    0x0A5B6, 0x0A4D0, 0x0D250, 0x1D255, 0x0B540,  # 1915
    0x0D6A0, 0x0ADA2, 0x095B0, 0x14977, 0x04970,  # 1920
    0x0A4B0, 0x0B4B5, 0x06A50, 0x06D40, 0x1AB54,  # 1925
    0x02B60, 0x09570, 0x052F2, 0x04970, 0x06566,  # 1930
    0x0D4A0, 0x0EA50, 0x06E95, 0x05AD0, 0x02B60,  # 1935
    0x186E3, 0x092E0, 0x1C8D7, 0x0C950, 0x0D4A0,  # 1940
    0x1D8A6, 0x0B550, 0x056A0, 0x1A5B4, 0x025D0,  # 1945
    0x092D0, 0x0D2B2, 0x0A950, 0x0B557, 0x06CA0,  # 1950
    0x0B550, 0x15355, 0x04DA0, 0x0A5D0, 0x14573,  # 1955
    0x052D0, 0x0A9A8, 0x0E950, 0x06AA0, 0x0AEA6,  # 1960
    0x0AB50, 0x04B60, 0x0AAE4, 0x0A570, 0x05260,  # 1965
    0x0F263, 0x0D950, 0x05B57, 0x056A0, 0x096D0,  # 1970
    0x04DD5, 0x04AD0, 0x0A4D0, 0x0D4D4, 0x0D250,  # 1975
    0x0D558, 0x0B540, 0x0B5A0, 0x195A6, 0x095B0,  # 1980
    0x049B0, 0x0A974, 0x0A4B0, 0x0B27A, 0x06A50,  # 1985
    0x06D40, 0x0AF46, 0x0AB60, 0x09570, 0x04AF5,  # 1990
    0x04970, 0x064B0, 0x074A3, 0x0EA50, 0x06B58,  # 1995
    0x05AC0, 0x0AB60, 0x096D5, 0x092E0, 0x0C960,  # 2000
    0x0D954, 0x0D4A0, 0x0DA50, 0x07552, 0x056A0,  # 2005
    0x0ABB7, 0x025D0, 0x092D0, 0x0CAB5, 0x0A950,  # 2010
    0x0B4A0, 0x0BAA4, 0x0AD50, 0x055D9, 0x04BA0,  # 2015
    0x0A5B0, 0x15176, 0x052B0, 0x0A930, 0x07954,  # 2020
    0x06AA0, 0x0AD50, 0x05B52, 0x04B60, 0x0A6E6,  # 2025
    0x0A4E0, 0x0D260, 0x0EA65, 0x0D530, 0x05AA0,  # 2030
    0x076A3, 0x096D0, 0x04AFB, 0x04AD0, 0x0A4D0,  # 2035
    0x1D0B6, 0x0D250, 0x0D520, 0x0DD45, 0x0B5A0,  # 2040
    0x056D0, 0x055B2, 0x049B0, 0x0A577, 0x0A4B0,  # 2045
    0x0AA50, 0x1B255, 0x06D20, 0x0ADA0,  # 2049
)

_WEEKDAYS = ("星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日")
_LUNAR_MONTHS = (
    "正月", "二月", "三月", "四月", "五月", "六月",
    "七月", "八月", "九月", "十月", "十一月", "十二月",
)
_LUNAR_DAYS = (
    "初一", "初二", "初三", "初四", "初五", "初六", "初七", "初八", "初九", "初十",
    "十一", "十二", "十三", "十四", "十五", "十六", "十七", "十八", "十九", "廿十",
    "廿一", "廿二", "廿三", "廿四", "廿五", "廿六", "廿七", "廿八", "廿九", "三十",
)
_HEAVENLY_STEMS = ("甲", "乙", "丙", "丁", "戊", "己", "庚", "辛", "壬", "癸")
_EARTHLY_BRANCHES = ("子", "丑", "寅", "卯", "辰", "巳", "午", "未", "申", "酉", "戌", "亥")
_ZODIAC_ANIMALS = ("鼠", "牛", "虎", "兔", "龙", "蛇", "马", "羊", "猴", "鸡", "狗", "猪")


def _enum_months(year_info: int) -> Iterator[tuple[int, int, bool]]:
    """Yield (month, days_in_month, is_leap_month) for a packed lunar year."""
    months: list[tuple[int, bool]] = [(m, False) for m in range(1, 13)]
    leap_month = year_info & 0xF
    if leap_month > 12:
        raise ValueError(f"Invalid leap month in year_info: {year_info:#x}")
    if leap_month:
        months.insert(leap_month, (leap_month, True))

    for month, is_leap in months:
        days = ((year_info >> 16) & 1) + 29 if is_leap else ((year_info >> (16 - month)) & 1) + 29
        yield month, days, is_leap


def _calc_year_days(year_info: int) -> int:
    return sum(days for _, days, _ in _enum_months(year_info))


# Precompute annual lengths and cumulative day offsets once at import time (O(1) lookups).
_YEAR_DAYS: tuple[int, ...] = tuple(_calc_year_days(info) for info in _YEAR_INFOS)
_YEAR_OFFSETS: tuple[int, ...] = tuple(
    sum(_YEAR_DAYS[:idx]) for idx in range(len(_YEAR_DAYS) + 1)
)


@dataclass(frozen=True)
class LunarDate:
    """Immutable representation of a Chinese lunar date."""

    year: int
    month: int
    day: int
    is_leap_month: bool = False

    @classmethod
    def from_solar_date(cls, solar_date: datetime.date) -> LunarDate:
        """Convert a Gregorian date into a LunarDate."""
        offset = (solar_date - _LUNAR_START_DATE).days
        if offset < 0 or offset >= _YEAR_OFFSETS[-1]:
            raise ValueError(f"Solar date out of supported range [1900-01-31, 2050-01-22]: {solar_date}")

        year_idx = 0
        for idx, year_days in enumerate(_YEAR_DAYS):
            if offset < year_days:
                year_idx = idx
                break
            offset -= year_days

        year = _MIN_YEAR + year_idx
        for month, days, is_leap in _enum_months(_YEAR_INFOS[year_idx]):
            if offset < days:
                return cls(year=year, month=month, day=offset + 1, is_leap_month=is_leap)
            offset -= days

        raise ValueError(f"Failed to convert solar date: {solar_date}")

    def to_solar_date(self) -> datetime.date:
        """Convert this LunarDate to a Gregorian datetime.date."""
        if not (_MIN_YEAR <= self.year <= _MAX_YEAR):
            raise ValueError(f"Lunar year out of range [{_MIN_YEAR}, {_MAX_YEAR}]: {self.year}")

        year_idx = self.year - _MIN_YEAR
        year_info = _YEAR_INFOS[year_idx]
        offset = _YEAR_OFFSETS[year_idx]

        for month, days, is_leap in _enum_months(year_info):
            if month == self.month and is_leap == self.is_leap_month:
                if 1 <= self.day <= days:
                    return _LUNAR_START_DATE + timedelta(days=offset + self.day - 1)
                # Lunar 12/30 falls back to 12/29 in short twelfth months (e.g. New Year's Eve).
                if self.month == 12 and self.day == 30 and days == 29:
                    return _LUNAR_START_DATE + timedelta(days=offset + 28)
                raise ValueError(
                    f"Lunar day {self.day} out of range [1, {days}] for {self.year}-{self.month:02d}"
                )
            offset += days

        raise ValueError(f"Lunar month {self.month} (leap={self.is_leap_month}) not found in {self.year}")

    def format_chinese(self) -> str:
        """Format as e.g. '丙午马年 十一月二十'."""
        return (
            f"{format_lunar_year(self.year)} "
            f"{format_lunar_month(self.month, self.is_leap_month)}"
            f"{format_lunar_day(self.day)}"
        )


def solar_to_lunar(solar_date: datetime.date) -> LunarDate:
    """Convert a Gregorian date to a LunarDate."""
    return LunarDate.from_solar_date(solar_date)


def lunar_to_solar(year: int, month: int, day: int, is_leap_month: bool = False) -> datetime.date:
    """Convert a lunar year/month/day into a Gregorian date."""
    return LunarDate(year=year, month=month, day=day, is_leap_month=is_leap_month).to_solar_date()


def format_solar_date(solar_date: datetime.date) -> str:
    """Format a Gregorian date as 'YYYY年M月D日'."""
    return f"{solar_date.year}年{solar_date.month}月{solar_date.day}日"


def format_weekday(solar_date: datetime.date) -> str:
    """Format a Gregorian date's weekday in Chinese."""
    return _WEEKDAYS[solar_date.weekday()]


def format_lunar_year(year: int) -> str:
    """Format a lunar year with stem, branch, and zodiac animal."""
    return (
        f"{_HEAVENLY_STEMS[(year - 4) % 10]}"
        f"{_EARTHLY_BRANCHES[(year - 4) % 12]}"
        f"{_ZODIAC_ANIMALS[(year - 4) % 12]}年"
    )


def format_lunar_month(month: int, is_leap_month: bool = False) -> str:
    """Format a lunar month in Chinese."""
    prefix = "闰" if is_leap_month else ""
    return f"{prefix}{_LUNAR_MONTHS[month - 1]}"


def format_lunar_day(day: int) -> str:
    """Format a lunar day in Chinese."""
    return _LUNAR_DAYS[day - 1]


def today_in_china() -> datetime.datetime:
    """Return current timezone-aware datetime in UTC+8."""
    return datetime.datetime.now(_CHINA_TZ)
