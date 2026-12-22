"""The shipped blueprint, run as a real automation on the faked service."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from homeassistant.components import automation
from homeassistant.components.blueprint import models
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
from homeassistant.util import yaml as yaml_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from .test_trigger import Sed, sed  # noqa: F401 - sed is a fixture

BLUEPRINT = Path(__file__).parent.parent / "blueprints" / "automation" / "earthquake_notification.yaml"


async def test_one_notification_per_earthquake(hass: HomeAssistant, sed: Sed) -> None:  # noqa: F811
    await sed.load(("old", 600, 3.0))
    phone_entry = MockConfigEntry(domain="mobile_app")
    phone_entry.add_to_hass(hass)
    phone = dr.async_get(hass).async_get_or_create(config_entry_id=phone_entry.entry_id, identifiers={("mobile_app", "x")}, name="My Phone")
    sent = async_mock_service(hass, "notify", "mobile_app_my_phone")
    blueprint = models.Blueprint(
        yaml_util.load_yaml(str(BLUEPRINT)),
        expected_domain="automation",
        path=BLUEPRINT.name,
        schema=automation.config.AUTOMATION_BLUEPRINT_SCHEMA,
    )
    assert blueprint.validate() is None
    with patch.object(models.DomainBlueprints, "_load_blueprint", return_value=blueprint):
        assert await async_setup_component(hass, "automation", {"automation": {
            "alias": "From blueprint",
            "use_blueprint": {"path": BLUEPRINT.name, "input": {
                "latest_sensors": [sed.latest], "minimum_magnitude": 2.5, "notify_device": phone.id,
            }},
        }})
        await hass.async_block_till_done()
    assert hass.states.get("automation.from_blueprint").state == "on"

    await sed.refresh(status=503)
    await sed.refresh(("old", 600, 3.0))  # back after an outage with the same earthquake
    assert sent == []
    await sed.refresh(("after", 1, 1.2), ("main", 5, 4.5), ("old", 600, 3.0))
    await sed.refresh(("after", 1, 1.2), ("main", 4, 4.4), ("old", 600, 3.0))  # revised
    assert [call.data["title"] for call in sent] == ["Earthquake M 4.5"]
    assert sent[0].data["message"].startswith("Earthquake M 4.5 near Place main, ")
