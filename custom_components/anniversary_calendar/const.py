"""Constants for the Anniversary & Birthday Calendar integration."""
from __future__ import annotations

from datetime import time, timedelta, timezone

from homeassistant.const import CONF_NAME, Platform

DOMAIN = "anniversary_calendar"
DEFAULT_NAME = "anniversary_calendar"
PLATFORMS: list[Platform] = [Platform.SENSOR]

# Default timezone fallback (UTC+8) for standalone / non-HA usage
CHINA_TIMEZONE = timezone(timedelta(hours=8))

# Config keys (shared between YAML, ConfigFlow, OptionsFlow, and SensorEntity)
CONF_SHOW_DETAIL = "show_detail"
CONF_UPDATE_INTERVAL = "update_interval"
CONF_SOLAR_ANNIVERSARY = "solar_anniversary"
CONF_LUNAR_ANNIVERSARY = "lunar_anniversary"
CONF_CALCULATE_AGE = "calculate_age"
CONF_CALCULATE_AGE_DATE = "date"
CONF_CALCULATE_AGE_NAME = "name"
CONF_NOTIFY_SCRIPT_NAME = "notify_script_name"
CONF_NOTIFY_TIMES = "notify_times"
CONF_NOTIFY_PRINCIPLES = "notify_principles"
CONF_NOTIFY_PRINCIPLES_DATE = "date"
CONF_NOTIFY_PRINCIPLES_NAME = "name"
CONF_NOTIFY_PRINCIPLES_SOLAR = "solar"

DEFAULT_NOTIFY_TIME = time(9, 0, 0)
DEFAULT_NOTIFY_TIMES_STR = "09:00:00"
DEFAULT_SHOW_DETAIL = True
DEFAULT_UPDATE_INTERVAL = timedelta(hours=8)

__all__ = [
    "CHINA_TIMEZONE",
    "CONF_CALCULATE_AGE",
    "CONF_CALCULATE_AGE_DATE",
    "CONF_CALCULATE_AGE_NAME",
    "CONF_LUNAR_ANNIVERSARY",
    "CONF_NAME",
    "CONF_NOTIFY_PRINCIPLES",
    "CONF_NOTIFY_PRINCIPLES_DATE",
    "CONF_NOTIFY_PRINCIPLES_NAME",
    "CONF_NOTIFY_PRINCIPLES_SOLAR",
    "CONF_NOTIFY_SCRIPT_NAME",
    "CONF_NOTIFY_TIMES",
    "CONF_SHOW_DETAIL",
    "CONF_SOLAR_ANNIVERSARY",
    "CONF_UPDATE_INTERVAL",
    "DEFAULT_NAME",
    "DEFAULT_NOTIFY_TIME",
    "DEFAULT_NOTIFY_TIMES_STR",
    "DEFAULT_SHOW_DETAIL",
    "DEFAULT_UPDATE_INTERVAL",
    "DOMAIN",
    "PLATFORMS",
]
