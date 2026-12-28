# Swiss Earthquakes (SED)

[![marketplace_badge](https://img.shields.io/badge/Marketplace-Default-41BDF5.svg)](https://hacs.xyz/docs/marketplace/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/prusuino/ha_swiss_earthquakes/blob/main/LICENSE)
[![Release](https://img.shields.io/github/v/release/prusuino/ha_swiss_earthquakes)](https://github.com/prusuino/ha_swiss_earthquakes/releases)
[![Validate](https://github.com/prusuino/ha_swiss_earthquakes/actions/workflows/validate.yml/badge.svg)](https://github.com/prusuino/ha_swiss_earthquakes/actions/workflows/validate.yml)
[![Tests](https://github.com/prusuino/ha_swiss_earthquakes/actions/workflows/tests.yml/badge.svg)](https://github.com/prusuino/ha_swiss_earthquakes/actions/workflows/tests.yml)
[![Home Assistant](https://img.shields.io/badge/dynamic/json?url=https%3A%2F%2Fraw.githubusercontent.com%2Fprusuino%2Fha_swiss_earthquakes%2Fmain%2Fhacs.json&query=%24.homeassistant&label=Home%20Assistant&suffix=%2B&color=41BDF5)](https://www.home-assistant.io/)
[![Quality scale](https://img.shields.io/badge/Quality%20Scale-Platinum-e5e4e2.svg)](https://developers.home-assistant.io/docs/core/integration-quality-scale/)
[![Downloads](https://img.shields.io/github/downloads/prusuino/ha_swiss_earthquakes/total?label=Downloads&color=brightgreen)](https://github.com/prusuino/ha_swiss_earthquakes/releases)
<a href="https://www.buymeacoffee.com/prusuino"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me a Coffee" height="20"></a>

![Swiss Earthquakes](readme_header.png)

A Home Assistant custom integration that shows recent Swiss earthquakes on a map, sourced from the **Swiss Seismological Service (SED, ETH Zurich)**.

## Highlights

- **Quakes on the built-in map**: every earthquake around you as a marker labelled with its magnitude
- **Your own filter**: radius, time window and minimum magnitude for each location
- **Three sensors to build on**: the count with the strongest quake, the time of the latest one and a one-line summary
- **Made for the automation editor**: an "Earthquake detected" trigger, a "Recent earthquake" condition and a notification blueprint
- **A dashboard without building one**: the bundled strategy brings a Map and an Overview view
- **Tidy by itself**: markers disappear when a quake ages out of the time window
- **Straight from the source**: the Swiss Seismological Service, refreshed every 10 minutes, no account or key

![Swiss Earthquakes map view, showing individual earthquake markers labeled with magnitude, and clustered markers showing a count where several nearby events overlap](screenshot.png)

[![Open in Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=prusuino&repository=ha_swiss_earthquakes&category=integration)

Quarry blasts are filtered out, and a repair notice tells you when the service cannot be reached. Setup starts from your Home Assistant location; names are in German, English, French and Italian.

## Background

The SED operates a public **FDSN Event Web Service** — the same standardized protocol used by seismological networks worldwide — with no authentication required. This integration queries it for earthquakes within a configurable radius, time window, and minimum magnitude around a location, and turns each one into a `geo_location` entity.

Home Assistant's `geo_location` platform is designed exactly for this: entities with coordinates automatically show up as markers on any Map card — no custom card needed. Entities appear and disappear on their own as new earthquakes occur and old ones age out of the configured time window.

**Note on coverage:** the SED runs its own regional monitoring network (~150 stations) in and around Switzerland. Even with a very large radius configured, you will only see earthquakes from Switzerland and its immediate border regions — that's the actual extent of the SED's own catalog, not a limitation of this integration.

Quarry blasts (which the raw feed also contains) are filtered out server-side (`eventtype=earthquake`).

## What it provides

| Entity | Description |
|---|---|
| `geo_location.sed_earthquake_<event>_<id>` — see [Addressing the map markers](https://github.com/prusuino/ha_swiss_earthquakes#addressing-the-map-markers) | One per currently tracked earthquake. State = distance from your configured location (km). Attributes: magnitude, magnitude type, depth (km), timestamp, place. Shows up automatically on any Map card; the marker goes unavailable while the SED service is unreachable. |
| `sensor.sed_earthquakes_count_<radius>km_<id>` | Count of earthquakes currently within the configured radius/time window/magnitude threshold. Attribute `strongest_quake` holds the strongest currently tracked event; attribute `magnitude_scale` is a plain-language reference for what different magnitude ranges typically mean (see below). |
| `sensor.sed_earthquakes_latest_<radius>km_<id>` | Timestamp of the most recent earthquake (`device_class: timestamp`) — reliably fires a state-changed trigger whenever a new earthquake appears. Attributes: magnitude, magnitude type, depth, place, distance, event ID. |
| `sensor.sed_earthquakes_latest_summary_<radius>km_<id>` | Human-readable one-line summary of the most recent earthquake: `place · M magnitude · date/time` (localized date format) — ideal for a dashboard tile. Same details as attributes. Use the timestamp sensor above for automation triggers. |

`<radius>` is the entry's radius in km and `<id>` a four-character tag of the entry itself (the last four characters of its config entry id, lower-cased) — `sensor.sed_earthquakes_count_150km_7f3a`. The radius alone does not tell two entries apart, since a second entry at another location may well use the same radius; the tag does, and it stays fixed for the life of the entry. You find it in the entity ids on the entry's device page after setup. `<event>` is the public part of the SED event id (`2026nuuviw` for `smi:ch.ethz.sed/sc25a/Event/2026nuuviw`), so a marker's id is the same in every language and does not change when the SED revises the event. These are the ids suggested when an entity is first created: **entities set up with version 1.4 or earlier keep the ids they already have** (sensors without the tag, markers derived from their localized name such as `geo_location.erdbeben_m2_3_sion_vs`), and any entity can be renamed in its settings at any time.

Data is refreshed every 10 minutes; each refresh asks the SED service for at most 200 events, newest first (see [Notes](https://github.com/prusuino/ha_swiss_earthquakes#notes)).

## Addressing the map markers

A marker's entity id is built from the SED event id (`geo_location.sed_earthquake_2026nuuviw_7f3a`), so it is the same in every language and survives revisions — but it only exists once the earthquake has happened, so a card or template cannot name markers in advance. Address them by their `source` attribute instead, which is always `sed_earthquakes`. That also covers markers created by versions before 1.5.0, whose ids were derived from the localized name (`geo_location.erdbeben_m2_3_sion_vs` on a German instance, `geo_location.earthquake_m2_3_sion_vs` on an English one) and stay as they are until the earthquake ages out of the time window:

- **Map card** — `geo_location_sources` draws every marker of this integration (also the ones hidden from the auto-generated overview) and follows earthquakes as they appear and age out, and it can put the magnitude on the marker label:

  ```yaml
  type: map
  geo_location_sources:
    - source: sed_earthquakes
      label_mode: attribute
      attribute: magnitude
  ```

- **Templates** — filter the `geo_location` domain on the `source` attribute instead of naming entities:

  ```jinja
  {{ states.geo_location
     | selectattr('attributes.source', 'eq', 'sed_earthquakes')
     | rejectattr('attributes.magnitude', 'none')
     | selectattr('attributes.magnitude', 'ge', 2.5)
     | map(attribute='name') | list }}
  ```

  This lists the tracked earthquakes of magnitude 2.5 or more, in any language.

For a notification on a new earthquake, use the [Earthquake detected](https://github.com/prusuino/ha_swiss_earthquakes#trigger-in-the-automation-editor) trigger on `sensor.sed_earthquakes_latest_<radius>km_<id>` instead — its id is fixed, and its attributes carry the details of the event.

## Magnitude scale

`sensor.sed_earthquakes_count_<radius>km_<id>` carries a `magnitude_scale` attribute with a rough, SED-sourced orientation of what different magnitudes typically mean in Switzerland (localized to your HA language):

| Magnitude | Typical effect |
|---|---|
| < 2.5 | Not felt, only recorded by seismometers |
| 2.5 – 4.0 | Felt by people near the epicenter, usually no damage |
| 4.0 – 4.5 | Isolated minor damage near the epicenter possible (e.g. cracked plaster) |
| 4.5 – 5.5 | Minor damage to individual buildings likely, rarely more serious damage |
| > 5.5 | Historically rare in Switzerland (e.g. Basel 1356, M~6.6) — can cause significant damage |

This is a rough orientation, not a prediction — actual effects depend heavily on depth, distance to the epicenter, and local subsoil. Source: [SED magnitude FAQ](https://www.seismo.ethz.ch/en/knowledge/faq/what-does-magnitude-mean/).

## Automations

### Blueprint: notify on an earthquake

The repository ships a blueprint that sends a notification to your phone when a new earthquake is recorded within the radius of one of your locations and reaches a minimum magnitude you choose: place, magnitude, depth, distance and time. It needs Home Assistant 2026.10 or newer. Import it once, then create an automation from it:

[![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fprusuino%2Fha_swiss_earthquakes%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fearthquake_notification.yaml)

An action field takes your own steps; the text is available there as `{{ message }}`.

### Trigger in the automation editor

On Home Assistant 2026.10 or newer the integration adds **Earthquake detected** to the automation editor's trigger list: it fires once for every new earthquake at a location, optionally only from a **minimum magnitude** — also for a strong one that is followed by an aftershock before the next refresh, for one the SED rates higher after its review, and for one recorded while the SED could not be reached. A corrected origin time, a withdrawn event or an event that merely reappears after an outage does not fire. `trigger.to_state` always describes the earthquake that fired, even if it is no longer the latest one. It targets the integration's own sensors (pick an entity, the location's device or an area); the usual *for* duration and behaviour options apply.

```yaml
triggers:
  - trigger: sed_earthquakes.earthquake_detected
    target:
      entity_id: sensor.sed_earthquakes_latest_150km_7f3a
    options:
      minimum_magnitude: 3
```

Without the trigger platform, use a state trigger on the latest-earthquake sensor (it is a timestamp, so two quakes of the same size at the same place are still told apart); the magnitude is in its attributes. It only sees the newest earthquake, though: a strong one with an aftershock before the next refresh is missed, and a correction of the origin time by the SED fires again.

### Condition in the automation editor

On Home Assistant 2026.11 or newer the integration adds **Recent earthquake** to the condition list: it passes when at least one earthquake of a location happened within the last **hours** (default 24) and reaches the **minimum magnitude** — a weaker aftershock in between does not matter. It targets the latest-earthquake sensors.

```yaml
conditions:
  - condition: sed_earthquakes.recent_earthquake
    target:
      entity_id: sensor.sed_earthquakes_latest_150km_7f3a
    options:
      hours: 6
      minimum_magnitude: 2.5
```
### More examples

**Only for an earthquake close by** (condition on the `distance_km` attribute of the latest-earthquake sensor):

```yaml
conditions:
  - condition: numeric_state
    entity_id: sensor.sed_earthquakes_latest_150km_7f3a
    attribute: distance_km
    below: 50
```

## Dashboard

The integration ships a **dashboard strategy**: a recipe Home Assistant renders in the browser, rather than a dashboard written into your configuration. Nothing is stored, nothing is overwritten, and the result follows your setup — add a second location and its section appears on the next page load; remove one and it is gone. It replaces the "Earthquakes Switzerland" dashboard that versions before 1.3.0 created in your Lovelace storage.

The integration deliberately does not create or modify any dashboard on your behalf — your dashboards stay entirely under your own control.

### Adding the strategy as a resource

The integration serves the strategy file, but registering it as a Lovelace resource is left to you — the resource list is part of your dashboard configuration, and an integration has no business writing into it. It is a one-time step:

**Settings → Dashboards → ⋮ (top right) → Resources → + Add resource**

| Field | Value |
|---|---|
| URL | `/sed_earthquakes_files/swiss-earthquakes-dashboard.js` |
| Resource type | JavaScript module |

The *Resources* entry is only shown when **Advanced mode** is enabled in your user profile (click your name at the bottom of the sidebar). Then reload the page (Ctrl/Cmd+Shift+R).

### Using the strategy

1. **Settings → Dashboards → + Add dashboard → New dashboard from scratch**, give it a name.
2. Open it, then **✏️ (edit) → ⋮ → Raw configuration editor**.
3. Replace the entire content with:

```yaml
strategy:
  type: custom:swiss-earthquakes
views: []
```

4. Save.

You get:

- a **Map** view — every tracked earthquake on a full-screen map, each marker labeled with its magnitude (the same map card the integration used to create for you). The view is there even while no earthquake is in the configured time window;
- an **Overview** view — one section per configured location: the earthquake count and the time of the latest event as tiles, plus a text card with the latest and the strongest earthquake of the window (or a note that the SED service is unreachable while it is).

The strategy also appears under **+ Add dashboard** as *Swiss Earthquakes*, which does the same thing without the raw editor.

Everything the strategy produces is a normal Home Assistant dashboard. If you would rather arrange things yourself, [build the map card yourself](https://github.com/prusuino/ha_swiss_earthquakes#building-the-map-card-yourself) — the strategy is an offer, not a requirement.

### Adjusting the strategy

A strategy dashboard has no card editor — the layout is generated fresh on every load. You still have two ways to shape it without giving that up:

**Options.** Anything you add under `strategy:` is passed to the recipe:

```yaml
strategy:
  type: custom:swiss-earthquakes
  title: My title
  max_columns: 3
views: []
```

| Option | Effect |
|---|---|
| `title` | dashboard title |
| `max_columns` | column count of the generated section views |
| `map: false` | leave out the full-screen map view |

**One view inside your own dashboard.** Instead of a separate dashboard, let the strategy fill a single view of one you already have. Open your dashboard's raw configuration editor and add a view:

```yaml
views:
  - title: Home
    # ... your own cards ...
  - title: Swiss Earthquakes
    strategy:
      type: custom:swiss-earthquakes
```

That view is regenerated like the full dashboard is, so new config entries still appear by themselves, while every other view stays yours to edit. The same options work here too.

> **Take control** (⋮ menu) turns a strategy dashboard into a static one you can edit card by card — but it is one-way: the dashboard stops following your config entries from then on. Prefer the two approaches above.

### Building the map card yourself

Every earthquake becomes a `geo_location` entity, so Home Assistant's **built-in Map card** can display them — no custom card and no extra Marketplace download required. The card can label each marker with the event's magnitude out of the box, via its `label_mode: attribute` option.

To set this up:

1. Open the dashboard you want to use (or create a new one under **Settings → Dashboards → Add dashboard**).
2. Choose **Edit dashboard → Add card → Manual**.
3. Paste the following configuration:

```yaml
type: map
geo_location_sources:
  - source: sed_earthquakes
    label_mode: attribute
    attribute: magnitude
default_zoom: 8
```

> **Note:** the earthquake entities are hidden by default so they don't flood Home Assistant's auto-generated overview map. This only affects entities the first time they are registered; the Map card above and the strategy's map find them regardless, because they select them by source.

## Language

Entity names, the device name/manufacturer/model, the config flow, and the texts of the [dashboard strategy](https://github.com/prusuino/ha_swiss_earthquakes#dashboard) adapt automatically to your Home Assistant language setting — German, English, French, and Italian are supported, with English as the fallback for any other language.

## Installation

### Home Assistant Marketplace (recommended)

1. Open **Settings → Marketplace** (Home Assistant 2026.11 or newer; on older versions open **HACS**), search for **"Swiss Earthquakes"** and download it — or use the button, which opens the integration directly in your Marketplace:

   [![Open in Marketplace](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=prusuino&repository=ha_swiss_earthquakes&category=integration)

2. Restart Home Assistant.

The integration is listed in the Marketplace default catalog (formerly the HACS default store), so no custom repository is needed.

### Manual

1. Copy the `custom_components/sed_earthquakes` folder into your Home Assistant `config/custom_components/` directory.
2. Restart Home Assistant.

## Setup

1. Go to **Settings → Devices & Services → Add Integration**.
2. Search for **"Swiss Earthquakes (SED)"**.
3. Latitude/longitude default to your Home Assistant home location. Set the radius (km), minimum magnitude, and time window (days) to your preference. The coordinates, radius, magnitude and window are sent to the SED service with every query (see [Notes](https://github.com/prusuino/ha_swiss_earthquakes#notes)); if you would rather not send your exact home location, round the coordinates to two decimals.
4. Submit. The form rejects a radius of 0, a time window under a day and coordinates outside the valid range, and sends one query to the SED service first — an unreachable service shows up here rather than as a failed setup afterwards.
5. Done. Add the integration again for a different location or radius — each instance is independent.
6. Optional: register the [strategy file](https://github.com/prusuino/ha_swiss_earthquakes#adding-the-strategy-as-a-resource) as a resource and set up the [dashboard](https://github.com/prusuino/ha_swiss_earthquakes#dashboard). The integration works fully without it — this only saves you building the map card yourself.

**Changing an entry later.** Open the entry's menu (⋮) under **Settings → Devices & services → Swiss Earthquakes (SED)** and choose **Reconfigure** to change the location, radius, minimum magnitude or time window in place. Sensors and markers keep their ids and history; the device name and entry title follow the new radius. Entity ids suggested at creation contain the radius of that time and are not renamed.

## Removal

1. **Settings → Devices & services → Swiss Earthquakes (SED)**, open the entry's menu (⋮) and choose **Delete**; repeat for every location. The entities, their history, the map markers and the device go with the entry.
2. If you registered the strategy file as a dashboard resource, remove it under **Settings → Dashboards → Resources** and delete the dashboard built from it.
3. Remove the integration itself in the **Marketplace** (or HACS), then restart Home Assistant. With a manual installation, delete `custom_components/sed_earthquakes` instead.

## Troubleshooting

- **Dozens of markers, most of them tiny earthquakes.** Switzerland has continuous low-level background seismicity. Raise the minimum magnitude with **Reconfigure** (see [Setup](https://github.com/prusuino/ha_swiss_earthquakes#setup) and the [Notes](https://github.com/prusuino/ha_swiss_earthquakes#notes)).
- **No earthquakes from far away, even with a large radius.** The SED's own catalog covers Switzerland and its immediate border regions (see [Background](https://github.com/prusuino/ha_swiss_earthquakes#background)).
- **The markers are not on the overview Home Assistant generates by itself.** They are hidden by default so they do not flood it. A Map card that selects them by source shows them (see [Building the map card yourself](https://github.com/prusuino/ha_swiss_earthquakes#building-the-map-card-yourself)).
- **A card or template that names a marker stops working.** A marker only exists while its earthquake is in the time window. Address the markers by their `source` attribute instead (see [Addressing the map markers](https://github.com/prusuino/ha_swiss_earthquakes#addressing-the-map-markers)).
- **The count stops at 200 and the oldest markers are missing.** Each refresh asks for at most 200 events, newest first. Raise the minimum magnitude or shorten the time window (see [Notes](https://github.com/prusuino/ha_swiss_earthquakes#notes)).
- **Sensors and markers are unavailable.** The SED service cannot be reached; they come back with the next successful refresh. After three refreshes in a row a repair notice names the host and the reason; an invalid TLS certificate is the operator's to fix (see [Notes](https://github.com/prusuino/ha_swiss_earthquakes#notes)).
- **The entity ids still show the old radius after Reconfigure.** The ids suggested at creation are not renamed; rename an entity in its settings if you want it to match (see [Setup](https://github.com/prusuino/ha_swiss_earthquakes#setup)).
- **Magnitude or place of a fresh earthquake change afterwards.** Very recent events are often only automatically determined and can change after manual review by the SED (see [Disclaimer](https://github.com/prusuino/ha_swiss_earthquakes#disclaimer)).
- **The trigger or the condition is not in the automation editor.** The trigger needs Home Assistant 2026.10 or newer, the condition 2026.11 or newer (see [Trigger](https://github.com/prusuino/ha_swiss_earthquakes#trigger-in-the-automation-editor) and [Condition](https://github.com/prusuino/ha_swiss_earthquakes#condition-in-the-automation-editor)).
- **Something else.** Switch on debug logging on the integration's page (**Enable debug logging**), reproduce the problem, switch it off again and attach the log and the entry's **Download diagnostics** file to an [issue](https://github.com/prusuino/ha_swiss_earthquakes/issues). Look through the file first: entity ids and names stay readable.

## Quality scale

The integration declares **Platinum** on the [Home Assistant integration quality scale](https://developers.home-assistant.io/docs/core/integration-quality-scale/). Bronze: a config flow with tests, unique ids for every entity, brand images, installation and removal instructions, a connection check before an entry is created, no duplicate entries, runtime data on the config entry. Silver on top of it: the sensors and map markers go unavailable and say so in the log while the SED service cannot be reached, entries unload cleanly, every setup and Reconfigure parameter is documented, parallel updates are declared, and a test suite covers more than 95 % of the code on every push. Gold on top of that: a device per entry, a diagnostics download, repair notices, a Reconfigure flow, sensor names, sensor icons and error messages from the translation files in German, English, French and Italian, and documentation of the data updates, use cases, examples, known limitations and troubleshooting. Platinum on top of that: no Python dependencies and Home Assistant's own web session for every request, and the whole code is typed and checked by mypy in strict mode on every push. The tier is self-assessed, as it is for every custom integration; the per-rule status is in `custom_components/sed_earthquakes/quality_scale.yaml`.

## Notes

- **Repairs.** When the SED service has not answered for three refreshes in a row, or rejects the connection because of an invalid TLS certificate, a notice appears under **Settings → Repairs** naming the host and the reason; it disappears on its own with the next successful refresh.
- Switzerland has continuous low-level background seismicity — with the default settings (150 km, magnitude ≥ 0, 30 days) you'll typically see dozens of entities, mostly very small (M<1) events. Raise the minimum magnitude if you only want noticeable events.
- This integration is unofficial and not affiliated with, endorsed by, or supported by the SED or ETH Zurich. It only reads their published data via the standard FDSN protocol.
- Each refresh asks the SED service for at most 200 events, newest first. With a large radius, a low minimum magnitude and a long time window, a busy period (an earthquake swarm, say) can exceed that: the oldest events of the window are then left out — the count sensor stops at 200 and the oldest markers disappear early. Raise the minimum magnitude or shorten the window if that matters to you.
- What leaves your instance: with every refresh, the configured latitude and longitude, radius, minimum magnitude and time window are sent to `https://eida.ethz.ch/fdsnws/event/1/query` as query parameters over HTTPS — nothing else, and no identifiers. The coordinates default to your home location at full precision; entering them rounded to two decimals (about 1 km) makes no practical difference to the result. See [SECURITY.md](https://github.com/prusuino/ha_swiss_earthquakes/blob/main/SECURITY.md).
- If the FDSN service is unreachable, the sensors and the map markers become unavailable rather than showing stale data, and come back on the next successful refresh. The log records the HTTP status (or the error type) of the failed request, not its URL. When the service rejects the connection because of an invalid TLS certificate, or does not answer for several refreshes in a row, a **repair issue** in Settings explains what is going on — the certificate case is the operator's to fix, not yours — and disappears with the next successful refresh. The integration never falls back to plain HTTP: the request carries your coordinates.
- A marker whose earthquake has aged out of the time window is removed completely — entity and entity-registry entry — so it does not linger as an unavailable entity. Markers of earthquakes still in the window keep whatever you changed on them (name, visibility, area).
- **Download diagnostics** (entry menu under **Settings → Devices & services**) gives the entry's configuration, what the integration last fetched and the current state of its entities, with coordinates, distances, credentials and the entry's title and unique id redacted. Entity ids and names stay readable and can contain a place or stop name, so look through the file before attaching it to a public issue.

## Data source & license

This integration reads live data from the SED's public FDSN Event Web Service. Citing the source is required whenever this data is displayed — see [NOTICE.md](https://github.com/prusuino/ha_swiss_earthquakes/blob/main/NOTICE.md) for details. Every entity sets Home Assistant's `attribution` attribute accordingly.

## Disclaimer

This integration is provided **as-is, without any warranty**. Data is retrieved from a third-party published source and may be inaccurate, delayed, incomplete, or unavailable — earthquake parameters (location, time, magnitude) for very recent events are often only automatically determined and can change after manual review by the SED. Do not rely on this integration for safety-critical decisions. The author(s) accept **no responsibility or liability** for any damage, loss, incorrect readings, or other issues arising from using this integration, whether it stops working, behaves unexpectedly, or never worked correctly for your setup in the first place.

## License

Source code: MIT — see [LICENSE](https://github.com/prusuino/ha_swiss_earthquakes/blob/main/LICENSE). Earthquake data: see [NOTICE.md](https://github.com/prusuino/ha_swiss_earthquakes/blob/main/NOTICE.md) for the SED's attribution requirement.

## Related integrations

More Home Assistant integrations from the same author:

- [Swiss Waters](https://github.com/prusuino/ha_swiss_waters) — live water temperature, water level, discharge and flood danger levels of Swiss rivers and lakes
- [Swiss Charging Stations](https://github.com/prusuino/ha_swiss_charging_stations) — real-time availability and prices of public EV charging stations in Switzerland
- [Austrian Charging Stations](https://github.com/prusuino/ha_austrian_charging_stations) — real-time availability of public EV charging stations in Austria
- [Swiss Transport](https://github.com/prusuino/ha_swiss_transport) — live public-transport departure boards and saved connections
- [Swiss Parking](https://github.com/prusuino/ha_swiss_parking) — live free parking spaces in Swiss cities
- [Swiss Electricity Price](https://github.com/prusuino/ha_swiss_electricity_price) — electricity tariffs of any Swiss grid operator (ElCom)
- [Swiss Solar Reference Price](https://github.com/prusuino/ha_swiss_solar_reference_price) — the Swiss solar reference market price (SFOE)
- [Swiss Avalanche Bulletin](https://github.com/prusuino/ha_swiss_avalanche_bulletin) — the official SLF avalanche bulletin for your location
- [Swiss Public Alerts](https://github.com/prusuino/ha_swiss_public_alerts) — official Swiss public alerts (Alertswiss) with home-location matching
- [Innoxel Master 3](https://github.com/prusuino/ha_innoxel_master3) — local control of the Innoxel Master 3 home-automation system
- [Swiss Hail Protection](https://github.com/prusuino/ha_swiss_hail_protection) — Swiss hail warnings for your blinds: the official VKF hail-protection signal or the MeteoSwiss hail radar around your location
- [Swiss Lottery](https://github.com/prusuino/ha_swiss_lottery) — the latest Swiss Lotto, EuroMillions and EuroDreams draws from Swisslos, your tickets checked against every draw, with a dashboard card
- [Swiss Meteo](https://github.com/prusuino/ha_swiss_meteo) — MeteoSwiss open data: local forecast, live station values, official warnings, pollen, station history and dashboard cards
- [Swiss Solar Forecast](https://github.com/prusuino/ha_swiss_solar_forecast) — PV production forecast from the MeteoSwiss local forecast and the Sonnendach solar cadastre
- [Marstek Venus Surplus Control](https://github.com/prusuino/ha_venus_surplus_control) — runs a Marstek Venus battery from PV surplus, also next to an inverter battery
- [Swiss Shared Mobility](https://github.com/prusuino/ha_swiss_shared_mobility) — shared bikes, e-scooters and cars available near you in Switzerland
- [RD30 Digital Interface](https://github.com/prusuino/ha_rd30) — 30 contact inputs of an AK MODUL-BUS RD30 over a serial device server
- [Swiss Webcams](https://github.com/prusuino/ha_swiss_webcams) — the weather cameras of MeteoSwiss and any webcam of your own, with a card for panoramas

## Support

If this integration is useful to you, you can support its development:

<a href="https://www.buymeacoffee.com/prusuino"><img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me A Coffee" height="41"></a>
