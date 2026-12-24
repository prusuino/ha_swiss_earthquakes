# Changelog

## 1.12.1 — 2026-12-24

- **Quality scale: Platinum.** The whole code is typed and checked by mypy in strict mode on every push (the last open rule, `strict-typing`). Nothing changes in what the integration does: entities, ids, attributes and settings are as before.

## 1.12.0 — 2026-12-22

- **Fixed: a strong earthquake was missed when an aftershock followed before the next refresh.** The trigger *Earthquake detected* now looks at every earthquake, also at one published late or rated higher afterwards, and fires once for each, the strongest first.
- **Fixed: the same earthquake was announced again** after the SED corrected its time, and an old one after the latest was withdrawn.
- **Fixed: the condition *Recent earthquake* did not see a strong earthquake** once a weaker one had followed.
- **Fixed: a maintenance page of the SED was read as "no earthquakes"** and removed all map markers. It now counts as an outage.
- The notification blueprint uses the trigger and no longer repeats an earthquake after an outage. It needs Home Assistant 2026.10; import it again to get the fix. An automation made from the earlier version keeps working as before.

## 1.11.1 — 2026-12-15

- **README rewritten.** Short highlights at the top, the features as chapters of their own before the installation, then automations and troubleshooting. All links are full links, so they also work where the README is shown outside GitHub.
- New screenshots.
- Nothing changes in how the integration works.

## 1.11.0 — 2026-12-01

- **Quality scale: Gold.** The names of the three sensors now come from Home Assistant's translation files (German, English, French, Italian) instead of the integration's own word list, and the sensor icons from `icons.json`. A map marker keeps the title built from its earthquake (magnitude and place). The message of a failed update was already translated. The manifest declares the **gold** tier.
- **What you notice: nothing.** Entity ids, names, values, attributes and history stay as they are; the three sensors no longer carry an `icon` attribute, Home Assistant shows the same icon from the icon file. All entities stay enabled for new installations: the three sensors are the main values of an entry, and the map markers are hidden from the default map as before.

## 1.10.1 — 2026-11-30

- **The dashboard updates itself.** The dashboard strategy file is now served so that the browser asks Home Assistant on every page load whether it has changed: it keeps its copy while nothing is new and fetches the new file right after an update of the integration, instead of showing an old dashboard for hours or days. The resource URL needs no `?v=…`; existing resource entries keep working.

## 1.10.0 — 2026-11-29

- **Quality scale Silver.** The test suite now covers the whole integration (a complete entry from setup to unload, the three sensors, the map markers with revisions, expiry and the migration of older markers, the reconfigure dialog, certificate and connection errors, the condition, and the diagnostics download): 99 % of statements and branches, and the test workflow fails below 95 %. The entities declare `has_entity_name` and `PARALLEL_UPDATES`; the manifest declares the **silver** tier. Entity ids stay as they are. Entity names stay as they are on Home Assistant 2026.10 and newer; on an older version the device name is now put in front of the name of the three sensors. Map markers keep their name on every version.

## 1.9.5 — 2026-11-24

- **Diagnostics without distances.** The diagnostics download no longer contains distances: the state of the map markers (their distance from the home zone), distance sensors and every distance field are redacted, like the coordinates already were. The points they lead to are public, so a handful of distances was enough to work out where they were measured from. If you posted a diagnostics file publicly, consider removing it.

## 1.9.4 — 2026-11-23

- **Fixed: "Earthquake detected" stayed silent for the first earthquake after a quiet time.** While there is no earthquake in the time window the latest-earthquake sensor has no value, and Home Assistant ignores every change out of "unknown". So the trigger did not fire for the first quake after a calm period — in a quiet region with a small radius that was every quake. It also missed a quake recorded while the SED could not be reached. Both now fire; an event that only reappears unchanged after an outage does not fire again.
- Tests for the trigger with real automations.

## 1.9.3 — 2026-11-19

- The Home Assistant Marketplace lists the integration under *Weather & alerts → Public warnings*. The repository is marked as made for Switzerland. Nothing changes in how the integration works.

## 1.9.2 — 2026-11-10

- **New icon and logo.** The integration has a new icon and a new logo, now with a variant for the dark theme. They appear under Settings → Devices & services and in the Marketplace. The README gained a header image.

## 1.9.1 — 2026-11-09

- **Version on the service card.** The integration's version now appears on its service card under Settings → Devices & services, where the entities are listed.

## 1.9.0 — 2026-11-09

- **Quality scale Bronze.** The integration keeps its coordinator in the config entry's runtime data, the README gained removal instructions and a quality-scale section, and the manifest declares the **bronze** tier. A test suite (FDSN parser, error descriptions, range checks, repair notices, config flow with setup, duplicate, unreachable service and reconfigure) runs on every push. The README now describes the repair notices, and a removed entry takes its notice with it. No change to entities or configuration.

## 1.8.0 — 2026-11-08

- **New: reconfigure an entry in place.** The entry's menu under **Settings → Devices & services** now offers *Reconfigure*: change the location, the radius, the minimum magnitude or the time window without deleting the entry. The sensors and map markers keep their ids and history, the device name and the entry title follow the new radius, and markers of earthquakes outside the new radius or window disappear with the reload. The form checks the values and queries the SED service once, as the setup form does, and refuses a change that would duplicate another entry. Suggested entity ids carry the radius from the time the entity was created (`sensor.sed_earthquakes_count_150km_7f3a`); they are not renamed, rename them yourself if you care.
- **New: a condition in the automation editor** (Home Assistant 2026.11 or newer). *Recent earthquake* passes while the newest earthquake of a location happened within the last hours you set (default 24) and reaches a minimum magnitude. In all four languages; on older versions the entry is simply not offered.

## 1.7.2 — 2026-11-06

- **Fixed: the blueprint *notify on an earthquake* never sent a notification.** It stopped with a template error on every earthquake. Re-import the blueprint to get the fix (Settings → Automations & scenes → Blueprints → the blueprint's menu → Re-import).

## 1.7.1 — 2026-11-06

- **Fixed: the diagnostics download could contain private values.** The entry's unique id went out unredacted: depending on the integration it holds the coordinates of the entry or, for a VKF entry of Swiss Hail Protection, the device serial. The text of the last error could also repeat a request URL. The unique id, the entry title and the entry's name and location fields are now redacted, and only the type of the last error is reported. If you have shared a diagnostics file from the previous version, consider it exposed.

## 1.7.0 — 2026-11-06

- **New: diagnostics download.** The entry menu under **Settings → Devices & services** offers *Download diagnostics*: the entry's configuration, what was last fetched and the current state of its entities, with coordinates, credentials and other personal values redacted and long lists cut. Attach it to an issue report.

## 1.6.0 — 2026-11-06

- **New: a trigger in the automation editor** (Home Assistant 2026.10 or newer). *Earthquake detected* fires when the latest-earthquake sensor of a location changes, optionally only from a minimum magnitude; it targets the integration's own sensors, with the usual *for* and behaviour options, in all four languages. On older versions the entry is simply not offered.
- **New: a blueprint, *notify on an earthquake*.** One-click import from the README: picks the latest-earthquake sensors of your locations, a minimum magnitude and your phone, and sends place, magnitude, depth, distance and time; an action field takes your own steps with the text as `{{ message }}`.

## 1.5.1 — 2026-10-25

- **New: a clear message when the SED service itself is broken.** When the FDSN service rejects the connection because of an invalid TLS certificate (as happened on 2026-10-25, when the certificate of eida.ethz.ch had expired), the integration now says so: the entry's setup error reads *rejected the connection because its TLS certificate is invalid (certificate has expired)* instead of a bare connection error, and a **repair issue** explains that nothing is wrong with your installation, that the operator has to renew the certificate and that the sensors recover on their own. A service that does not answer at all for three refreshes in a row raises a similar notice. Both disappear with the next successful refresh. In all four languages.
- The integration still refuses to fall back to an unencrypted connection: the request carries your coordinates, and a silent downgrade to HTTP would expose them.

## 1.5.0 — 2026-08-29

- **Changed: the sensors' suggested entity ids carry a short tag of the config entry** — the last four characters of the entry id, lower-cased, after the radius: `sensor.sed_earthquakes_count_150km_7f3a`, `sensor.sed_earthquakes_latest_150km_7f3a`, `sensor.sed_earthquakes_latest_summary_150km_7f3a`. The radius alone did not tell two entries apart: a second entry at another location with the same radius (a home and a holiday location, say) suggested the very same ids, which Home Assistant resolved by appending `_2` to whichever entry loaded second, so an automation copied between the entries silently targeted the wrong one. A suggested id only applies when an entity is first created, so **the sensors of existing entries keep the ids they have** — unique ids are unchanged, nothing is renamed, and there is nothing to do on upgrade. The README entity table shows the pattern.
- **Changed: map markers get a language-neutral entity id.** A new marker is created as `geo_location.sed_earthquake_<event>_<tag>` (`geo_location.sed_earthquake_2026nuuviw_7f3a`), built from the SED event id and the entry tag, instead of an id derived from its localized name (`geo_location.erdbeben_m2_3_sion_vs` on a German instance, `geo_location.earthquake_m2_3_sion_vs` on an English one). The id is the same in every language and does not change when the SED revises the event. **Markers that already exist keep their ids** until their earthquake ages out of the time window; only markers of new earthquakes get the new form. The friendly name is unchanged and still localized, and addressing markers by their `source` attribute, as the README recommends, works for both.
- **New: the setup form checks its values and the connection.** A radius of 0, a time window under a day and coordinates outside the valid range are rejected with a message next to the field instead of creating an entry that fails on its first refresh, and one query goes to the SED service before the entry is created, so an unreachable service shows up in the form (*The SED service could not be reached*) rather than as a failed setup afterwards.
- **Fixed: the dashboard strategy's text card says when the SED service is unreachable.** While the sensors were unavailable it read *No earthquakes in the configured time window*, as if the period were quiet; it now shows that the earthquake data is unavailable, in all four languages.
- Documented what the integration sends: with every refresh, the configured latitude and longitude, radius, minimum magnitude and time window go to the SED service as query parameters over HTTPS — nothing else, and no identifiers. SECURITY.md and the README now say so, with the tip to enter rounded coordinates if the exact home location should not leave your instance. A failed request is logged with its HTTP status only; the request URL, which carries the coordinates, no longer appears in the log.
- Documented: each refresh asks the SED service for at most 200 events, newest first, so in a busy period with a large radius, a low minimum magnitude and a long time window the oldest events of the window are left out.
- Changed: the device name shows the radius without a trailing `.0` (*Radius 150 km* instead of *Radius 150.0 km*), matching the entity ids. The titles of existing entries in the integrations list keep their original text.
- Changed: only connection and HTTP errors are reported as *SED earthquake data unreachable*; any other failure during a refresh is logged with its traceback instead of being disguised as a connection problem.
- Updated the bundled dashboard-strategy core to 1.1.1: `map: false` now also removes a map section inside a view, `max_columns` is honoured in the view-strategy flavour, and a view's header is kept when the strategy fills a single view.

## 1.4.0 — 2026-08-29

- **Fixed: the map markers of two overlapping entries no longer collide.** A marker's unique id was the SED event id alone, so when a second entry covered some of the same earthquakes (a home and a holiday location whose radii overlap, say), Home Assistant rejected that entry's markers for the shared events as duplicates — they were silently missing from its map, with nothing but a log line. The unique id now includes the config entry. **Existing markers are migrated automatically on the first start**: each entry's registry entries are moved to the new unique id in place, so entity ids, history, and anything you changed on a marker (name, visibility, area) are kept. Nothing to do on your side.
- **Fixed: map markers go unavailable while the SED service is unreachable**, as the sensors already did. Until now a marker kept showing its last known label indefinitely, however stale the data behind it was; it now follows the sensors and comes back on the next successful refresh.
- **Fixed: markers of expired earthquakes no longer linger in the entity registry.** When an earthquake aged out of the time window, its entity was removed but its entity-registry entry was left behind, so after the next restart every such event was back as an `unavailable` entity flagged `restored` — and stayed, since an expired event never returns; on a long-running installation these soon outnumbered the live markers. Expired events are now removed from the entity registry too, and **existing leftovers are cleaned up once on the next start** (markers of earthquakes that expire while Home Assistant is off are handled the same way). Markers of earthquakes still in the window are untouched, including anything you changed on them. Nothing to do on your side.
- **New: a dashboard strategy** replaces the automatic dashboard that 1.3.0 removed without a substitute. A strategy is a recipe Home Assistant renders in the browser: it stores nothing, overwrites nothing, and reflects your current setup on every page load — a second location gets its own section by itself, a removed one disappears with no leftover card. It renders the same full-screen map as before (markers labeled with the magnitude, shown even while no earthquake is in the time window) plus an overview per configured location: the earthquake count and the time of the latest event as tiles, and a text card with the latest and the strongest earthquake. Setup is in the README; in short, a new dashboard with:

  ```yaml
  strategy:
    type: custom:swiss-earthquakes
  views: []
  ```

  The strategy also appears in the **+ Add dashboard** dialog, honours `title`, `max_columns` and `map: false` under `strategy:`, and can fill a single view of an existing dashboard (`views: - strategy: {type: custom:swiss-earthquakes}`). Its texts follow the Home Assistant language (German, English, French, Italian).
- **One-time step:** the integration serves the strategy file at `/sed_earthquakes_files/swiss-earthquakes-dashboard.js` but does not register it as a Lovelace resource — the resource list is part of your dashboard configuration, and nothing is written there. Add it once under **Settings → Dashboards → ⋮ → Resources** (type *JavaScript module*); the README has the details. The map card snippet from the README keeps working unchanged, and an existing dashboard needs no adjustment.
- Changed: the minimum Home Assistant version is now **2025.4.0** (previously 2024.1.0). The file is served through `async_register_static_paths` (added in 2024.7), and the dashboard it builds uses the heading card (2024.10), `grid_options` card sizing (2024.11), the markdown card's `text_only` option (2025.3) and attribute labels on geo-location sources of the map card (2025.4) — older releases render the map, but without the magnitude label on the markers.
- Added `http` to the integration's dependencies, since it now serves a file.
- Documented: a map marker's entity id follows its localized name (`geo_location.erdbeben_…` on a German instance, `geo_location.earthquake_…` on an English one), so it differs between installations. The README now shows how to address markers independently of the language — the map card's `geo_location_sources` and the `source` attribute in templates.
- README: the installation instructions now describe the HACS default listing, with a My Home Assistant button that opens the integration directly in HACS.

## 1.3.0 — 2026-08-29

**Breaking:** the integration no longer creates an "Earthquakes Switzerland" dashboard for you. It wrote directly into Home Assistant's internal Lovelace storage, which could silently discard the entry again and recreated the dashboard even after a user had deliberately deleted it. Dashboards are now left entirely to the user. An existing dashboard from an earlier version is kept and kept working — nothing is deleted on update. The README explains how to add the built-in Map card in three steps; the card configuration is unchanged, so an existing dashboard needs no adjustment.

- Revised earthquakes are now applied. The SED corrects magnitude, location and depth after manual review; until now an event kept the values it was first published with, which also left its map marker at the outdated position. Known events now follow those revisions, including magnitude, icon, coordinates, distance, depth and time.
- Earthquake data is now fetched over HTTPS (`eida.ethz.ch`) instead of cleartext HTTP. Same official SED FDSN service, same data — but magnitudes and coordinates that automations act on can no longer be altered in transit.
- Entities that a user made visible by hand are no longer hidden again on every restart. New entities are still hidden by default so they don't flood the auto-generated overview map; existing ones are no longer rewritten.
- Added the missing English translation file. English users saw raw translation keys instead of field labels throughout the setup dialog.

## 1.2.0 — 2026-07-24

- New sensor `sensor.sed_earthquakes_latest_summary_<radius>km`: human-readable one-line summary of the most recent earthquake — "place · M magnitude · date/time" (localized date format) — for glanceable dashboard tiles. Full details (place, magnitude, time, depth, distance, event ID) as attributes. For automations, keep triggering on the timestamp sensor `sensor.sed_earthquakes_latest_<radius>km`.

## 1.1.0 — 2026-07-18

- Earthquake markers no longer appear on Home Assistant's auto-generated default dashboard map (which draws every geo_location entity in the system). They remain fully visible on the integration's own dashboard map card. Existing installations are migrated automatically; a user's own explicit show/hide choice in the entity registry is never overridden.

## 1.0.0 — 2026-07-16

Initial public release.

- `geo_location.earthquake_<magnitude>_<place>` — one entity per currently tracked earthquake, shown automatically on Home Assistant's built-in Map card
- `sensor.sed_earthquakes_count_<radius>km` — count of earthquakes in the configured radius/time window/magnitude threshold, with the strongest current event and a localized magnitude-scale reference as attributes
- `sensor.sed_earthquakes_latest_<radius>km` — timestamp of the most recent earthquake, so automations can reliably trigger on a new event
- Automatic dashboard setup with a native Map card showing each earthquake's magnitude directly on its marker
- Multi-language support (German, English, French, Italian) for entity names, device info, the dashboard, and the magnitude scale text, based on the Home Assistant language setting
- Config flow: location (defaults to Home Assistant's home location), radius (km), minimum magnitude, time window (days); supports multiple locations/radii via multiple config entries
- Data sourced from the SED's public FDSN Event Web Service (no API key required), refreshed every 10 minutes
- Quarry blasts filtered out server-side, only real earthquakes shown
- All entities carry the required SED data attribution
