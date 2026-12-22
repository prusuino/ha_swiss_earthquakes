"""The trigger "Earthquake detected" with real automations on a loaded
location, whose SED answer is faked: a new event, the first event after a
quiet time, an outage, revisions, aftershocks, the minimum magnitude."""
from __future__ import annotations

from datetime import timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_fire_time_changed, async_mock_service
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.sed_earthquakes import trigger
from custom_components.sed_earthquakes.const import CONF_RADIUS_KM, DOMAIN, FDSN_URL

from .test_repairs import DATA

HEADER = "#EventID|Time|Latitude|Longitude|Depth/km|Author|Catalog|Contributor|ContributorID|MagType|Magnitude|MagAuthor|EventLocationName"


class Sed:
    """One loaded location and the earthquakes the SED reports for it."""

    def __init__(self, hass: HomeAssistant, mock: AiohttpClientMocker, name: str = "ab12") -> None:
        self.hass = hass
        self.mock = mock
        self.entry = MockConfigEntry(domain=DOMAIN, unique_id=name, title="SED", data=DATA, entry_id=f"01JTESTENTRY000000000{name.upper()}")
        self.entry.add_to_hass(hass)

    @property
    def latest(self) -> str:
        entity_id = er.async_get(self.hass).async_get_entity_id("sensor", DOMAIN, f"{self.entry.entry_id}_latest")
        assert entity_id is not None
        return entity_id

    def answer(self, *quakes: tuple[str, float, float | None], **response) -> None:
        """Each earthquake: event id, age in minutes, magnitude."""
        rows = [
            f"{event}|{(dt_util.utcnow() - timedelta(minutes=age)).isoformat()}|46.95|7.44|8|SED|SED||SED|MLhc|{'' if magnitude is None else magnitude}|SED|Place {event}"
            for event, age, magnitude in quakes
        ]
        self.mock.clear_requests()
        self.mock.get(FDSN_URL, **(response or {"text": "\n".join((HEADER, *rows)) if rows else ""}))

    async def load(self, *quakes: tuple[str, float, float | None], **response) -> None:
        self.answer(*quakes, **response)
        await self.hass.config_entries.async_setup(self.entry.entry_id)
        await self.hass.async_block_till_done()

    async def refresh(self, *quakes: tuple[str, float, float | None], **response) -> None:
        self.answer(*quakes, **response)
        await self.entry.runtime_data.async_refresh()
        await self.hass.async_block_till_done()


@pytest.fixture
def sed(hass: HomeAssistant, enable_custom_integrations, aioclient_mock: AiohttpClientMocker) -> Sed:
    return Sed(hass, aioclient_mock)


class _Said:
    """The texts of the service calls so far, comparable with a list."""

    def __init__(self, calls: list) -> None:
        self._calls = calls

    def __eq__(self, other: object) -> bool:
        return [call.data["text"] for call in self._calls] == other

    def __repr__(self) -> str:
        return repr([call.data["text"] for call in self._calls])


async def _automation(hass: HomeAssistant, entity_ids, **options) -> _Said:
    """An automation on the trigger; returns what it would report."""
    calls = async_mock_service(hass, "test", "automation")
    assert await async_setup_component(hass, "automation", {"automation": {
        "alias": "Tell me",
        "mode": "queued",
        "trigger": {"trigger": "sed_earthquakes.earthquake_detected", "target": {"entity_id": entity_ids}, "options": options},
        "action": {"action": "test.automation", "data": {"text": "{{ trigger.to_state.attributes.event_id }} M{{ trigger.to_state.attributes.magnitude }}"}},
    }})
    await hass.async_block_till_done()
    assert hass.states.get("automation.tell_me") is not None, "the automation was rejected"

    return _Said(calls)


async def test_a_new_event_fires_once_and_other_integrations_are_ignored(hass: HomeAssistant, sed: Sed) -> None:
    assert set(await trigger.async_get_triggers(hass)) == {"earthquake_detected"}
    await sed.load(("one", 60, 2.4))
    foreign = er.async_get(hass).async_get_or_create("sensor", "backup", "x", original_device_class="timestamp").entity_id
    hass.states.async_set(foreign, "2026-11-23T10:00:00+00:00", {"device_class": "timestamp"})
    said = await _automation(hass, [sed.latest, foreign])
    hass.states.async_set(foreign, "2026-11-23T14:30:00+00:00", {"device_class": "timestamp"})
    await sed.refresh(("one", 60, 2.4))
    assert said == []
    await sed.refresh(("two", 5, 2.0), ("one", 60, 2.4))
    assert said == ["two M2.0"]
    await sed.refresh(("two", 5, 2.6), ("one", 60, 2.4))  # revised: no new earthquake
    assert said == ["two M2.0"]


async def test_the_first_earthquake_after_a_quiet_time_fires(hass: HomeAssistant, sed: Sed) -> None:
    await sed.load()
    said = await _automation(hass, sed.latest)
    assert hass.states.get(sed.latest).state == "unknown"
    await sed.refresh(("one", 5, 2.4))
    assert said == ["one M2.4"]
    await sed.refresh()
    await sed.refresh(("two", 5, 1.0))
    assert said == ["one M2.4", "two M1.0"]


async def test_an_outage_fires_only_for_a_new_event(hass: HomeAssistant, sed: Sed) -> None:
    await sed.load(("one", 60, 2.4))
    said = await _automation(hass, sed.latest)
    await sed.refresh(status=503)
    await sed.refresh(("one", 60, 2.4))
    assert said == []
    await sed.refresh(status=503)
    await sed.refresh(text="<html><body>Maintenance</body></html>")  # answered, but no data
    assert hass.states.get(sed.latest).state == "unavailable"  # not "no earthquakes"
    await sed.refresh(("two", 5, 3.0), ("one", 60, 2.4))
    assert said == ["two M3.0"]
    # a reload of the location is an outage as well
    sed.answer(("three", 1, 1.5), ("two", 5, 3.0), ("one", 60, 2.4))
    await hass.config_entries.async_reload(sed.entry.entry_id)
    await hass.async_block_till_done()
    assert said == ["two M3.0", "three M1.5"]


async def test_nothing_known_before_an_outage_stays_quiet(hass: HomeAssistant, sed: Sed) -> None:
    await sed.load(("one", 60, 2.4))
    await hass.config_entries.async_unload(sed.entry.entry_id)
    said = await _automation(hass, sed.latest)  # the automation starts first
    await sed.load(("two", 5, 3.0), ("one", 60, 2.4))  # of unknown age for the automation
    assert said == []
    await sed.refresh(("three", 1, 1.0), ("two", 5, 3.0), ("one", 60, 2.4))
    assert said == ["three M1.0"]


async def test_a_strong_earthquake_behind_an_aftershock_fires(hass: HomeAssistant, sed: Sed) -> None:
    await sed.load(("old", 900, 3.5))
    said = await _automation(hass, sed.latest, minimum_magnitude=3)
    await sed.refresh(("after", 2, 1.2), ("main", 6, 4.5), ("old", 900, 3.5))
    assert hass.states.get(sed.latest).attributes["event_id"] == "after"
    assert said == ["main M4.5"]  # and to_state describes the main shock
    # one that is published late, the latest event stays the same
    await sed.refresh(("after", 2, 1.2), ("late", 4, 3.1), ("main", 6, 4.5), ("old", 900, 3.5))
    assert said == ["main M4.5", "late M3.1"]


async def test_two_new_earthquakes_fire_the_strongest_first(hass: HomeAssistant, sed: Sed) -> None:
    await sed.load()
    said = await _automation(hass, sed.latest)
    await sed.refresh(("unrated", 1, None), ("after", 2, 1.2), ("main", 6, 4.5))
    assert said == ["main M4.5", "after M1.2", "unrated MNone"]


async def test_a_higher_rating_fires_once(hass: HomeAssistant, sed: Sed) -> None:
    await sed.load()
    said = await _automation(hass, sed.latest, minimum_magnitude=3)
    await sed.refresh(("one", 5, 2.8))
    await sed.refresh(("two", 1, None), ("one", 5, 2.8))
    assert said == []
    await sed.refresh(("two", 1, None), ("one", 5, 3.3))
    await sed.refresh(("two", 1, None), ("one", 5, 2.9))
    await sed.refresh(("two", 1, None), ("one", 5, 3.1))
    assert said == ["one M3.3"]
    await sed.refresh(("two", 1, 3.4), ("one", 5, 3.1))
    assert said == ["one M3.3", "two M3.4"]


async def test_a_corrected_time_or_a_withdrawn_event_does_not_fire(hass: HomeAssistant, sed: Sed) -> None:
    await sed.load(("two", 30, 2.0), ("one", 60, 2.4))
    said = await _automation(hass, sed.latest)
    await sed.refresh(("two", 29, 2.0), ("one", 60, 2.4))  # origin time corrected
    await sed.refresh(("one", 60, 2.4))  # withdrawn: the older one is the latest again
    assert hass.states.get(sed.latest).attributes["event_id"] == "one"
    await sed.refresh(("two", 29, 2.0), ("one", 60, 2.4))  # and restored
    assert said == []


async def test_old_earthquakes_that_turn_up_do_not_fire(hass: HomeAssistant, sed: Sed) -> None:
    await sed.load(("one", 60, 2.4))
    said = await _automation(hass, sed.latest)
    await sed.refresh(("one", 60, 2.4), ("last week", 9000, 4.0))
    # a larger radius brings its earthquakes along
    sed.answer(("far", 30, 4.0), ("one", 60, 2.4))
    hass.config_entries.async_update_entry(sed.entry, data={**DATA, CONF_RADIUS_KM: 500.0})
    await hass.config_entries.async_reload(sed.entry.entry_id)
    await hass.async_block_till_done()
    assert said == []
    await sed.refresh(("new", 1, 1.0), ("far", 30, 4.0), ("one", 60, 2.4))
    assert said == ["new M1.0"]


async def test_for_a_duration(hass: HomeAssistant, sed: Sed) -> None:
    await sed.load()
    said = await _automation(hass, sed.latest, minimum_magnitude=3, **{"for": "00:05:00"})
    await sed.refresh(("wrong", 2, 3.5), ("right", 3, 3.2))
    await sed.refresh(("right", 3, 3.2))  # one is withdrawn
    await sed.refresh(status=503)  # an outage does not swallow the other
    assert said == []
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=6))
    await hass.async_block_till_done()
    assert said == ["right M3.2"]
    # switching the automation off drops a waiting one
    await sed.refresh(("next", 1, 3.9), ("right", 3, 3.2))
    await hass.services.async_call("automation", "turn_off", {"entity_id": "automation.tell_me"}, blocking=True)
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=12))
    await hass.async_block_till_done()
    assert said == ["right M3.2"]


@pytest.mark.parametrize(("behavior", "expected"), [("each", ["a M3.5", "b M3.6"]), ("first", ["a M3.5"]), ("all", ["b M3.6"])])
async def test_behavior_with_two_locations(hass: HomeAssistant, sed: Sed, behavior: str, expected: list[str]) -> None:
    other = Sed(hass, sed.mock, "cd34")
    # both entries are set up together with the integration
    await sed.load(("old", 60, 1.0))
    said = await _automation(hass, [sed.latest, other.latest], minimum_magnitude=3, behavior=behavior)
    await sed.refresh(("a", 5, 3.5), ("old", 60, 1.0))
    await other.refresh(("b", 4, 3.6), ("old", 60, 1.0))
    assert said == expected
