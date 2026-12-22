"""Smaller parts: the reconfigure dialog off its main path, certificate and
connection errors in words, the condition "recent earthquake", the
diagnostics download, and the behavior on a Home Assistant too old for
triggers and conditions."""
from __future__ import annotations

import importlib
import json
import ssl
import sys
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch

import aiohttp
import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.sed_earthquakes import condition, trigger
from custom_components.sed_earthquakes.const import CONF_MIN_MAGNITUDE, CONF_RADIUS_KM, DOMAIN, FDSN_URL
from custom_components.sed_earthquakes.coordinator import classify_error, describe_error
from custom_components.sed_earthquakes.diagnostics import (
    MAX_ITEMS,
    MAX_TEXT,
    REDACTED,
    _compact,
    _coordinator_info,
    async_get_config_entry_diagnostics,
)

from .test_config_flow import INPUT, fake_sed  # noqa: F401 - fake_sed is a fixture
from .test_entities import FOUR
from .test_repairs import DATA
from .test_trigger import Sed, sed  # noqa: F401 - sed is a fixture

# ----- reconfigure ---------------------------------------------------------------


async def _reconfigure(hass: HomeAssistant, entry: MockConfigEntry, user_input: dict) -> dict:
    with patch("custom_components.sed_earthquakes.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id}
        )
        result = await hass.config_entries.flow.async_configure(result["flow_id"], user_input)
        await hass.async_block_till_done()
    return result


def _home(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, unique_id="46.95_7.45_150.0", title="SED", data=DATA)
    entry.add_to_hass(hass)
    return entry


async def test_reconfigure_with_the_same_place_keeps_the_unique_id(hass: HomeAssistant, enable_custom_integrations, fake_sed) -> None:
    entry = _home(hass)
    result = await _reconfigure(hass, entry, {**INPUT, CONF_MIN_MAGNITUDE: 2.5})
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "reconfigure_successful")
    assert (entry.unique_id, entry.data[CONF_MIN_MAGNITUDE]) == ("46.95_7.45_150.0", 2.5)


async def test_reconfigure_shows_a_rejected_value_again(hass: HomeAssistant, enable_custom_integrations, fake_sed) -> None:
    entry = _home(hass)
    result = await _reconfigure(hass, entry, {**INPUT, CONF_RADIUS_KM: 0})
    assert (result["type"], result["step_id"], result["errors"]) == (FlowResultType.FORM, "reconfigure", {CONF_RADIUS_KM: "invalid_radius"})
    assert entry.data[CONF_RADIUS_KM] == 150.0


async def test_reconfigure_while_the_service_is_down(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry = _home(hass)
    with patch("custom_components.sed_earthquakes.config_flow.async_fetch_quakes", side_effect=TimeoutError()):
        result = await _reconfigure(hass, entry, {**INPUT, CONF_RADIUS_KM: 80})
    assert (result["type"], result["errors"]) == (FlowResultType.FORM, {"base": "cannot_connect"})
    assert entry.data[CONF_RADIUS_KM] == 150.0


async def test_reconfigure_cannot_take_the_place_of_another_entry(hass: HomeAssistant, enable_custom_integrations, fake_sed) -> None:
    entry = _home(hass)
    MockConfigEntry(domain=DOMAIN, unique_id="46.95_7.45_80.0", title="Near", data={**DATA, CONF_RADIUS_KM: 80.0}).add_to_hass(hass)
    result = await _reconfigure(hass, entry, {**INPUT, CONF_RADIUS_KM: 80})
    assert (result["type"], result["reason"]) == (FlowResultType.ABORT, "already_configured")
    assert entry.data[CONF_RADIUS_KM] == 150.0


# ----- errors in words -----------------------------------------------------------

KEY = SimpleNamespace(host="eida.ethz.ch", port=443, ssl=True, is_ssl=True)


def test_certificate_and_connection_errors_in_words() -> None:
    expired = aiohttp.ClientConnectorCertificateError(
        KEY, Exception("[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: certificate has expired (_ssl.c:1032)")
    )
    assert classify_error(expired) == "certificate"
    assert describe_error(expired) == "certificate verify failed: certificate has expired"
    assert describe_error(aiohttp.ClientConnectorCertificateError(KEY, Exception("[SSL: X] (_ssl.c:1)"))) == "certificate error"

    handshake = aiohttp.ClientConnectorError(KEY, ssl.SSLError("handshake failure"))
    assert classify_error(handshake) == "certificate"  # an SSL error below a plain connection error

    no_route = aiohttp.ClientConnectorError(KEY, OSError(113, "No route to host"))
    assert classify_error(no_route) == "connection"
    assert describe_error(no_route) == "ClientConnectorError: [Errno 113] No route to host"


# ----- condition -----------------------------------------------------------------


async def _condition(hass: HomeAssistant, entity_ids, **options) -> list:
    calls = async_mock_service(hass, "test", "automation")
    assert await async_setup_component(hass, "automation", {"automation": {
        "alias": "Tell me", "trigger": {"trigger": "event", "event_type": "check_now"},
        "condition": {"condition": "sed_earthquakes.recent_earthquake", "target": {"entity_id": entity_ids}, "options": options},
        "action": {"action": "test.automation"},
    }})
    await hass.async_block_till_done()
    assert hass.states.get("automation.tell_me") is not None, "the automation was rejected"
    return calls


async def _check(hass: HomeAssistant, calls: list) -> bool:
    before = len(calls)
    hass.bus.async_fire("check_now")
    await hass.async_block_till_done()
    return len(calls) > before


async def test_condition_recent_earthquake_within_the_hours(hass: HomeAssistant, sed: Sed) -> None:
    assert set(await condition.async_get_conditions(hass)) == {"recent_earthquake"}
    assert condition.CONDITIONS["recent_earthquake"].needs_polling.fget(None) is True  # time passes without a state change
    foreign = er.async_get(hass).async_get_or_create("sensor", "backup", "x", original_device_class="timestamp").entity_id
    hass.states.async_set(foreign, dt_util.utcnow().isoformat(), {"device_class": "timestamp"})  # recent, but not ours
    await sed.load(("one", 30 * 60, 2.4))
    calls = await _condition(hass, [sed.latest, foreign], hours=24)
    assert await _check(hass, calls) is False
    await sed.refresh(("two", 120, 2.4), ("one", 30 * 60, 2.4))
    assert await _check(hass, calls) is True
    await sed.refresh()
    assert await _check(hass, calls) is False
    await hass.config_entries.async_unload(sed.entry.entry_id)
    hass.states.async_set(sed.latest, dt_util.utcnow().isoformat(), {"device_class": "timestamp"})
    assert await _check(hass, calls) is False  # the location is not loaded


async def test_condition_recent_earthquake_with_a_minimum_magnitude(hass: HomeAssistant, sed: Sed) -> None:
    await sed.load(("one", 60, 2.4), ("yesterday", 24 * 60, 5.0))
    calls = await _condition(hass, sed.latest, hours=6, minimum_magnitude=3)
    assert await _check(hass, calls) is False
    await sed.refresh(("unrated", 20, None), ("one", 60, 2.4))
    assert await _check(hass, calls) is False
    # a strong one stays recent when aftershocks follow
    await sed.refresh(("after", 1, 1.0), ("main", 120, 4.5), ("one", 180, 2.4))
    assert await _check(hass, calls) is True


# ----- diagnostics ---------------------------------------------------------------


async def test_diagnostics_download_of_a_loaded_entry(hass: HomeAssistant, enable_custom_integrations, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(FDSN_URL, text=FOUR)
    entry = MockConfigEntry(domain=DOMAIN, unique_id="46.95_7.45_150.0", title="At home", data={**DATA, "name": "At home", "location": ""})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    result = await async_get_config_entry_diagnostics(hass, entry)
    text = json.dumps(result)  # the download is a JSON file
    assert "At home" not in text and "46.948" not in text
    assert (result["entry"]["title"], result["entry"]["unique_id"]) == (REDACTED, REDACTED)
    assert (result["entry"]["data"]["latitude"], result["entry"]["data"]["name"], result["entry"]["data"]["location"]) == (REDACTED, REDACTED, "")
    info = result["coordinators"]["coordinator"]
    assert (info["last_update_success"], info["last_exception"], info["update_interval_seconds"], info["data"]["count"]) == (True, None, 600.0, 4)
    markers = [e for e in result["entities"] if e["entity_id"].startswith("geo_location.")]
    assert len(markers) == 4 and {m["state"] for m in markers} == {REDACTED}  # the state of a marker is a distance
    count = next(e for e in result["entities"] if e["unique_id"] == f"{entry.entry_id}_count")
    assert (count["state"], count["attributes"]["strongest_quake"]["distance_km"]) == ("4", REDACTED)


async def test_diagnostics_download_of_an_entry_that_is_not_loaded(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry = MockConfigEntry(domain=DOMAIN, title="SED", data=DATA)
    entry.add_to_hass(hass)
    er.async_get(hass).async_get_or_create("sensor", DOMAIN, f"{entry.entry_id}_count", config_entry=entry)
    result = await async_get_config_entry_diagnostics(hass, entry)
    assert (result["entry"]["unique_id"], result["coordinators"]) == (None, {})
    assert [(e["state"], e["attributes"]) for e in result["entities"]] == [(None, None)]


def test_diagnostics_values_are_json_safe_and_short() -> None:
    @dataclass
    class _Point:
        latitude: float
        label: str

    assert _compact(_Point(46.9, "x")) == {"latitude": REDACTED, "label": "x"}
    assert _compact({7: "seven", "lon": None}) == {"7": "seven", "lon": None}
    assert _compact(datetime(2026, 4, 1, 12, tzinfo=timezone.utc)) == "2026-04-01T12:00:00+00:00"
    assert _compact(date(2026, 4, 1)) == "2026-04-01"
    assert _compact(timedelta(minutes=2)) == 120.0
    assert _compact((1, 2.5, True, None)) == [1, 2.5, True, None]
    assert _compact(b"raw") == "b'raw'"
    text = _compact("x" * (MAX_TEXT + 50))
    assert (len(text), text[-1]) == (MAX_TEXT + 1, "…")
    many = _compact(list(range(MAX_ITEMS + 5)))
    assert (len(many), many[-1]) == (MAX_ITEMS + 1, f"… 5 more ({MAX_ITEMS + 5} total)")
    keys = _compact({f"k{n}": n for n in range(MAX_ITEMS + 2)})
    assert (len(keys), keys["…"]) == (MAX_ITEMS + 1, f"2 more keys ({MAX_ITEMS + 2} total)")
    nested: dict = {}
    level = nested
    for _ in range(12):
        level["deeper"] = {}
        level = level["deeper"]
    assert "…" in json.dumps(_compact(nested), ensure_ascii=False)

    class _Coordinator:
        last_update_success = False
        last_exception = OSError("https://example.invalid/?latitude=46.9")
        update_interval = None
        data = None

    assert _coordinator_info(_Coordinator()) == {
        "last_update_success": False, "last_exception": "OSError", "update_interval_seconds": None, "data": None,
    }


# ----- an older Home Assistant ---------------------------------------------------


@pytest.mark.parametrize(("module", "attribute"), [(trigger, "TRIGGERS"), (condition, "CONDITIONS")])
def test_old_home_assistant_offers_nothing_and_still_loads(monkeypatch, module, attribute: str) -> None:
    try:
        monkeypatch.setitem(sys.modules, "homeassistant.helpers.automation", None)  # the import fails
        assert getattr(importlib.reload(module), attribute) == {}
    finally:
        monkeypatch.undo()
        assert getattr(importlib.reload(module), attribute)
