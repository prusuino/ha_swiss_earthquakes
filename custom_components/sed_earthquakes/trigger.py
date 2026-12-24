"""Triggers for Swiss Earthquakes (SED).

"Earthquake detected" for the automation editor's trigger list, with an
optional minimum magnitude. The target is the latest-earthquake entity of a
location; all earthquakes of that location are compared by their event id
after every refresh. A target that expands to other entities (a device, an
area) is narrowed to the ones this integration created.

The trigger platform API arrived in Home Assistant 2026.10. On an older
version the module still imports, but offers no triggers.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any, cast

from homeassistant.components.sensor import DOMAIN as SENSOR_DOMAIN, SensorDeviceClass
from homeassistant.const import ATTR_ENTITY_ID, CONF_FOR, CONF_OPTIONS, CONF_TARGET, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, State, callback
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.event import async_call_later
from homeassistant.util import dt as dt_util

try:  # Home Assistant 2026.10 and newer validate with probatio
    import probatio as vol
except ImportError:  # pragma: no cover - older Home Assistant
    import voluptuous as vol  # type: ignore[no-redef]

from .const import DOMAIN, SIGNAL_REFRESHED
from .coordinator import SedEarthquakesCoordinator, coordinator_of, quake_time

if TYPE_CHECKING:
    from homeassistant.helpers.trigger import NotTriggeredReasonReporter, TriggerActionRunner, TriggerConfig

CONF_MINIMUM_MAGNITUDE = "minimum_magnitude"

# An earthquake that turns up (or is rated higher) this long after it
# happened is still announced; older ones are no news any more.
LATE_PUBLICATION = timedelta(hours=24)

QUAKE_ATTRIBUTES = ("magnitude", "magnitude_type", "depth_km", "place", "distance_km", "event_id")


def _state_of(entity_id: str, quake: dict[str, Any], shown: State | None) -> State:
    """The entity's state for an earthquake: what it shows, or what it would
    show if this earthquake were the latest one, so that a notification
    built from trigger.to_state names the right event."""
    if shown is not None and shown.attributes.get("event_id") == quake["event_id"]:
        return shown
    when = quake_time(quake)
    attributes = {**(shown.attributes if shown else {}), **{key: quake.get(key) for key in QUAKE_ATTRIBUTES}}
    return State(entity_id, when.isoformat(timespec="seconds") if when else STATE_UNKNOWN, attributes)

try:
    from homeassistant.helpers.automation import DomainSpec
    from homeassistant.helpers.trigger import (
        ATTR_BEHAVIOR,
        BEHAVIOR_ALL,
        BEHAVIOR_EACH,
        BEHAVIOR_FIRST,
        EntityTriggerBase,
        Trigger,
    )
except ImportError:  # Home Assistant before 2026.10: no trigger platform API
    TRIGGERS: dict[str, type[Trigger]] = {}
else:
    LATEST_DOMAIN_SPECS = {SENSOR_DOMAIN: DomainSpec(device_class=SensorDeviceClass.TIMESTAMP)}

    # The core's entity-state schema (target + behavior + for) plus the
    # magnitude option, spelled out because the nested options mapping
    # cannot be extended in place.
    EARTHQUAKE_SCHEMA = vol.Schema(
        {
            vol.Required(CONF_TARGET): cv.TARGET_FIELDS,
            vol.Required(CONF_OPTIONS, default={}): {
                vol.Required(ATTR_BEHAVIOR, default=BEHAVIOR_EACH): vol.In(
                    [BEHAVIOR_FIRST, BEHAVIOR_ALL, BEHAVIOR_EACH]
                ),
                vol.Optional(CONF_FOR): cv.positive_time_period,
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

    @dataclass
    class _Known:
        """What the trigger knows about the earthquakes of one location."""

        settings: dict[str, Any]
        since: datetime  # the last successful refresh
        shown: State | None  # the entity at that time
        # Earthquakes that already reached the minimum magnitude. Kept for
        # good, so that one the SED withdraws and restores stays announced.
        reached: set[str]

    class _EarthquakeDetected(EntityTriggerBase):
        """A new earthquake was recorded at a location.

        Fires once per earthquake, when it first reaches the minimum
        magnitude: also for one that is not the newest (a strong one followed
        by an aftershock before the next refresh, one published late) and for
        one the SED rates higher after its review. A corrected origin time or
        a withdrawn event is no new earthquake.

        The latest-earthquake entity only stands for its location. Its state
        cannot tell all of this, so the earthquakes are compared by event id
        after every successful refresh. The core class still resolves the
        target (through entity_filter) and records in the trace why a change
        did not fire, but its own state comparison does not run the actions."""

        _domain_specs = LATEST_DOMAIN_SPECS
        _schema = EARTHQUAKE_SCHEMA

        def __init__(self, hass: HomeAssistant, config: TriggerConfig) -> None:
            super().__init__(hass, config)
            self._minimum = float(self._options.get(CONF_MINIMUM_MAGNITUDE) or 0.0)
            self._behavior = self._options.get(ATTR_BEHAVIOR, BEHAVIOR_EACH)
            self._entities: set[str] = set()
            self._known: dict[str, _Known] = {}

        def entity_filter(self, entities: set[str]) -> set[str]:
            self._entities = _own_entities(self._hass, super().entity_filter(entities))
            for entity_id in self._entities:
                if (coordinator := coordinator_of(self._hass, entity_id)) is not None:
                    self._learn(entity_id, coordinator)
            return self._entities

        def _strong_enough(self, magnitude: float | None) -> bool:
            return self._minimum <= 0 or (magnitude is not None and float(magnitude) >= self._minimum)

        def _learn(self, entity_id: str, coordinator: SedEarthquakesCoordinator) -> bool:
            """Take the earthquakes of a location as known, without announcing
            them: when it is seen for the first time and when its settings
            were changed (a larger radius brings old earthquakes along)."""
            settings = dict(coordinator.config_entry.data) if coordinator.config_entry else {}
            known = self._known.get(entity_id)
            if coordinator.data is None or (known is not None and known.settings == settings):
                return False
            self._known[entity_id] = _Known(
                settings,
                dt_util.utcnow(),
                self._hass.states.get(entity_id),
                {i for i, quake in coordinator.data["quakes"].items() if self._strong_enough(quake["magnitude"])},
            )
            return True

        def _new_quakes(self, entity_id: str, coordinator: SedEarthquakesCoordinator) -> list[dict[str, Any]]:
            """The earthquakes to announce, the strongest first: an automation
            in single mode drops what comes while it runs."""
            known = self._known[entity_id]
            since = known.since - LATE_PUBLICATION
            known.since = dt_util.utcnow()
            new = []
            for event_id, quake in coordinator.data["quakes"].items():
                if event_id in known.reached or not self._strong_enough(quake["magnitude"]):
                    continue
                known.reached.add(event_id)
                if (when := quake_time(quake)) is not None and when >= since:
                    new.append(quake)
            return sorted(new, key=lambda quake: quake["magnitude"] or 0.0, reverse=True)

        def _others_allow(self, entity_id: str) -> bool:
            """The behavior option: "first" fires while no other location has
            a matching latest earthquake, "all" when every other one has."""
            if self._behavior == BEHAVIOR_EACH:
                return True
            matches = [
                self._strong_enough(state.attributes.get("magnitude"))
                for other in self._entities - {entity_id}
                if (state := self._hass.states.get(other)) is not None
                and state.state not in (STATE_UNAVAILABLE, STATE_UNKNOWN)
            ]
            return all(matches) if self._behavior == BEHAVIOR_ALL else not any(matches)

        def _still_valid(self, entity_id: str, event_id: str) -> bool:
            """After the "for" duration: neither withdrawn nor rated lower.
            During an outage the last data counts, so nothing gets lost."""
            coordinator = coordinator_of(self._hass, entity_id)
            if coordinator is None or coordinator.data is None:
                return True
            quake = coordinator.data["quakes"].get(event_id)
            return quake is not None and self._strong_enough(quake["magnitude"])

        async def async_attach_runner(self, run_action: TriggerActionRunner, *args: Any, **kwargs: Any) -> CALLBACK_TYPE:
            timers: set[CALLBACK_TYPE] = set()

            @callback
            def announce(entity_id: str, quake: dict[str, Any], from_state: State | None) -> None:
                shown = self._hass.states.get(entity_id)
                to_state = _state_of(entity_id, quake, shown)
                duration = self._options.get(CONF_FOR)
                payload = {
                    ATTR_ENTITY_ID: entity_id,
                    "from_state": from_state or to_state,
                    "to_state": to_state,
                    "for": duration,
                }

                @callback
                def fire(_now: datetime | None = None) -> None:
                    run_action(payload, f"state of {entity_id}", to_state.context)

                if not duration:
                    fire()
                    return

                @callback
                def fire_after_duration(_now: datetime) -> None:
                    timers.discard(cancel)
                    if self._still_valid(entity_id, quake["event_id"]) and (
                        self._behavior != BEHAVIOR_ALL or self._others_allow(entity_id)
                    ):
                        fire()

                cancel = async_call_later(self._hass, duration, fire_after_duration)
                timers.add(cancel)

            @callback
            def refreshed(entry_id: str) -> None:
                registry = er.async_get(self._hass)
                for entity_id in sorted(self._entities):
                    reg_entry = registry.async_get(entity_id)
                    if reg_entry is None or reg_entry.config_entry_id != entry_id:
                        continue
                    coordinator = coordinator_of(self._hass, entity_id)
                    if coordinator is None or self._learn(entity_id, coordinator):
                        continue
                    known = self._known[entity_id]
                    from_state, known.shown = known.shown, self._hass.states.get(entity_id)
                    for quake in self._new_quakes(entity_id, coordinator):
                        if self._others_allow(entity_id):
                            announce(entity_id, quake, from_state)

            @callback
            def ignore(*_args: Any, **_kwargs: Any) -> None:
                """The core's state comparison: only for the target and the trace."""

            unsub_core = await super().async_attach_runner(cast("TriggerActionRunner", ignore), *args, **kwargs)
            unsub_refreshed = async_dispatcher_connect(self._hass, SIGNAL_REFRESHED, refreshed)

            @callback
            def detach() -> None:
                unsub_refreshed()
                unsub_core()
                for cancel in timers:
                    cancel()
                timers.clear()

            return detach

        def is_valid_state(self, state: State, report_not_triggered: NotTriggeredReasonReporter) -> bool:
            magnitude = state.attributes.get("magnitude")
            if self._minimum > 0 and magnitude is None:
                # The SED has not rated the event yet: it cannot pass a
                # magnitude threshold, say so in the trace.
                report_not_triggered("magnitude_unknown", entity_id=state.entity_id)
            return self._strong_enough(magnitude)

    TRIGGERS = {"earthquake_detected": _EarthquakeDetected}


async def async_get_triggers(hass: HomeAssistant) -> dict[str, type[Trigger]]:
    """Return the triggers of this integration."""
    return TRIGGERS
