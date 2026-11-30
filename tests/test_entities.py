"""A complete entry, from setup to unload: the three sensors and the map
markers of the earthquakes, which appear, follow a revision by the SED,
go unavailable with the service and leave with their earthquake. The SED
answer is faked."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import device_registry as dr, entity_registry as er, issue_registry as ir
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.sed_earthquakes.const import DOMAIN, FDSN_URL, VERSION
from custom_components.sed_earthquakes.device import display_radius
from custom_components.sed_earthquakes.frontend import FRONTEND_URL_BASE, STRATEGY_URL, async_serve_frontend
from custom_components.sed_earthquakes.geo_location import (
    SedEarthquakeEvent,
    _async_remove_marker,
    _remove_stale_marker_registry_entries,
)

from .test_repairs import DATA

HEADER = "#EventID|Time|Latitude|Longitude|Depth/km|Author|Catalog|Contributor|ContributorID|MagType|Magnitude|MagAuthor|EventLocationName"
EVENT = "smi:ch.ethz.sed/sc25a/Event/"


def _row(event: str, time: str, magnitude: str, place: str, lat: str = "46.9517", lon: str = "7.4389", depth: str = "8.2") -> str:
    event_id = f"{EVENT}{event}" if event else ""
    return f"{event_id}|{time}|{lat}|{lon}|{depth}|SED|SED||SED|MLhc|{magnitude}|SED|{place}"


def _text(*rows: str) -> str:
    return "\n".join((HEADER, *rows)) + "\n"


BERN = _row("2026aaaaaa", "2026-11-08T22:14:03.1Z", "2.31", "Bern BE")
ZURICH = _row("2026bbbbbb", "2026-11-08T20:01:00.0Z", "4.2", "Zürich ZH", lat="47.3769", lon="8.5417")
BASEL = _row("2026cccccc", "2026-11-07T09:30:00.0Z", "2.6", "Basel BS", lat="47.5596", lon="7.5886")
UNRATED = _row("2026dddddd", "2026-11-06T03:00:00.0Z", "n/a", "", depth="deep")  # no usable magnitude, depth or place
NO_ID = _row("", "2026-11-08T23:00:00.0Z", "5.0", "Nowhere")
FOUR = _text(BERN, ZURICH, BASEL, UNRATED, NO_ID)


def _entry(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, unique_id="46.95_7.45_150.0", title="SED", data=DATA, entry_id="01JTESTENTRY000000000AB12")
    entry.add_to_hass(hass)
    return entry


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def _answer(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, entry: MockConfigEntry, **response) -> None:
    aioclient_mock.clear_requests()
    aioclient_mock.get(FDSN_URL, **response)
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()


def _state(hass: HomeAssistant, entity_id: str) -> State:
    state = hass.states.get(entity_id)
    assert state is not None, f"{entity_id} is missing"
    return state


def _marker_id(hass: HomeAssistant, entry: MockConfigEntry, event: str) -> str | None:
    return er.async_get(hass).async_get_entity_id("geo_location", DOMAIN, f"{DOMAIN}_{entry.entry_id}_{EVENT}{event}")


# ----- sensors -------------------------------------------------------------------


async def test_sensors_of_a_loaded_entry(hass: HomeAssistant, enable_custom_integrations, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(FDSN_URL, text=FOUR)
    entry = _entry(hass)
    await _setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED

    count = _state(hass, "sensor.sed_earthquakes_count_150km_ab12")
    assert count.state == "4"  # the row without an event id is skipped
    assert (count.attributes["radius_km"], count.attributes["min_magnitude"], count.attributes["time_window_days"]) == (150.0, 1.0, 30)
    assert (count.attributes["strongest_quake"]["place"], count.attributes["strongest_quake"]["magnitude"]) == ("Zürich ZH", 4.2)
    assert count.attributes["magnitude_scale"]

    latest = _state(hass, "sensor.sed_earthquakes_latest_150km_ab12")
    assert (latest.state, latest.attributes["device_class"]) == ("2026-11-08T22:14:03+00:00", "timestamp")
    assert (latest.attributes["magnitude"], latest.attributes["place"], latest.attributes["depth_km"]) == (2.31, "Bern BE", 8.2)
    assert latest.attributes["event_id"] == f"{EVENT}2026aaaaaa"

    summary = _state(hass, "sensor.sed_earthquakes_latest_summary_150km_ab12")
    assert summary.state.startswith("Bern BE · M 2.3 · ") and "2026" in summary.state
    assert (summary.attributes["time"], summary.attributes["magnitude_type"]) == ("2026-11-08T22:14:03.1Z", "MLhc")

    device = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)[0]
    assert (device.name, device.sw_version) == ("SED Earthquakes Switzerland (Radius 150 km)", VERSION)
    request = aioclient_mock.mock_calls[0]
    assert (request[1].host, request[1].query["format"], request[1].query["eventtype"]) == ("eida.ethz.ch", "text", "earthquake")


async def test_sensors_with_little_or_nothing_known(hass: HomeAssistant, enable_custom_integrations, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(FDSN_URL, text=_text())
    entry = _entry(hass)
    await _setup(hass, entry)
    count = _state(hass, "sensor.sed_earthquakes_count_150km_ab12")
    assert (count.state, count.attributes["strongest_quake"]) == ("0", None)
    for entity_id in ("sensor.sed_earthquakes_latest_150km_ab12", "sensor.sed_earthquakes_latest_summary_150km_ab12"):
        state = _state(hass, entity_id)
        assert state.state == "unknown" and "place" not in state.attributes

    # An earthquake without a magnitude, with a time that carries no zone: read as UTC.
    await _answer(hass, aioclient_mock, entry, text=_text(_row("2026eeeeee", "2026-11-09T05:00:00", "", "Chur GR")))
    assert _state(hass, "sensor.sed_earthquakes_latest_150km_ab12").state == "2026-11-09T05:00:00+00:00"
    summary = _state(hass, "sensor.sed_earthquakes_latest_summary_150km_ab12").state
    assert summary.startswith("Chur GR · ") and " M " not in summary

    # A time nobody can read: no timestamp, and the summary does without it.
    await _answer(hass, aioclient_mock, entry, text=_text(_row("2026ffffff", "sometime", "1.0", "Sion VS"), _row("2026gggggg", "", "3.0", "Visp VS")))
    assert _state(hass, "sensor.sed_earthquakes_latest_150km_ab12").state == "unknown"
    assert _state(hass, "sensor.sed_earthquakes_latest_summary_150km_ab12").state == "Sion VS · M 1.0"
    assert _state(hass, "sensor.sed_earthquakes_count_150km_ab12").attributes["strongest_quake"]["place"] == "Visp VS"

    entry.runtime_data.async_set_updated_data(None)  # nothing known at all
    await hass.async_block_till_done()
    assert _state(hass, "sensor.sed_earthquakes_count_150km_ab12").state == "0"
    assert _state(hass, "sensor.sed_earthquakes_latest_150km_ab12").state == "unknown"


# ----- map markers ---------------------------------------------------------------


async def test_markers_appear_follow_revisions_and_leave(hass: HomeAssistant, enable_custom_integrations, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(FDSN_URL, text=FOUR)
    entry = _entry(hass)
    await _setup(hass, entry)
    registry = er.async_get(hass)

    bern = _state(hass, "geo_location.sed_earthquake_2026aaaaaa_ab12")  # the public part of the event id
    assert bern.attributes["friendly_name"].endswith("M2.31 – Bern BE")
    assert (bern.attributes["source"], bern.attributes["icon"], bern.attributes["unit_of_measurement"]) == (DOMAIN, "mdi:circle-small", "km")
    assert (bern.attributes["magnitude"], bern.attributes["depth_km"], bern.attributes["time"]) == (2.31, 8.2, "2026-11-08T22:14:03.1Z")
    assert float(bern.state) < 1.0  # kilometres from the configured place
    assert _state(hass, "geo_location.sed_earthquake_2026bbbbbb_ab12").attributes["icon"] == "mdi:alert-octagon"
    assert _state(hass, "geo_location.sed_earthquake_2026cccccc_ab12").attributes["icon"] == "mdi:alert"
    unrated = _state(hass, "geo_location.sed_earthquake_2026dddddd_ab12")
    assert (unrated.attributes["icon"], unrated.attributes["magnitude"], unrated.attributes["depth_km"]) == ("mdi:pulse", None, None)
    assert "M?" in unrated.attributes["friendly_name"]
    assert registry.async_get(bern.entity_id).hidden_by is er.RegistryEntryHider.INTEGRATION  # not on the default map

    # The SED revises Bern and Zürich ages out of the window.
    revised = _row("2026aaaaaa", "2026-11-08T22:14:03.1Z", "3.1", "Köniz BE", lat="46.9244", lon="7.4146")
    await _answer(hass, aioclient_mock, entry, text=_text(revised, BASEL, UNRATED))
    bern = _state(hass, "geo_location.sed_earthquake_2026aaaaaa_ab12")  # the same entity
    assert bern.attributes["friendly_name"].endswith("M3.1 – Köniz BE")
    assert (bern.attributes["latitude"], bern.attributes["icon"]) == (46.9244, "mdi:alert")
    assert hass.states.get("geo_location.sed_earthquake_2026bbbbbb_ab12") is None
    assert _marker_id(hass, entry, "2026bbbbbb") is None  # an expired event never returns: its registry row goes too

    # The service fails: markers and sensors are unavailable, and return unchanged.
    await _answer(hass, aioclient_mock, entry, status=503)
    assert _state(hass, "geo_location.sed_earthquake_2026aaaaaa_ab12").state == "unavailable"
    assert _state(hass, "sensor.sed_earthquakes_count_150km_ab12").state == "unavailable"
    await _answer(hass, aioclient_mock, entry, text=_text(revised, BASEL, UNRATED))
    assert _state(hass, "geo_location.sed_earthquake_2026aaaaaa_ab12").attributes["magnitude"] == 3.1
    assert _state(hass, "sensor.sed_earthquakes_count_150km_ab12").state == "3"


async def test_markers_of_older_versions_are_migrated_and_stale_ones_removed(
    hass: HomeAssistant, enable_custom_integrations, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(FDSN_URL, text=_text(BERN, ZURICH))
    entry = _entry(hass)
    registry = er.async_get(hass)
    scoped = f"{DOMAIN}_{entry.entry_id}_"

    def marker(unique_id: str, name: str, platform: str = DOMAIN):
        return registry.async_get_or_create("geo_location", platform, unique_id, config_entry=entry, suggested_object_id=name)

    unscoped = marker(f"{DOMAIN}_{EVENT}2026aaaaaa", "bern_kept")  # keyed by the event alone, as before
    marker(f"{scoped}{EVENT}2026bbbbbb", "zurich_new")
    duplicate = marker(f"{DOMAIN}_{EVENT}2026bbbbbb", "zurich_old")  # its migrated twin exists already
    expired = marker(f"{scoped}{EVENT}2025zzzzzz", "expired")  # an earthquake that aged out while HA was off
    odd = marker("something_else", "odd")  # ours, but no id the sync would create
    foreign = marker("their_marker", "foreign", platform="another_integration")
    sensor = registry.async_get_or_create("sensor", DOMAIN, f"{entry.entry_id}_count", config_entry=entry, suggested_object_id="kept_count")

    await _setup(hass, entry)
    assert registry.async_get(unscoped.entity_id).unique_id == f"{scoped}{EVENT}2026aaaaaa"  # same entity id, new unique id
    assert _state(hass, "geo_location.bern_kept").attributes["magnitude"] == 2.31
    assert _state(hass, "geo_location.zurich_new").attributes["magnitude"] == 4.2
    for gone in (duplicate, expired, odd):
        assert registry.async_get(gone.entity_id) is None, gone.entity_id
    assert registry.async_get(foreign.entity_id) is not None
    assert _state(hass, sensor.entity_id).state == "2"

    # Without data nothing is known about what is current: the registry is left alone.
    _remove_stale_marker_registry_entries(registry, entry.entry_id, None)
    assert registry.async_get(unscoped.entity_id) is not None


async def test_a_marker_outside_home_assistant_and_one_without_a_registry_row(
    hass: HomeAssistant, enable_custom_integrations, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(FDSN_URL, text=_text(BERN))
    entry = _entry(hass)
    await _setup(hass, entry)
    quake = dict(entry.runtime_data.data["quakes"][f"{EVENT}2026aaaaaa"])
    loose = SedEarthquakeEvent(hass, entry.runtime_data, entry, {**quake, "event_id": f"{EVENT}2026hhhhhh"})
    loose.async_apply_revision({**quake, "event_id": f"{EVENT}2026hhhhhh", "magnitude": 1.2})  # not added yet: nothing to write
    assert loose.name.endswith("M1.2 – Bern BE") and loose.available is True

    unregistered = SimpleNamespace(unique_id="not_in_the_registry", async_remove=AsyncMock())
    _async_remove_marker(hass, er.async_get(hass), unregistered)
    await hass.async_block_till_done()
    unregistered.async_remove.assert_awaited_once_with(force_remove=True)


# ----- setup and unload ----------------------------------------------------------


async def test_setup_survives_a_dashboard_file_that_cannot_be_served_and_unloads(
    hass: HomeAssistant, enable_custom_integrations, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.get(FDSN_URL, text=FOUR)
    entry = _entry(hass)
    with patch("custom_components.sed_earthquakes.async_serve_frontend", side_effect=RuntimeError("no http")):
        await _setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED

    for _ in range(3):
        await _answer(hass, aioclient_mock, entry, status=503)
    issues = ir.async_get(hass)
    issue = issues.async_get_issue(DOMAIN, f"unreachable_{entry.entry_id}")
    assert issue.translation_placeholders == {"host": "eida.ethz.ch", "error": "HTTP 503"}

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert issues.async_get_issue(DOMAIN, f"unreachable_{entry.entry_id}") is None
    assert _state(hass, "sensor.sed_earthquakes_count_150km_ab12").state == "unavailable"


async def test_setup_is_retried_while_the_service_is_down(hass: HomeAssistant, enable_custom_integrations, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(FDSN_URL, status=503)
    entry = _entry(hass)
    await _setup(hass, entry)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert hass.states.get("sensor.sed_earthquakes_count_150km_ab12") is None


async def test_dashboard_file_is_served_once() -> None:
    hass = SimpleNamespace(data={})
    with patch("custom_components.sed_earthquakes.frontend.async_serve_files", AsyncMock()) as serve:
        await async_serve_frontend(hass)
        await async_serve_frontend(hass)
    serve.assert_awaited_once()
    assert serve.await_args.args[1] == FRONTEND_URL_BASE


async def test_dashboard_file_is_checked_on_every_page_load(hass: HomeAssistant, hass_client_no_auth) -> None:
    assert await async_setup_component(hass, "http", {})
    await async_serve_frontend(hass)
    client = await hass_client_no_auth()
    response = await client.get(STRATEGY_URL)
    assert response.status == 200
    assert response.headers["Cache-Control"] == "no-cache"
    assert "swiss-earthquakes" in await response.text()


def test_radius_in_names() -> None:
    assert [display_radius(r) for r in (150.0, 150, 12.5, "80", None, "wide")] == ["150", "150", "12.5", "80", "None", "wide"]
