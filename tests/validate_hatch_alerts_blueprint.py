"""Validate the Hatch alerts blueprint with an existing Home Assistant environment.

Run with the Home Assistant environment's Python; no dependency installation:
    /path/to/homeassistant/.venv/bin/python tests/validate_hatch_alerts_blueprint.py

It loads the blueprint, fills in its inputs, checks every trigger against Home Assistant's template-trigger schema
and the actions against the script schema, and then works through the action's own templates with a made-up Hatch's
states: which alert each trigger gives, what it says, and when it says nothing.
"""

import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory

from homeassistant.components.automation.config import (
    AUTOMATION_BLUEPRINT_SCHEMA,
    PLATFORM_SCHEMA,
)
from homeassistant.components.blueprint.models import Blueprint, BlueprintInputs
from homeassistant.components.template import trigger as template_trigger
from homeassistant.const import __version__
from homeassistant.core import HomeAssistant
from homeassistant.helpers.template import Template
from homeassistant.util import dt as dt_util, yaml

ROOT = Path(__file__).resolve().parents[1]
KINDS = ["offline", "battery", "low", "schedule", "restart", "power", "card", "silent"]
TRIGGERS = ["offline", "battery", "low", "even", "odd", "restart", "card", "sounds", "amplifier", "stuck"]
ENTITIES = ["media_player.nursery_speaker", "light.nursery_night_light", "sensor.nursery_battery",
            "sensor.nursery_restart_reason", "sensor.nursery_uptime", "sensor.nursery_schedule_decision",
            "binary_sensor.nursery_external_power_present", "binary_sensor.nursery_wireless_voltage_present"]


def variable_steps(config):
    return [step["variables"] for step in config["actions"] if "variables" in step]


async def validate(config_dir):
    hass = HomeAssistant(config_dir)
    blueprint = Blueprint(
        yaml.load_yaml_dict(ROOT / "blueprints/automation/hatch/alerts.yaml"),
        expected_domain="automation",
        schema=AUTOMATION_BLUEPRINT_SCHEMA,
    )
    assert blueprint.validate() is None
    assert set(blueprint.inputs) == {"hatch", "phone", "alerts", "offline_minutes", "battery_minutes", "low_battery"}
    assert blueprint.inputs["alerts"]["default"] == KINDS
    assert [o["value"] for o in blueprint.inputs["alerts"]["selector"]["select"]["options"]] == KINDS

    def expand(inputs):
        instance = BlueprintInputs(blueprint, {"use_blueprint": {"input": {"hatch": "hatchdevice", "phone": "phonedevice", **inputs}}})
        instance.validate()
        raw = instance.async_substitute()
        return PLATFORM_SCHEMA(raw), raw

    config, raw = expand({})
    assert [t["id"] for t in config["triggers"]] == TRIGGERS
    for item in config["triggers"]:
        assert item.get("platform", item.get("trigger")) == "template"
        template_trigger.TRIGGER_SCHEMA({**item, "platform": "template"} if "platform" in item else item)
    assert config["triggers"][0]["for"] == {"minutes": 15} and config["triggers"][1]["for"] == {"minutes": 20}
    assert expand({"offline_minutes": 30})[0]["triggers"][0]["for"] == {"minutes": 30}
    notify, logbook = config["actions"][-2:]
    assert logbook["action"] == "logbook.log" and logbook["continue_on_error"] is True
    assert notify["domain"] == "mobile_app" and notify["type"] == "notify" and notify["device_id"] == "phonedevice"
    print(f"PASS HA {__version__}: alerts blueprint, inputs, {len(TRIGGERS)} template triggers, actions schema")

    # The action's templates, step by step, as the automation renders them. The first step finds the Hatch's
    # entities through its device; here they are given.
    # (Read from the blueprint as written: the schema turns the templates into objects.)
    steps = variable_steps(raw)
    assert "ents" in steps[0] and "name" in steps[0]
    condition = next(step for step in raw["actions"] if step.get("condition") == "template")["value_template"]

    def state(entity, value):
        hass.states.async_set(entity, value)

    def tell(trigger_id, alerts=KINDS, was=None):
        variables = {"trigger": {"id": trigger_id, **({"from_state": {"state": was}} if was else {})}, "hatch": "hatchdevice", "alerts": alerts,
                     "offline_minutes": 15, "battery_minutes": 20, "ents": ENTITIES, "name": "Nursery Hatch"}
        for step in steps[1:]:
            for key, value in step.items():
                variables[key] = Template(str(value), hass).async_render(variables) if isinstance(value, (str, Template)) else value
            if "fresh" in step and not Template(str(condition), hass).async_render(variables):
                return None
        tell.logbook = Template(str(raw["actions"][-1]["data"]["message"]), hass).async_render(variables)
        assert Template(str(raw["actions"][-1]["data"]["entity_id"]), hass).async_render(variables) == ENTITIES[0]
        return variables["title"], variables["message"], variables["urgent"]

    now = dt_util.now()
    for entity, value in [("media_player.nursery_speaker", "playing"), ("light.nursery_night_light", "on"),
                          ("sensor.nursery_battery", "20.0"), ("sensor.nursery_restart_reason", "task watchdog"),
                          ("sensor.nursery_uptime", "25"),
                          ("sensor.nursery_schedule_decision", f"34 0 {now:%Y-%m-%d} {now:%H:%M} missed")]:
        state(entity, value)
    assert tell("offline") == ("Nursery Hatch is offline", "No contact for 15 min. Schedules still run.", False)
    assert tell("battery") == ("Nursery Hatch is on battery", "Off base 20 min. Battery 20 %.", False)
    assert tell("low") == ("Nursery Hatch battery is low", "Battery 20 %. Still off base.", False)
    assert tell("even") == ("Nursery Hatch missed a schedule", f"{now:%H:%M} schedule didn't start.", True)
    state("sensor.nursery_schedule_decision", f"35 0 {now:%Y-%m-%d} {now:%H:%M} failed")
    assert tell("odd") == ("Nursery Hatch missed a schedule", f"{now:%H:%M} schedule failed to start.", True)
    # The Hatch telling an old decision again after a start is not a new miss.
    state("sensor.nursery_schedule_decision", "35 0 2026-01-02 06:00 missed")
    assert tell("odd") is None
    assert tell("restart") == ("Nursery Hatch restarted itself", "It froze and reset. Light on, sound playing.", True)
    state("sensor.nursery_restart_reason", "exception/panic")
    state("media_player.nursery_speaker", "idle")
    assert tell("restart") == ("Nursery Hatch restarted itself", "It crashed. Light on, sound off.", True)
    state("sensor.nursery_restart_reason", "unknown source")
    state("light.nursery_night_light", "off")
    assert tell("restart") == ("Nursery Hatch restarted itself", "Cause unknown. Light and sound off.", True)
    state("sensor.nursery_restart_reason", "power-on event")
    state("media_player.nursery_speaker", "playing")
    assert tell("restart") == ("Nursery Hatch lost power", "Power is back. Light off, sound playing.", False)
    assert tell.logbook == "started again: power-on event"
    # A start that was asked for, and a Hatch that has been up for a while when Home Assistant finds it again.
    state("sensor.nursery_restart_reason", "software via esp_restart")
    assert tell("restart") is None
    state("sensor.nursery_restart_reason", "task watchdog")
    state("sensor.nursery_uptime", "5000")
    assert tell("restart") is None
    assert tell("card") == ("Nursery Hatch has no sounds", "Sound card didn't start. Hatch keeps retrying.", True)
    assert tell.logbook == "has no sounds: Sound card didn't start. Hatch keeps retrying."
    # The card works again: told after a problem, not when the Hatch is found again with a working card.
    assert tell("sounds", was="on") == ("Nursery Hatch has sounds again", "Sound card started.", False)
    assert tell("sounds", was="unavailable") is None and tell("sounds") is None
    assert tell("sounds", alerts=["offline"], was="on") is None
    assert tell("amplifier") == ("Nursery Hatch is silent", "Speaker didn't switch on. Restart in Home Assistant.", True)
    assert tell("stuck") == ("Nursery Hatch is silent", "Player is stuck. Restart in Home Assistant.", True)
    # An alert that is switched off says nothing; the others still do.
    assert tell("offline", alerts=["battery"]) is None and tell("stuck", alerts=["battery"]) is None
    assert tell("battery", alerts=["battery"]) is not None
    state("sensor.nursery_uptime", "25")
    assert tell("restart", alerts=["power"]) is None
    print("PASS alerts: every alert's title and text; an old schedule report, an asked-for start, a switched-off alert say nothing")
    await hass.async_stop()


if __name__ == "__main__":
    with TemporaryDirectory(prefix="hatch-alerts-ha-") as config_dir:
        asyncio.run(validate(config_dir))
