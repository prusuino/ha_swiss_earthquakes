"""Conditions for Swiss Earthquakes (SED).

"Recent earthquake" for the automation editor's condition list: an
automation can ask whether an earthquake of at least a given magnitude
happened at a location within the last hours. The latest-earthquake sensor
stands for the location; all its earthquakes are looked at, so a strong one
is still found after a weak aftershock.
As with the trigger, a target that expands to other entities is narrowed to
the sensors this integration created.

The condition platform API arrived in Home Assistant 2026.11. On an older
version the module still imports, but offers no conditions.
"""
from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.components.sensor import DOMAIN as SENSOR_DOMAIN, SensorDeviceClass
from homeassistant.const import CONF_FOR, CONF_OPTIONS, CONF_TARGET
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.util import dt as dt_util

try:  # Home Assistant 2026.10 and newer validate with probatio
    import probatio as vol
except ImportError:  # pragma: no cover - older Home Assistant
    import voluptuous as vol  # type: ignore[no-redef]

from .const import DOMAIN
from .coordinator import coordinator_of, quake_time

if TYPE_CHECKING:
    from homeassistant.helpers.condition import ConditionConfig

CONF_HOURS = "hours"
CONF_MINIMUM_MAGNITUDE = "minimum_magnitude"

try:
    from homeassistant.helpers.automation import DomainSpec
    from homeassistant.helpers.condition import (
        ATTR_BEHAVIOR,
        BEHAVIOR_ALL,
        BEHAVIOR_ANY,
        Condition,
        EntityConditionBase,
    )
except ImportError:  # Home Assistant before 2026.11: no condition platform API
    CONDITIONS: dict[str, type[Condition]] = {}
else:
    LATEST_DOMAIN_SPECS = {SENSOR_DOMAIN: DomainSpec(device_class=SensorDeviceClass.TIMESTAMP)}

    RECENT_SCHEMA = vol.Schema(
        {
            vol.Required(CONF_TARGET): cv.TARGET_FIELDS,
            vol.Required(CONF_OPTIONS, default={}): {
                vol.Required(ATTR_BEHAVIOR, default=BEHAVIOR_ANY): vol.In([BEHAVIOR_ANY, BEHAVIOR_ALL]),
                vol.Optional(CONF_FOR): cv.positive_time_period,
                vol.Optional(CONF_HOURS, default=24): vol.All(vol.Coerce(float), vol.Range(min=0.1, max=720)),
                vol.Optional(CONF_MINIMUM_MAGNITUDE, default=0.0): vol.All(
                    vol.Coerce(float), vol.Range(min=0, max=10)
                ),
            },
        }
    )

    def _own_entities(hass: HomeAssistant, entities: set[str]) -> set[str]:
        """Keep only entities created by this integration."""
        registry = er.async_get(hass)
        return {
            entity_id
            for entity_id in entities
            if (entry := registry.async_get(entity_id)) is not None
            and entry.platform == DOMAIN
        }

    class _RecentEarthquake(EntityConditionBase):
        """One of the earthquakes of a location is at most N hours old and at
        least as strong as the minimum magnitude."""

        _domain_specs = LATEST_DOMAIN_SPECS
        _schema = RECENT_SCHEMA

        def __init__(self, hass: HomeAssistant, config: ConditionConfig) -> None:
            super().__init__(hass, config)
            options = config.options or {}
            self._window = timedelta(hours=float(options.get(CONF_HOURS) or 24))
            self._minimum = float(options.get(CONF_MINIMUM_MAGNITUDE) or 0.0)

        def entity_filter(self, entities: set[str]) -> set[str]:
            return _own_entities(self._hass, super().entity_filter(entities))

        @property
        def needs_polling(self) -> bool:
            # An earthquake grows older without any state change.
            return True

        def is_valid_state(self, entity_state: State) -> bool:
            coordinator = coordinator_of(self._hass, entity_state.entity_id)
            if coordinator is None or not coordinator.data:
                return False
            since = dt_util.utcnow() - self._window
            return any(
                (when := quake_time(quake)) is not None
                and when >= since
                and (self._minimum <= 0 or (quake["magnitude"] is not None and quake["magnitude"] >= self._minimum))
                for quake in coordinator.data["quakes"].values()
            )

    CONDITIONS = {"recent_earthquake": _RecentEarthquake}


async def async_get_conditions(hass: HomeAssistant) -> dict[str, type[Condition]]:
    """Return the conditions of this integration."""
    return CONDITIONS
