"""Anniversary & Birthday Calendar sensor platform."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
import datetime
import logging
from typing import Any

import voluptuous as vol

from homeassistant.components.sensor import PLATFORM_SCHEMA, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.entity import generate_entity_id
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.typing import ConfigType, DiscoveryInfoType
from homeassistant.util import dt as dt_util

from . import anniversary, lunar
from .const import (
    CONF_CALCULATE_AGE,
    CONF_CALCULATE_AGE_DATE,
    CONF_CALCULATE_AGE_NAME,
    CONF_LUNAR_ANNIVERSARY,
    CONF_NAME,
    CONF_NOTIFY_PRINCIPLES,
    CONF_NOTIFY_PRINCIPLES_DATE,
    CONF_NOTIFY_PRINCIPLES_NAME,
    CONF_NOTIFY_PRINCIPLES_SOLAR,
    CONF_NOTIFY_SCRIPT_NAME,
    CONF_NOTIFY_TIMES,
    CONF_SHOW_DETAIL,
    CONF_SOLAR_ANNIVERSARY,
    CONF_UPDATE_INTERVAL,
    DEFAULT_NAME,
    DEFAULT_NOTIFY_TIME,
    DEFAULT_NOTIFY_TIMES_STR,
    DEFAULT_SHOW_DETAIL,
    DEFAULT_UPDATE_INTERVAL,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

PLATFORM_SCHEMA = PLATFORM_SCHEMA.extend(
    {
        vol.Optional(CONF_NOTIFY_TIMES, default=[DEFAULT_NOTIFY_TIMES_STR]): [cv.time],
        vol.Optional(CONF_NOTIFY_SCRIPT_NAME, default=""): cv.string,
        vol.Optional(CONF_SHOW_DETAIL, default=DEFAULT_SHOW_DETAIL): cv.boolean,
        vol.Optional(CONF_NAME, default=DEFAULT_NAME): cv.string,
        vol.Optional(CONF_SOLAR_ANNIVERSARY, default={}): {str: [str]},
        vol.Optional(CONF_LUNAR_ANNIVERSARY, default={}): {str: [str]},
        vol.Optional(CONF_CALCULATE_AGE, default=[]): [
            {
                vol.Optional(CONF_CALCULATE_AGE_DATE): cv.string,
                vol.Optional(CONF_CALCULATE_AGE_NAME): cv.string,
            }
        ],
        vol.Optional(CONF_NOTIFY_PRINCIPLES, default={}): {
            str: [
                {
                    vol.Optional(CONF_NOTIFY_PRINCIPLES_NAME, default=""): cv.string,
                    vol.Optional(CONF_NOTIFY_PRINCIPLES_DATE, default=""): cv.string,
                    vol.Optional(CONF_NOTIFY_PRINCIPLES_SOLAR, default=True): cv.boolean,
                }
            ]
        },
        vol.Optional(
            CONF_UPDATE_INTERVAL, default=DEFAULT_UPDATE_INTERVAL
        ): vol.All(cv.time_period, cv.positive_timedelta),
    }
)


def _entry_get(entry: ConfigEntry, key: str, default: Any) -> Any:
    """Return value from entry.options first, falling back to entry.data."""
    return entry.options.get(key, entry.data.get(key, default))


async def async_setup_platform(
    hass: HomeAssistant,
    config: ConfigType,
    async_add_entities: AddEntitiesCallback,
    discovery_info: DiscoveryInfoType | None = None,
) -> None:
    """Set up sensor via legacy YAML configuration."""
    name = config[CONF_NAME]
    notify_times = anniversary.parse_notify_times(
        config.get(CONF_NOTIFY_TIMES), default=DEFAULT_NOTIFY_TIME
    )
    sensor = AnniversaryCalendarSensor(
        hass=hass,
        name=name,
        notify_times=notify_times,
        script_name=config.get(CONF_NOTIFY_SCRIPT_NAME, ""),
        show_detail=config.get(CONF_SHOW_DETAIL, DEFAULT_SHOW_DETAIL),
        solar_anniversary=config.get(CONF_SOLAR_ANNIVERSARY, {}),
        lunar_anniversary=config.get(CONF_LUNAR_ANNIVERSARY, {}),
        calculate_age=config.get(CONF_CALCULATE_AGE, []),
        notify_principles=config.get(CONF_NOTIFY_PRINCIPLES, {}),
    )
    async_add_entities([sensor], update_before_add=True)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up sensor from a UI ConfigEntry."""
    notify_times = anniversary.parse_notify_times(
        _entry_get(entry, CONF_NOTIFY_TIMES, DEFAULT_NOTIFY_TIMES_STR),
        default=DEFAULT_NOTIFY_TIME,
    )
    sensor = AnniversaryCalendarSensor(
        hass=hass,
        name=_entry_get(entry, CONF_NAME, DEFAULT_NAME),
        notify_times=notify_times,
        script_name=_entry_get(entry, CONF_NOTIFY_SCRIPT_NAME, ""),
        show_detail=_entry_get(entry, CONF_SHOW_DETAIL, DEFAULT_SHOW_DETAIL),
        solar_anniversary=_entry_get(entry, CONF_SOLAR_ANNIVERSARY, {}),
        lunar_anniversary=_entry_get(entry, CONF_LUNAR_ANNIVERSARY, {}),
        calculate_age=_entry_get(entry, CONF_CALCULATE_AGE, []),
        notify_principles=_entry_get(entry, CONF_NOTIFY_PRINCIPLES, {}),
        unique_id=f"{DOMAIN}_sensor",
        entity_id=f"sensor.{DEFAULT_NAME}",
    )
    async_add_entities([sensor], update_before_add=True)


class AnniversaryCalendarSensor(SensorEntity):
    """Pure anniversary & birthday sensor entity."""

    _attr_icon = "mdi:cake-variant-outline"
    _attr_should_poll = False

    def __init__(
        self,
        hass: HomeAssistant,
        name: str,
        notify_times: Sequence[datetime.time],
        script_name: str,
        show_detail: bool,
        solar_anniversary: Mapping[str, Sequence[str]],
        lunar_anniversary: Mapping[str, Sequence[str]],
        calculate_age: Sequence[Mapping[str, Any]],
        notify_principles: Mapping[str, Sequence[Mapping[str, Any]]],
        unique_id: str | None = None,
        entity_id: str | None = None,
    ) -> None:
        self._attr_name = name
        self._attr_unique_id = unique_id
        self._show_detail = show_detail
        self._script_name = script_name.strip()
        # Preserve order while deduplicating notification times
        self._notify_times = list(dict.fromkeys(notify_times))
        self._solar_anniversary = dict(solar_anniversary)
        self._lunar_anniversary = dict(lunar_anniversary)
        self._calculate_age = list(calculate_age)
        self._notify_principles = dict(notify_principles)
        self._attr_native_value: str | None = None
        self._attr_extra_state_attributes: dict[str, Any] = {}
        self.entity_id = entity_id or generate_entity_id(
            "sensor.{}", name, hass=hass
        )

    def _current_local_time(self) -> datetime.datetime:
        """Return current local datetime via HA dt_util (fallback to UTC+8)."""
        try:
            return dt_util.now()
        except Exception:
            return lunar.today_in_china()

    def _refresh_snapshot(self, now: datetime.datetime | None = None) -> None:
        """Recompute state and attributes from pure domain logic."""
        snapshot = anniversary.build_snapshot(
            now=now or self._current_local_time(),
            solar_anniversaries=self._solar_anniversary,
            lunar_anniversaries=self._lunar_anniversary,
            calculate_age_items=self._calculate_age,
            show_detail=self._show_detail,
        )
        self._attr_native_value = snapshot.native_value
        self._attr_extra_state_attributes = snapshot.localized_attributes

    async def async_added_to_hass(self) -> None:
        """Register scheduled midnight refresh and reminder triggers with cleanup."""
        await super().async_added_to_hass()

        self.async_on_remove(
            async_track_time_change(
                self.hass,
                self._handle_midnight_refresh,
                hour=0,
                minute=0,
                second=15,
            )
        )

        if self._script_name and self._notify_principles:
            for notify_time in self._notify_times:
                self.async_on_remove(
                    async_track_time_change(
                        self.hass,
                        self._handle_notify_trigger,
                        hour=notify_time.hour,
                        minute=notify_time.minute,
                        second=notify_time.second,
                    )
                )

    @callback
    def _handle_midnight_refresh(self, now: datetime.datetime) -> None:
        """Refresh entity state right after midnight."""
        self._refresh_snapshot(now)
        self.async_write_ha_state()

    @callback
    def _handle_notify_trigger(self, now: datetime.datetime) -> None:
        """Schedule async reminder notification."""
        self.hass.async_create_task(self.async_notify(now))

    async def async_update(self) -> None:
        """Handle explicit entity refresh requests."""
        self._refresh_snapshot()

    async def async_notify(self, now: datetime.datetime | None = None) -> None:
        """Send due anniversary/birthday reminders via configured HA script."""
        if not self._script_name or not self._notify_principles:
            return

        current = now or self._current_local_time()
        today_solar = current.date()
        today_lunar = lunar.solar_to_lunar(today_solar)
        due = anniversary.find_due_notifications(
            today_solar=today_solar,
            today_lunar=today_lunar,
            solar_anniversaries=self._solar_anniversary,
            lunar_anniversaries=self._lunar_anniversary,
            notify_principles=self._notify_principles,
        )
        if not due:
            return

        message = ",".join(item.format_message() for item in due)
        try:
            await self.hass.services.async_call(
                "script",
                self._script_name,
                {"message": message},
                blocking=False,
            )
        except Exception as err:
            _LOGGER.error("调用提醒脚本 script.%s 失败: %s", self._script_name, err)
