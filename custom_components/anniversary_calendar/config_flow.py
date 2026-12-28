"""Config flow and options flow for the Anniversary & Birthday Calendar integration."""
from __future__ import annotations

import datetime
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntry, ConfigFlowResult
from homeassistant.core import callback
from homeassistant.helpers import selector

from . import anniversary
from .const import (
    CONF_CALCULATE_AGE,
    CONF_CALCULATE_AGE_DATE,
    CONF_CALCULATE_AGE_NAME,
    CONF_LUNAR_ANNIVERSARY,
    CONF_NAME,
    CONF_NOTIFY_PRINCIPLES,
    CONF_NOTIFY_SCRIPT_NAME,
    CONF_NOTIFY_TIMES,
    CONF_SHOW_DETAIL,
    CONF_SOLAR_ANNIVERSARY,
    DEFAULT_NAME,
    DEFAULT_NOTIFY_TIMES_STR,
    DEFAULT_SHOW_DETAIL,
    DOMAIN,
)

SINGLETON_UNIQUE_ID = DOMAIN


def _opt(key: str, default: Any, entry: ConfigEntry | None = None) -> Any:
    """Safely read a config value preferring entry.options over entry.data."""
    if entry is None:
        return default
    return entry.options.get(key, entry.data.get(key, default))


def _validate_notify_times(raw: Any) -> bool:
    """Return True if raw notify_times string is empty or contains valid ISO times."""
    text = str(raw or "").strip()
    if not text:
        return True
    parts = [p.strip() for p in text.split(",") if p.strip()]
    if not parts:
        return True
    for part in parts:
        try:
            datetime.time.fromisoformat(part)
        except ValueError:
            return False
    return True


def _validate_anniversary_map(raw: Any) -> bool:
    """Validate solar/lunar anniversary mapping ({MMDD|YYYYMMDD: [name, ...]})."""
    if raw is None or raw == {}:
        return True
    if not isinstance(raw, dict):
        return False
    for key, value in raw.items():
        try:
            anniversary.parse_date_key(str(key))
        except ValueError:
            return False
        if not isinstance(value, list) or not all(isinstance(v, str) and v.strip() for v in value):
            return False
    return True


def _validate_calculate_age(raw: Any) -> bool:
    """Validate calculate_age list ([{date: 'YYYY-MM-DD HH:MM:SS', name: str}])."""
    if raw is None or raw == []:
        return True
    if not isinstance(raw, list):
        return False
    for item in raw:
        if not isinstance(item, dict):
            return False
        raw_date = str(item.get(CONF_CALCULATE_AGE_DATE, "")).strip()
        name = str(item.get(CONF_CALCULATE_AGE_NAME, "")).strip()
        if not raw_date or not name:
            return False
        try:
            datetime.datetime.strptime(raw_date, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return False
    return True


def _validate_notify_principles(raw: Any) -> bool:
    """Validate notify_principles mapping ({'14|7|0': [{date: 'MMDD', solar?: bool}]})."""
    if raw is None or raw == {}:
        return True
    if not isinstance(raw, dict):
        return False
    for key, items in raw.items():
        offsets = [p.strip() for p in str(key).split("|") if p.strip()]
        if not offsets or not all(o.isdigit() for o in offsets):
            return False
        if not isinstance(items, list):
            return False
        for item in items:
            if not isinstance(item, dict):
                return False
            raw_date = str(item.get("date", "")).strip()
            if raw_date:
                try:
                    anniversary.parse_date_key(raw_date[-4:])
                except ValueError:
                    return False
    return True


def _step_user_schema(defaults: dict[str, Any] | None = None) -> vol.Schema:
    d = defaults or {}
    return vol.Schema(
        {
            vol.Optional(
                CONF_NAME, default=d.get(CONF_NAME, DEFAULT_NAME)
            ): selector.selector({"text": {}}),
            vol.Optional(
                CONF_NOTIFY_SCRIPT_NAME,
                default=d.get(CONF_NOTIFY_SCRIPT_NAME, ""),
            ): selector.selector({"text": {}}),
            vol.Optional(
                CONF_NOTIFY_TIMES,
                default=d.get(CONF_NOTIFY_TIMES, DEFAULT_NOTIFY_TIMES_STR),
            ): selector.selector({"text": {"multiline": False}}),
            vol.Optional(
                CONF_SHOW_DETAIL,
                default=d.get(CONF_SHOW_DETAIL, DEFAULT_SHOW_DETAIL),
            ): selector.selector({"boolean": {}}),
        }
    )


def _step_anniversary_schema(defaults: dict[str, Any] | None = None) -> vol.Schema:
    d = defaults or {}
    return vol.Schema(
        {
            vol.Optional(
                CONF_SOLAR_ANNIVERSARY,
                default=d.get(CONF_SOLAR_ANNIVERSARY, {}),
            ): selector.selector({"object": {}}),
            vol.Optional(
                CONF_LUNAR_ANNIVERSARY,
                default=d.get(CONF_LUNAR_ANNIVERSARY, {}),
            ): selector.selector({"object": {}}),
            vol.Optional(
                CONF_CALCULATE_AGE,
                default=d.get(CONF_CALCULATE_AGE, []),
            ): selector.selector({"object": {}}),
        }
    )


def _step_notify_schema(defaults: dict[str, Any] | None = None) -> vol.Schema:
    d = defaults or {}
    return vol.Schema(
        {
            vol.Optional(
                CONF_NOTIFY_PRINCIPLES,
                default=d.get(CONF_NOTIFY_PRINCIPLES, {}),
            ): selector.selector({"object": {}}),
        }
    )


class AnniversaryCalendarConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Three-step UI setup wizard."""

    VERSION = 1

    def __init__(self) -> None:
        self._data: dict[str, Any] = {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 1: Basic settings."""
        await self.async_set_unique_id(SINGLETON_UNIQUE_ID)
        self._abort_if_unique_id_configured()
        if self._async_current_entries():
            return self.async_abort(reason="already_configured")

        errors: dict[str, str] = {}
        if user_input is not None:
            if not _validate_notify_times(user_input.get(CONF_NOTIFY_TIMES)):
                errors[CONF_NOTIFY_TIMES] = "invalid_notify_times"
            else:
                self._data.update(user_input)
                return await self.async_step_anniversary()

        return self.async_show_form(
            step_id="user",
            data_schema=_step_user_schema(user_input),
            errors=errors,
        )

    async def async_step_anniversary(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 2: Solar/lunar anniversaries and exact-timestamp timers."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if not _validate_anniversary_map(user_input.get(CONF_SOLAR_ANNIVERSARY)):
                errors[CONF_SOLAR_ANNIVERSARY] = "invalid_anniversary"
            if not _validate_anniversary_map(user_input.get(CONF_LUNAR_ANNIVERSARY)):
                errors[CONF_LUNAR_ANNIVERSARY] = "invalid_anniversary"
            if not _validate_calculate_age(user_input.get(CONF_CALCULATE_AGE)):
                errors[CONF_CALCULATE_AGE] = "invalid_calculate_age"
            if not errors:
                self._data.update(user_input)
                return await self.async_step_notify()

        return self.async_show_form(
            step_id="anniversary",
            data_schema=_step_anniversary_schema(user_input),
            errors=errors,
        )

    async def async_step_notify(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 3: Notification rules."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if not _validate_notify_principles(user_input.get(CONF_NOTIFY_PRINCIPLES)):
                errors[CONF_NOTIFY_PRINCIPLES] = "invalid_notify_principles"
            else:
                self._data.update(user_input)
                return self.async_create_entry(
                    title=self._data.get(CONF_NAME, DEFAULT_NAME),
                    data=self._data,
                )

        return self.async_show_form(
            step_id="notify",
            data_schema=_step_notify_schema(user_input),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> AnniversaryCalendarOptionsFlow:
        return AnniversaryCalendarOptionsFlow()


class AnniversaryCalendarOptionsFlow(config_entries.OptionsFlow):
    """Three-step UI options editor (HA 2024.8+ compatible)."""

    def __init__(self) -> None:
        self._updated: dict[str, Any] = {}

    def _merged_options(self) -> dict[str, Any]:
        return {
            **self.config_entry.data,
            **self.config_entry.options,
            **self._updated,
        }

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 1: Basic settings."""
        entry = self.config_entry
        defaults = {
            CONF_NAME: _opt(CONF_NAME, DEFAULT_NAME, entry),
            CONF_NOTIFY_SCRIPT_NAME: _opt(CONF_NOTIFY_SCRIPT_NAME, "", entry),
            CONF_NOTIFY_TIMES: _opt(CONF_NOTIFY_TIMES, DEFAULT_NOTIFY_TIMES_STR, entry),
            CONF_SHOW_DETAIL: _opt(CONF_SHOW_DETAIL, DEFAULT_SHOW_DETAIL, entry),
        }
        errors: dict[str, str] = {}
        if user_input is not None:
            if not _validate_notify_times(user_input.get(CONF_NOTIFY_TIMES)):
                errors[CONF_NOTIFY_TIMES] = "invalid_notify_times"
            else:
                self._updated.update(user_input)
                return await self.async_step_anniversary()

        return self.async_show_form(
            step_id="init",
            data_schema=_step_user_schema(user_input or defaults),
            errors=errors,
        )

    async def async_step_anniversary(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 2: Solar/lunar anniversaries and exact-timestamp timers."""
        entry = self.config_entry
        defaults = {
            CONF_SOLAR_ANNIVERSARY: _opt(CONF_SOLAR_ANNIVERSARY, {}, entry),
            CONF_LUNAR_ANNIVERSARY: _opt(CONF_LUNAR_ANNIVERSARY, {}, entry),
            CONF_CALCULATE_AGE: _opt(CONF_CALCULATE_AGE, [], entry),
        }
        errors: dict[str, str] = {}
        if user_input is not None:
            if not _validate_anniversary_map(user_input.get(CONF_SOLAR_ANNIVERSARY)):
                errors[CONF_SOLAR_ANNIVERSARY] = "invalid_anniversary"
            if not _validate_anniversary_map(user_input.get(CONF_LUNAR_ANNIVERSARY)):
                errors[CONF_LUNAR_ANNIVERSARY] = "invalid_anniversary"
            if not _validate_calculate_age(user_input.get(CONF_CALCULATE_AGE)):
                errors[CONF_CALCULATE_AGE] = "invalid_calculate_age"
            if not errors:
                self._updated.update(user_input)
                return await self.async_step_notify()

        return self.async_show_form(
            step_id="anniversary",
            data_schema=_step_anniversary_schema(user_input or defaults),
            errors=errors,
        )

    async def async_step_notify(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Step 3: Notification rules."""
        entry = self.config_entry
        defaults = {
            CONF_NOTIFY_PRINCIPLES: _opt(CONF_NOTIFY_PRINCIPLES, {}, entry),
        }
        errors: dict[str, str] = {}
        if user_input is not None:
            if not _validate_notify_principles(user_input.get(CONF_NOTIFY_PRINCIPLES)):
                errors[CONF_NOTIFY_PRINCIPLES] = "invalid_notify_principles"
            else:
                self._updated.update(user_input)
                merged = self._merged_options()
                new_title = merged.get(CONF_NAME, DEFAULT_NAME)
                if new_title != entry.title:
                    self.hass.config_entries.async_update_entry(entry, title=new_title)
                # Returning options here persists entry.options and triggers the
                # registered update_listener exactly once.
                return self.async_create_entry(title="", data=merged)

        return self.async_show_form(
            step_id="notify",
            data_schema=_step_notify_schema(user_input or defaults),
            errors=errors,
        )
