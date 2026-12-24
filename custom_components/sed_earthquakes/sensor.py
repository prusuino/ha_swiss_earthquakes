"""Extra sensors: earthquake count + latest earthquake within the configured radius/time window."""
from __future__ import annotations

from typing import Any

from datetime import datetime
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import CONF_DAYS, CONF_MIN_MAGNITUDE, CONF_RADIUS_KM, DOMAIN
from .coordinator import SedEarthquakesCoordinator
from .device import device_info, entry_suffix
from .localization import magnitude_scale, t

ATTRIBUTION = "Data: Swiss Seismological Service SED, ETH Zurich"

# Read-only entities fed by the entry's coordinator: nothing to limit.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: SedEarthquakesCoordinator = entry.runtime_data
    async_add_entities(
        [
            SedEarthquakeCountSensor(hass, coordinator, entry),
            SedLatestEarthquakeSensor(hass, coordinator, entry),
            SedLatestEarthquakeSummarySensor(hass, coordinator, entry),
        ]
    )


def _latest(quakes: list[dict[str, Any]]) -> dict[str, Any] | None:
    return max((q for q in quakes if q.get("time")), key=lambda q: q["time"], default=None)


class SedEarthquakeCountSensor(CoordinatorEntity[SedEarthquakesCoordinator], SensorEntity):
    """Number of earthquakes currently recorded within the configured radius/time window."""

    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_translation_key = "count"

    def __init__(
        self, hass: HomeAssistant, coordinator: SedEarthquakesCoordinator, entry: ConfigEntry
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._hass_ref = hass
        self._attr_unique_id = f"{entry.entry_id}_count"
        self._attr_device_info = device_info(hass, entry)
        radius = entry.data[CONF_RADIUS_KM]
        # Suggested id only (see entry_suffix): existing entities keep theirs.
        self.entity_id = f"sensor.sed_earthquakes_count_{round(radius)}km_{entry_suffix(entry)}"

    @property
    def native_value(self) -> StateType:
        result: StateType = (self.coordinator.data or {}).get("count", 0)
        return result

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        quakes = list((self.coordinator.data or {}).get("quakes", {}).values())
        strongest = max(
            (q for q in quakes if q.get("magnitude") is not None),
            key=lambda q: q["magnitude"],
            default=None,
        )
        return {
            "radius_km": self._entry.data.get(CONF_RADIUS_KM),
            "min_magnitude": self._entry.data.get(CONF_MIN_MAGNITUDE),
            "time_window_days": self._entry.data.get(CONF_DAYS),
            "strongest_quake": strongest,
            "magnitude_scale": magnitude_scale(self._hass_ref),
        }


class SedLatestEarthquakeSensor(CoordinatorEntity[SedEarthquakesCoordinator], SensorEntity):
    """Time of the most recent earthquake within the configured radius.

    State = timestamp (device_class timestamp) so automations can reliably
    trigger on a new event — even if a new quake happens to have the same
    magnitude as the previous one. Details as attributes.
    """

    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_translation_key = "latest"

    def __init__(
        self, hass: HomeAssistant, coordinator: SedEarthquakesCoordinator, entry: ConfigEntry
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_latest"
        self._attr_device_info = device_info(hass, entry)
        radius = entry.data[CONF_RADIUS_KM]
        self.entity_id = f"sensor.sed_earthquakes_latest_{round(radius)}km_{entry_suffix(entry)}"

    def _quake(self) -> dict[str, Any] | None:
        quakes = list((self.coordinator.data or {}).get("quakes", {}).values())
        return _latest(quakes)

    @property
    def native_value(self) -> datetime | None:
        q = self._quake()
        if not q or not q.get("time"):
            return None
        parsed = dt_util.parse_datetime(q["time"])
        if parsed is None:
            return None
        return dt_util.as_utc(parsed) if parsed.tzinfo else parsed.replace(tzinfo=dt_util.UTC)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        q = self._quake()
        if not q:
            return {}
        return {
            "magnitude": q.get("magnitude"),
            "magnitude_type": q.get("magnitude_type"),
            "depth_km": q.get("depth_km"),
            "place": q.get("place"),
            "distance_km": q.get("distance_km"),
            "event_id": q.get("event_id"),
        }


class SedLatestEarthquakeSummarySensor(
    CoordinatorEntity[SedEarthquakesCoordinator], SensorEntity
):
    """Human-readable one-line summary of the most recent earthquake.

    State = "<place> · M <magnitude> · <local date/time>", e.g. for a
    glanceable dashboard tile. Automations should trigger on the timestamp
    sensor instead — two quakes at the same place with the same magnitude
    would not change this state.
    """

    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION
    _attr_translation_key = "latest_summary"

    def __init__(
        self, hass: HomeAssistant, coordinator: SedEarthquakesCoordinator, entry: ConfigEntry
    ) -> None:
        super().__init__(coordinator)
        self._entry = entry
        self._hass_ref = hass
        self._attr_unique_id = f"{entry.entry_id}_latest_summary"
        self._attr_device_info = device_info(hass, entry)
        radius = entry.data[CONF_RADIUS_KM]
        self.entity_id = (
            f"sensor.sed_earthquakes_latest_summary_{round(radius)}km_{entry_suffix(entry)}"
        )

    def _quake(self) -> dict[str, Any] | None:
        quakes = list((self.coordinator.data or {}).get("quakes", {}).values())
        return _latest(quakes)

    def _local_time_str(self, q: dict[str, Any]) -> str | None:
        parsed = dt_util.parse_datetime(q.get("time") or "")
        if parsed is None:
            return None
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt_util.UTC)
        return dt_util.as_local(parsed).strftime(t("summary_date_format", self._hass_ref))

    @property
    def native_value(self) -> StateType:
        q = self._quake()
        if not q:
            return None
        place = q.get("place") or t("unknown_place", self._hass_ref)
        parts = [place]
        if q.get("magnitude") is not None:
            parts.append(f"M {q['magnitude']:.1f}")
        when = self._local_time_str(q)
        if when:
            parts.append(when)
        return " · ".join(parts)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        q = self._quake()
        if not q:
            return {}
        return {
            "place": q.get("place"),
            "magnitude": q.get("magnitude"),
            "magnitude_type": q.get("magnitude_type"),
            "time": q.get("time"),
            "depth_km": q.get("depth_km"),
            "distance_km": q.get("distance_km"),
            "event_id": q.get("event_id"),
        }
