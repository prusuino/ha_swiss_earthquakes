"""Names, icons and error messages from the translation files: the entity
ids and unique ids are the ones earlier releases created, the names read as
before in every language (the sensors from the translation files, the map
markers with the title built from their earthquake), the sensor icons come
from icons.json, and a failed update carries a translation key with its
placeholders."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import aiohttp
import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.update_coordinator import UpdateFailed
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.sed_earthquakes.const import DOMAIN, FDSN_URL
from custom_components.sed_earthquakes.coordinator import SedEarthquakesCoordinator

from .test_entities import EVENT, FOUR, _entry, _setup, _state
from .test_repairs import DATA

COMPONENT = Path(__file__).parents[1] / "custom_components" / DOMAIN
LANGUAGES = ("de", "en", "fr", "it")

# entity id -> unique id, as created by the releases before the names moved.
ENTITY_IDS = {
    "sensor.sed_earthquakes_count_150km_ab12": "01JTESTENTRY000000000AB12_count",
    "sensor.sed_earthquakes_latest_150km_ab12": "01JTESTENTRY000000000AB12_latest",
    "sensor.sed_earthquakes_latest_summary_150km_ab12": "01JTESTENTRY000000000AB12_latest_summary",
    "geo_location.sed_earthquake_2026aaaaaa_ab12": f"{DOMAIN}_01JTESTENTRY000000000AB12_{EVENT}2026aaaaaa",
    "geo_location.sed_earthquake_2026bbbbbb_ab12": f"{DOMAIN}_01JTESTENTRY000000000AB12_{EVENT}2026bbbbbb",
    "geo_location.sed_earthquake_2026cccccc_ab12": f"{DOMAIN}_01JTESTENTRY000000000AB12_{EVENT}2026cccccc",
    "geo_location.sed_earthquake_2026dddddd_ab12": f"{DOMAIN}_01JTESTENTRY000000000AB12_{EVENT}2026dddddd",
}

# The friendly names of the releases before, word for word.
NAMES = {
    "en": {
        "sensor.sed_earthquakes_count_150km_ab12": "SED Earthquakes Switzerland (Radius 150 km) Earthquake Count",
        "sensor.sed_earthquakes_latest_150km_ab12": "SED Earthquakes Switzerland (Radius 150 km) Latest Earthquake",
        "sensor.sed_earthquakes_latest_summary_150km_ab12": "SED Earthquakes Switzerland (Radius 150 km) Latest Earthquake Summary",
        "geo_location.sed_earthquake_2026aaaaaa_ab12": "Earthquake M2.31 – Bern BE",
        "geo_location.sed_earthquake_2026dddddd_ab12": "Earthquake M? – Unknown location",
    },
    "de": {
        "sensor.sed_earthquakes_count_150km_ab12": "SED Erdbeben Schweiz (Umkreis 150 km) Anzahl Erdbeben",
        "sensor.sed_earthquakes_latest_150km_ab12": "SED Erdbeben Schweiz (Umkreis 150 km) Letztes Erdbeben",
        "sensor.sed_earthquakes_latest_summary_150km_ab12": "SED Erdbeben Schweiz (Umkreis 150 km) Letztes Erdbeben Übersicht",
        "geo_location.sed_earthquake_2026aaaaaa_ab12": "Erdbeben M2.31 – Bern BE",
        "geo_location.sed_earthquake_2026dddddd_ab12": "Erdbeben M? – Unbekannter Ort",
    },
    "fr": {
        "sensor.sed_earthquakes_count_150km_ab12": "Séismes Suisse SED (Rayon 150 km) Nombre de séismes",
        "sensor.sed_earthquakes_latest_150km_ab12": "Séismes Suisse SED (Rayon 150 km) Dernier séisme",
        "sensor.sed_earthquakes_latest_summary_150km_ab12": "Séismes Suisse SED (Rayon 150 km) Dernier séisme (résumé)",
        "geo_location.sed_earthquake_2026aaaaaa_ab12": "Séisme M2.31 – Bern BE",
        "geo_location.sed_earthquake_2026dddddd_ab12": "Séisme M? – Lieu inconnu",
    },
    "it": {
        "sensor.sed_earthquakes_count_150km_ab12": "Terremoti Svizzera SED (Raggio 150 km) Numero di terremoti",
        "sensor.sed_earthquakes_latest_150km_ab12": "Terremoti Svizzera SED (Raggio 150 km) Ultimo terremoto",
        "sensor.sed_earthquakes_latest_summary_150km_ab12": "Terremoti Svizzera SED (Raggio 150 km) Ultimo terremoto (riepilogo)",
        "geo_location.sed_earthquake_2026aaaaaa_ab12": "Terremoto M2.31 – Bern BE",
        "geo_location.sed_earthquake_2026dddddd_ab12": "Terremoto M? – Luogo sconosciuto",
    },
}


def _strings(name: str) -> dict:
    return json.loads((COMPONENT / name).read_text(encoding="utf-8"))


async def test_entity_ids_and_unique_ids_are_unchanged(hass: HomeAssistant, enable_custom_integrations, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(FDSN_URL, text=FOUR)
    entry = _entry(hass)
    await _setup(hass, entry)
    registry = er.async_get(hass)
    found = {row.entity_id: row.unique_id for row in er.async_entries_for_config_entry(registry, entry.entry_id)}
    assert found == ENTITY_IDS
    for entity_id in ENTITY_IDS:
        row = registry.async_get(entity_id)
        assert row.disabled_by is None, entity_id  # every entity is a primary value
        assert row.has_entity_name is True, entity_id
        # The sensors are named by the translation files, a marker by its earthquake.
        assert bool(row.translation_key) is entity_id.startswith("sensor."), entity_id


@pytest.mark.parametrize("language", LANGUAGES)
async def test_names_read_as_before_in_every_language(
    hass: HomeAssistant, enable_custom_integrations, aioclient_mock: AiohttpClientMocker, language: str
) -> None:
    hass.config.language = language
    aioclient_mock.get(FDSN_URL, text=FOUR)
    await _setup(hass, _entry(hass))
    for entity_id, name in NAMES[language].items():
        assert _state(hass, entity_id).attributes["friendly_name"] == name


async def test_an_unknown_language_falls_back_to_english(hass: HomeAssistant, enable_custom_integrations, aioclient_mock: AiohttpClientMocker) -> None:
    hass.config.language = "nl"
    aioclient_mock.get(FDSN_URL, text=FOUR)
    await _setup(hass, _entry(hass))
    for entity_id, name in NAMES["en"].items():
        assert _state(hass, entity_id).attributes["friendly_name"] == name


def test_string_files_name_every_entity_and_error() -> None:
    files = ["strings.json", *(f"translations/{language}.json" for language in LANGUAGES)]
    for name in files:
        strings = _strings(name)
        assert set(strings["entity"]["sensor"]) == {"count", "latest", "latest_summary"}, name
        assert all(value["name"] for value in strings["entity"]["sensor"].values()), name
        assert set(strings["entity"]) == {"sensor"}, name  # a marker's title is data, built in code
        for key in ("certificate", "unreachable"):
            message = strings["exceptions"][key]["message"]
            assert "{host}" in message and "{error}" in message, f"{name}: {key}"
    assert _strings("strings.json") == _strings("translations/en.json")


async def test_sensor_icons_come_from_icons_json(hass: HomeAssistant, enable_custom_integrations, aioclient_mock: AiohttpClientMocker) -> None:
    icons = _strings("icons.json")["entity"]["sensor"]
    assert {key: value["default"] for key, value in icons.items()} == {
        "count": "mdi:vibrate",
        "latest": "mdi:clock-alert-outline",
        "latest_summary": "mdi:map-marker-alert",
    }
    aioclient_mock.get(FDSN_URL, text=FOUR)
    entry = _entry(hass)
    await _setup(hass, entry)
    registry = er.async_get(hass)
    for key in icons:
        entity_id = registry.async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_{key}")
        assert registry.async_get(entity_id).translation_key == key
        assert "icon" not in _state(hass, entity_id).attributes  # the frontend takes it from icons.json


@pytest.mark.parametrize(
    ("error", "key", "detail"),
    [
        (TimeoutError(), "unreachable", "timeout"),
        (aiohttp.ClientSSLError(None, OSError("certificate verify failed")), "certificate", "ClientSSLError: certificate verify failed"),
    ],
)
async def test_a_failed_update_carries_a_translation_key(hass: HomeAssistant, enable_custom_integrations, error, key: str, detail: str) -> None:
    entry = MockConfigEntry(domain=DOMAIN, unique_id="46.95_7.45_150.0", title="SED", data=DATA)
    entry.add_to_hass(hass)
    coordinator = SedEarthquakesCoordinator(hass, entry)
    with (
        patch("custom_components.sed_earthquakes.coordinator.async_fetch_quakes", side_effect=error),
        pytest.raises(UpdateFailed) as raised,
    ):
        await coordinator._async_update_data()
    failure = raised.value
    assert (failure.translation_domain, failure.translation_key) == (DOMAIN, key)
    assert failure.translation_placeholders == {"host": "eida.ethz.ch", "error": detail}
    assert f"SED earthquake data unreachable: {detail}" in str(failure)  # the log line stays plain English
    assert key in _strings("strings.json")["exceptions"]
