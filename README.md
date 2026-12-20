# Hella ONYX.CENTER Custom Component for Home Assistant

[![License](https://img.shields.io/github/license/muhlba91/onyx-homeassistant-integration?style=for-the-badge)](LICENSE)
[![Release workflow](https://img.shields.io/github/actions/workflow/status/muhlba91/onyx-homeassistant-integration/release.yml?style=for-the-badge)](https://github.com/muhlba91/onyx-homeassistant-integration/actions/workflows/release.yml)
[![Coverage](https://img.shields.io/coveralls/github/muhlba91/onyx-homeassistant-integration?style=for-the-badge)](https://coveralls.io/github/muhlba91/onyx-homeassistant-integration)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/muhlba91/onyx-homeassistant-integration/badge?style=for-the-badge)](https://scorecard.dev/viewer/?uri=github.com/muhlba91/onyx-homeassistant-integration)
[![Marketplace](https://img.shields.io/badge/Marketplace-Default-orange.svg?style=for-the-badge)](https://www.home-assistant.io/integrations/marketplace/)
[![All contributors](https://img.shields.io/github/all-contributors/muhlba91/onyx-homeassistant-integration?color=ee8449&style=for-the-badge)](#contributors)
<!-- sized badge: markdown image syntax cannot set width and height -->
<!-- markdownlint-disable-next-line MD033 -->
<a href="https://www.buymeacoffee.com/muhlba91" target="_blank"><img src="https://cdn.buymeacoffee.com/buttons/default-orange.png" alt="Buy Me A Coffee" height="28" width="150"></a>

This component creates an integration that provides the following entities to control [Hella's ONYX.CENTER](https://www.hella.info/) via Home Assistant:

- **cover** entities for shutters, raffstores, awnings, pergolas and screens
- **light** entities for basic, dimmable and RGBW lights
- **weather station** sensor entities
- **tag** sensor entities for ONYX.TAG sun and temperature devices
- **input** binary sensor entities for rain sensors and alarm contacts
- **identify** button entities for supported devices
- **software update** entity of the ONYX.CENTER
- **automation** switch entities of the ONYX.CENTER

---

## Limitations

This integration is based on personal needs, and Hella's API design diverges from Home Assistant's value conventions in a few areas.

The following limitations apply:

| Limitation | Description | Bound By |
| --- | --- | --- |
| Shutter Position | Home Assistant takes the position 0 as closed and 100 as open; Hella uses the opposite. | Home Assistant |
| Tilt Position | Home Assistant takes the position 0 as closed and 100 as open; Hella's values range between 0-90 and 0-180. | Home Assistant / Hella |
| Light Brightness | Home Assistant uses 0-255 (displayed as 0-100%); Hella's values range between 0-65535. | Home Assistant / Hella |

### Realtime Updates / Streaming API

The integration keeps a connection to the ONYX API event stream open, which sends the complete state on connect and changes afterwards. Positions and brightness of moving devices are calculated from the reported animations. Every scan interval, the stream is reconnected to replace the state with a fresh one from the ONYX.CENTER. A shorter scan interval corrects deviations sooner but reconnects more often; 30-180 minutes are suggested. Connection losses are reconnected automatically. If the ONYX.CENTER sends nothing for 90 seconds, for example while it restarts, the entities become unavailable until it sends events again. If the stream fails unexpectedly, the entities become unavailable and the integration restarts the stream every minute until it succeeds.

This integration requires API v6. If your ONYX.CENTER does not support it, update its firmware.

Devices removed from the ONYX.CENTER become unavailable and can be deleted from the Home Assistant device page. New devices are detected automatically; the integration reloads to add their entities.

---

## Installation

Install the integration through the [Marketplace](https://www.home-assistant.io/integrations/marketplace/), which requires Home Assistant 2026.12.0 or newer:

- Open **Settings > Marketplace**.
- Search for and install the `Hella ONYX.CENTER` integration.

### Releases / Versions

The integration offers the following references:

- `main`: latest development branch (may contain unreleased commits)
- `v*`: semantic-versioned releases; pin one of these for a fixed version

## Configuration

Add the integration from **Settings > Devices & Services**. All device options, including switching between the local and cloud API, can be changed later through the integration's **Configure** dialog.

| Configuration Key | Description |
| --- | --- |
| API Code | The code retrieved by the ONYX app when allowing a new client to connect. |
| Fingerprint | Your ONYX.CENTER fingerprint. |
| Access Token | The access token. |
| Local IP Address (optional) | The local IP address or hostname, optionally with a port, of your ONYX.CENTER; leave empty to use the cloud API (see [Local API Access](#local-api-access)). |
| Interpolation Frequency | Frequency in seconds to update the position or light intensity while moving. A lower value results in smoother transitions and more updates. Set to 0 to disable interpolation. Default: 5. |
| Additional Moving Delay | Additional time in milliseconds after the end of a movement or dimming. For shutters this extends the opening or closing state; for lights it delays the final animation-end update. Default: 1000. |
| \[Shutters] Closed Tolerance | Tolerance in percent within which a shutter counts as closed, as shutters often stop a few percent short of fully closed. Default: 3. |
| \[Shutters] Moving Timeout | Maximum time in seconds a shutter is shown as opening or closing after a command if the ONYX.CENTER reports no movement. Minimum: 30, above the 21 seconds a command can take with its retry. Default: 180. |
| \[Lights] Minimum Dim Duration | The minimum dim duration in milliseconds to use when dimming a light. Clamped to the range reported by the light itself, if any. Default: 200. |
| \[Lights] Maximum Dim Duration | The maximum dim duration in milliseconds to use when dimming a light. Clamped to the range reported by the light itself, if any. Default: 2000. |
| Scan Interval | Interval in minutes to reconnect the event stream and replace the state with a fresh one. Set to 0 to disable periodic reconnects. Default: 60. |

### Authentication

Specify either a **fingerprint** and **access token** pair or an **API code** from the ONYX app. When an API code is provided, the fingerprint and access token fields are ignored, and the integration exchanges the code for credentials through the API.

If the ONYX.CENTER rejects the stored credentials, Home Assistant automatically prompts for re-authentication.

### Local API Access

Use the local API for better stability and resilience. The cloud API depends on the Hella cloud relay and your internet connection; when the relay cannot reach your ONYX.CENTER, the event stream drops and commands can fail. The local API talks to the ONYX.CENTER directly and avoids this dependency. Give the ONYX.CENTER a fixed address, such as a DHCP reservation, so that it stays reachable.

> [!WARNING]
> The local API does not verify the self-signed TLS certificate of the ONYX.CENTER, so traffic on the local network is not authenticated by a trusted certificate authority.
> Use local API access only on a network you trust.

To use local API access, provide the local IP address or hostname of your ONYX.CENTER device and follow [Authentication](#authentication) for credentials.

If a local address is provided, the integration connects only to the local API.

If the local address is empty, the integration uses the cloud API. At startup, the integration logs at info level whether it uses the `local` or `cloud` API (`using the local API: ...`); check this line if you expect local access. The line contains the fingerprint and the local address, not the access token. To see it, enable info logs in `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.hella_onyx: info
```

## Entities

Once configured, the integration creates the following entities:

| Entity | Description |
| --- | --- |
| Cover | Manages the shutter, raffstore, awning, pergola or screen. [API Reference](https://developers.home-assistant.io/docs/core/entity/cover/) |
| Light | Manages the basic, dimmable or RGBW light. RGBW lights show and set either hue and saturation or color temperature (within the reported range, else 2700-10500 K), following the ONYX.CENTER. Setting a color or color temperature on a light that is off also turns it on to the last reported target brightness, or else full brightness. [API Reference](https://developers.home-assistant.io/docs/core/entity/light/) |
| Binary Sensor (Input) | Reports whether a rain sensor or alarm contact is triggered. The device class follows the configured role: moisture for rain sensors, smoke for fire alarms, and safety for wind or generic alarms. [API Reference](https://developers.home-assistant.io/docs/core/entity/binary-sensor/) |
| Button (Identify) | Winks the device to identify it: shutters move a short distance and back, lights blink, and other devices light an LED. Disabled by default (configuration); created for devices that support winking. [API Reference](https://developers.home-assistant.io/docs/core/entity/button/) |
| Switch (Automation) | Enables or disables a safety or comfort automation of the ONYX.CENTER, such as wind protection; disabling an automation also cancels its active commands. The switch is named after the automation with the suffix "Automation". Automations without a name are named after their device when the device ID appears in the automation ID, otherwise after their type or ID. Attributes `automation_id`, `automation_type` and `emoji` identify the automation. Switches belong to the ONYX.CENTER device and are disabled by default (configuration). [API Reference](https://developers.home-assistant.io/docs/core/entity/switch/) |
| Update | Manages software updates of the ONYX.CENTER. An update is offered while the ONYX.CENTER reports one; the ONYX.CENTER checks for updates on its own, and newly found updates appear on the next reconnect. While an update is transferred, the entity shows the progress. The entity is unavailable when no update status is reported. [API Reference](https://developers.home-assistant.io/docs/core/entity/update/) |
| Sensor (Device Type) | Reports the device type of the ONYX device (diagnostic). For an unknown device type, a diagnostic sensor shows the raw type reported by the ONYX.CENTER. Known unsupported types such as remotes create no entities. [API Reference](https://developers.home-assistant.io/docs/core/entity/sensor/) |
| Sensor (System State) | Reports the calibration and collision state (`ok`, `not_calibrated`, `collision`, `collision_not_calibrated`) of a shutter or pergola as a diagnostic sensor when provided by the device. [API Reference](https://developers.home-assistant.io/docs/core/entity/sensor/) |
| Sensor (Active Command) | Reports the source type of the command a shutter or light executes (`client`, `automation`, `device`, `unattributed` or `none`) as a diagnostic sensor; command details are unrecorded attributes. [API Reference](https://developers.home-assistant.io/docs/core/entity/sensor/) |
| Sensor (Weather Humidity) | Reports the humidity of the weather sensor, ONYX.PERGOLA control unit or temperature tag. [API Reference](https://developers.home-assistant.io/docs/core/entity/sensor/) |
| Sensor (Weather Temperature) | Reports the temperature of the weather sensor, ONYX.PERGOLA control unit or temperature tag. [API Reference](https://developers.home-assistant.io/docs/core/entity/sensor/) |
| Sensor (Weather Air Pressure) | Reports the air pressure of the weather sensor. [API Reference](https://developers.home-assistant.io/docs/core/entity/sensor/) |
| Sensor (Weather Wind Peak) | Reports the wind peak of the weather sensor. [API Reference](https://developers.home-assistant.io/docs/core/entity/sensor/) |
| Sensor (Weather Wind Speed) | Reports the current wind speed of the weather sensor. [API Reference](https://developers.home-assistant.io/docs/core/entity/sensor/) |
| Sensor (Weather Sun Brightness) | Reports the current sun brightness of the weather sensor or sun tag when provided. [API Reference](https://developers.home-assistant.io/docs/core/entity/sensor/) |
| Sensor (Weather Sun Brightness Peak) | Reports the sun brightness peak of the weather sensor or sun tag. [API Reference](https://developers.home-assistant.io/docs/core/entity/sensor/) |
| Sensor (Weather Sun Brightness Sink) | Reports the sun brightness sink of the weather sensor or sun tag. [API Reference](https://developers.home-assistant.io/docs/core/entity/sensor/) |

The following ONYX devices are **community tested only** due to the lack of a testing device:

- Light (thank you [@clostermannshof](https://github.com/clostermannshof))
- Weather Station (thank you [@mrogin-technic](https://github.com/mrogin-technic))
- Tags (sun, temperature)

The following ONYX devices are **experimental** because they are untested; report issues on GitHub:

- Screens
- RGBW lights
- Inputs (rain sensors, alarm contacts)
- ONYX.PERGOLA control unit temperature and humidity
- Automation switches

The input binary sensors only report the contact state; how the ONYX.CENTER reacts to a triggered contact is configured on the ONYX.CENTER itself. Do not rely on them as a fire or alarm system.

Disabling a safety automation, such as wind protection, leaves your shading products unprotected until it is enabled again. Enable automation switches only when needed, and keep them out of Home Assistant automations that could disable them unintentionally. New automations are detected automatically; the integration reloads to add their switches. Removed automations become unavailable and must be removed from Home Assistant manually.

The API does not document how an RGBW light switches between color and white tone; the integration assumes that setting a color or color temperature switches it. Report unexpected behavior in an issue.

A device command (cover, light, button) that fails is retried once after a random delay of 0.5 to 1 second. Each attempt times out after 10 seconds, so a command takes about 21 seconds at most. Malformed responses and invalid URLs are not retried; they fail immediately without a retry warning. Switching automations has a 15-second timeout and no retry; installing an update has a 30-second timeout and no retry. If the final attempt fails, the action raises a `HomeAssistantError` so automations and scripts can continue via `continue_on_error: true`. The integration logs one warning for the retry and one error for the final failure; the client logs the HTTP status of rejected requests.

A retry after a timeout can repeat a command the ONYX.CENTER already ran. Open, close, stop and position commands are idempotent; other commands may repeat their effect.

The integration avoids writing the access token to logs: log messages and update errors passed to Home Assistant are redacted, request headers are stripped, and raw HTTP errors are not chained on command exceptions.

Installing an update restarts the ONYX.CENTER, which can take several minutes: devices cannot be controlled, and their entities become unavailable after 90 seconds without events until the center returns. The update entity stays available and shows the installation in progress until the ONYX.CENTER returns; if it does not return within 30 minutes, a warning is logged and progress resets. Keep the ONYX.CENTER powered during installation; Home Assistant does not create a backup of it.

---

## Development

Tool versions (Python, uv, Poetry, actionlint, gitleaks, rumdl) are managed with [mise](https://mise.jdx.dev): run `mise trust` and `mise install` once, then use `poetry run pytest`, `poetry run ruff check .`, `poetry run ruff format --check .`, `poetry check`, `rumdl check .`, `actionlint` and `gitleaks git --redact`.

Install Python dependencies with [Poetry](https://python-poetry.org/):

```bash
poetry install
```

### Testing

1. Install dependencies as shown above.

2. Run tests with `pytest`:

   ```bash
   poetry run pytest
   ```

Run mutation testing with `mutmut`:

```bash
poetry run mutmut run
poetry run mutmut results
```

### Linting and Code Style

The project uses [ruff](https://github.com/astral-sh/ruff), `rumdl`, `actionlint`, `gitleaks` and [pre-commit](https://pre-commit.com/).

1. Install dependencies as shown above.

2. Install pre-commit hooks (installs both `pre-commit` and `commit-msg` hooks by default):

   ```bash
   poetry run pre-commit install
   ```

3. Run checks locally:

   ```bash
   poetry check
   poetry run ruff check .
   poetry run ruff format --check .
   rumdl check .
   actionlint
   gitleaks git --redact
   ```

### Commit Message

This project follows [Conventional Commits](https://www.conventionalcommits.org/), and commit messages must adhere to `.conform.yaml`.

---

## Brand Assets

[`custom_components/hella_onyx/brand/`](custom_components/hella_onyx/brand/) copyright by [HELLA Sonnen- und Wetterschutztechnik GmbH](https://www.hella.info).

## Contributors

Thanks goes to these wonderful people ([emoji key](https://allcontributors.org/docs/en/emoji-key)):

<!-- ALL-CONTRIBUTORS-LIST:START - Do not remove or modify this section -->
<!-- prettier-ignore-start -->
<!-- markdownlint-disable -->
<table>
  <tbody>
    <tr>
      <td align="center" valign="top" width="14.28%"><a href="https://muehlbachler.io/"><img src="https://avatars.githubusercontent.com/u/653739?v=4?s=100" width="100px;" alt="Daniel Mühlbachler-Pietrzykowski"/><br /><sub><b>Daniel Mühlbachler-Pietrzykowski</b></sub></a><br /><a href="#maintenance-muhlba91" title="Maintenance">🚧</a> <a href="https://github.com/muhlba91/onyx-homeassistant-integration/commits?author=muhlba91" title="Code">💻</a> <a href="https://github.com/muhlba91/onyx-homeassistant-integration/commits?author=muhlba91" title="Documentation">📖</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/mrogin-technic"><img src="https://avatars.githubusercontent.com/u/20296380?v=4?s=100" width="100px;" alt="mrogin-technic"/><br /><sub><b>mrogin-technic</b></sub></a><br /><a href="#ideas-mrogin-technic" title="Ideas, Planning, & Feedback">🤔</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/Jibberchris"><img src="https://avatars.githubusercontent.com/u/121609026?v=4?s=100" width="100px;" alt="Chris Jibber"/><br /><sub><b>Chris Jibber</b></sub></a><br /><a href="#ideas-Jibberchris" title="Ideas, Planning, & Feedback">🤔</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/clostermannshof"><img src="https://avatars.githubusercontent.com/u/151548723?v=4?s=100" width="100px;" alt="Fabian"/><br /><sub><b>Fabian</b></sub></a><br /><a href="#ideas-clostermannshof" title="Ideas, Planning, & Feedback">🤔</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/tbarth64"><img src="https://avatars.githubusercontent.com/u/79904446?v=4?s=100" width="100px;" alt="tbarth64"/><br /><sub><b>tbarth64</b></sub></a><br /><a href="#ideas-tbarth64" title="Ideas, Planning, & Feedback">🤔</a> <a href="https://github.com/muhlba91/onyx-homeassistant-integration/issues?q=author%3Atbarth64" title="Bug reports">🐛</a></td>
      <td align="center" valign="top" width="14.28%"><a href="https://github.com/robertweitl"><img src="https://avatars.githubusercontent.com/u/121123263?v=4?s=100" width="100px;" alt="Robert Weitlaner"/><br /><sub><b>Robert Weitlaner</b></sub></a><br /><a href="https://github.com/muhlba91/onyx-homeassistant-integration/commits?author=robertweitl" title="Code">💻</a></td>
    </tr>
  </tbody>
</table>

<!-- markdownlint-restore -->
<!-- prettier-ignore-end -->

<!-- ALL-CONTRIBUTORS-LIST:END -->

This project follows the [all-contributors](https://github.com/all-contributors/all-contributors) specification. To add a contributor (requires a local Node installation), run:

```bash
npx all-contributors-cli add <username> <contribution-types>
```

## Supporting

If you enjoy the integration and want to support maintenance, feel free to buy a coffee.

<!-- sized badge: markdown image syntax cannot set width and height -->
<!-- markdownlint-disable-next-line MD033 -->
<a href="https://www.buymeacoffee.com/muhlba91" target="_blank"><img src="https://cdn.buymeacoffee.com/buttons/default-orange.png" alt="Buy Me A Coffee" height="75" width="300"></a>
