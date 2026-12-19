# Geoscience Australia Earthquakes

A Home Assistant integration for the earthquakes [Geoscience Australia](https://earthquakes.ga.gov.au/) has recorded over the last 7 days. It counts quakes located in Australia, tracks quakes near a location you choose, puts them on a map card, and fires an event you can use for your own alerts.

- No account or API key is needed.
- It polls GA's public feed every 10 minutes.
- You set it up in the UI. There is no YAML.

<!-- ha-marketplace:exclude-start -->
## Installation

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=Joori&repository=ha-ga-earthquakes&category=integration)

1. Click the button above, or search for **Geoscience Australia Earthquakes** under **Settings → Marketplace**.
2. Click **Download**.
3. Add the integration with the button below, or under **Settings → Devices & services → Add integration**.

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=ga_earthquakes)

You need Home Assistant 2026.11 or newer.
<!-- ha-marketplace:exclude-end -->

## Configuration

| Field | Default | What it does |
|---|---|---|
| Location | Your Home zone | The point distances are measured from. Drag the pin to choose another place. |
| Radius | 500 km | Quakes within this distance count as *nearby*. |
| Minimum magnitude | 3.0 | Smaller quakes are left out of *nearby*. |

- You can add the integration more than once, with one entry per location.
- To change the radius or minimum magnitude later, open the integration and click **Configure**. The entry reloads by itself.
- To move the location, delete the entry and add it again.

## Entities

Each location gets one device. The entity IDs below are for an entry at your Home zone. Other locations get their coordinates in the name.

| Entity | State | Attributes |
|---|---|---|
| `sensor.ga_earthquakes_australia_7d` | Number of quakes GA located in Australia in the last 7 days | – |
| `sensor.ga_earthquakes_nearby` | Number of quakes within the radius at or above the minimum magnitude | `radius_km`, `min_magnitude` |
| `sensor.ga_earthquakes_latest` | Magnitude of the newest nearby quake | `event_id`, `place`, `time`, `magnitude_type`, `depth_km`, `distance_km`, `felt_reports` |
| `geo_location.<place>` | Distance from your location in km | `event_id`, `magnitude`, `magnitude_type`, `time`, `depth_km` |

- There is one `geo_location` entity per nearby quake. Entities are added and removed as quakes enter and leave GA's 7-day window.
- To show them on a map card, use the `ga_earthquakes` geo location source:

```yaml
type: map
geo_location_sources:
  - ga_earthquakes
entities:
  - zone.home
```

- If GA can't be reached, every entity goes unavailable until the next successful update.

## Event: `ga_earthquakes_new_quake`

The integration fires this event once for each new nearby quake, meaning one within the radius and at or above the minimum magnitude. Quakes already in the feed when Home Assistant starts or the entry reloads do not fire it.

```yaml
entry_id: 01JF...            # the config entry the quake matched
location: GA Earthquakes     # that entry's title
event_id: ga2026yzfyys
magnitude: 2.8
magnitude_type: MLa075
place: Near Collie, WA
time: "2026-12-18T12:08:17.399000+00:00"   # origin time, UTC
latitude: -33.3314
longitude: 116.2355
depth_km: 5
distance_km: 157
located_in_australia: true
felt_reports: 45
```

A quake can grow above your minimum magnitude after GA reviews it. In that case the event fires when the revised value first meets your filter.

## Example alert automation

```yaml
alias: Earthquake nearby
triggers:
  - trigger: event
    event_type: ga_earthquakes_new_quake
conditions:
  - condition: template
    value_template: "{{ trigger.event.data.magnitude >= 4 }}"
actions:
  - action: notify.mobile_app_your_phone
    data:
      title: "Earthquake M{{ trigger.event.data.magnitude }}"
      message: >-
        {{ trigger.event.data.place }},
        {{ trigger.event.data.distance_km }} km away,
        depth {{ trigger.event.data.depth_km }} km.
mode: queued
```

Change `notify.mobile_app_your_phone` to your own notify action. You can drop the condition to be told about every nearby quake.

## Data and attribution

Earthquake data: © Commonwealth of Australia (Geoscience Australia), licensed under [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/). Each entity shows this attribution. The test fixture in `tests/fixtures/` is a saved copy of the same feed, under the same licence.

This is a community project, not affiliated with or endorsed by Geoscience Australia. Do not use it for safety-critical warnings. For official information, see [earthquakes.ga.gov.au](https://earthquakes.ga.gov.au/).

## Development

The tests use [`pytest-homeassistant`](https://contributors.home-assistant.io/marketplace/guides/testing/) and need Python 3.14:

```bash
pip install -r requirements_test.txt
pytest
```

Report bugs and ideas in [issues](https://github.com/Joori/ha-ga-earthquakes/issues).
