# iDRAC Fan Controller

`idrac-fan-controller` is a Python service for managing Dell PowerEdge fan profiles through iDRAC/IPMI.

It was created as a Python rewrite inspired by the Bash project [`7Adrian/Dell_iDRAC_fan_controller_Docker_with_line_interpolation`](https://github.com/7Adrian/Dell_iDRAC_fan_controller_Docker_with_line_interpolation), keeping the same core idea of low-noise manual fan control with linearly interpolated fan speed near CPU temperature thresholds.

## Table Of Contents

1. [Features](#features)
2. [Requirements](#requirements)
3. [Supported Architectures](#supported-architectures)
4. [Configuration](#configuration)
5. [Docker Usage](#docker-usage)
6. [Publishing Docker Images](#publishing-docker-images)
7. [Local Development Usage](#local-development-usage)
8. [Parameters](#parameters)
9. [Troubleshooting](#troubleshooting)
10. [Development](#development)
11. [Safety](#safety)
12. [License](#license)

## Features

- Multi-host TOML configuration.
- Legacy single-host environment variable compatibility.
- Decimal and hexadecimal fan speed parsing.
- Linear fan speed interpolation between CPU temperature thresholds.
- Dry-run and apply modes.
- Bounded real-world tests with `--max-cycles`.
- Independent continuous scheduling per host, so a failing iDRAC does not block other hosts.
- Stateful control that sends IPMI commands only when the desired fan state changes.
- Graceful shutdown that restores Dell default dynamic fan control on `SIGINT`/`SIGTERM`.
- iDRAC password passed to `ipmitool` through the environment (`-E`), never on the command line.
- Optional third-party PCIe card cooling response override for Gen 13 and older.
- Unit-tested parser and control logic.

## Requirements

### Dell iDRAC/IPMI

This controller uses `ipmitool`, so the target Dell PowerEdge server must support the IPMI commands used for manual fan control.

For remote iDRAC access:

1. Log into the iDRAC web console.
2. Open iDRAC network settings.
3. Enable IPMI over LAN.
4. Test access from the machine running this controller:

```bash
ipmitool -I lanplus \
  -H <iDRAC IP address> \
  -U <iDRAC username> \
  -P <iDRAC password> \
  sdr elist all
```

For local mode, expose a host IPMI device such as `/dev/ipmi0` to the container.

## Supported Architectures

The Python application is architecture-independent. The Docker image is based on `python:3.11-slim-bookworm` and should work on architectures supported by that base image and Debian's `ipmitool` package, including:

- AMD64
- ARM64

## Configuration

For one or more hosts, use a TOML file. In Docker, mount it at:

```text
/config/config.toml
```

In development, start from:

```text
config.example.toml
```

Example:

```toml
[defaults]
idrac_username = "root"
fan_speed = 5
high_fan_speed = 40
cpu_temperature_threshold = 60
interpolation_temperature_threshold = 50
check_interval_seconds = 60

[[hosts]]
name = "rack-server-1"
idrac_host = "192.0.2.10"
idrac_password = "change-me"

[[hosts]]
name = "rack-server-2"
idrac_host = "192.0.2.11"
idrac_password = "change-me"
fan_speed = 8
high_fan_speed = 45
```

Config lookup order:

1. `--config <path>`
2. `IDRAC_CONFIG_FILE`
3. `/config/config.toml`
4. legacy single-host environment variables

## Docker Usage

Pull the published image:

```bash
docker pull ghcr.io/mrmx/idrac-fan-controller:latest
```

Or build it locally:

```bash
docker build -t idrac-fan-controller:latest .
```

### Configure with environment variables (recommended for Docker)

Every setting is configurable through environment variables, so a single host needs
no config file at all. Run one container per iDRAC host:

```bash
docker run -d \
  --name idrac-fan-r740xd \
  --restart=unless-stopped \
  --stop-timeout 30 \
  -e IDRAC_NAME=R740XD \
  -e IDRAC_HOST=10.0.90.171 \
  -e IDRAC_USERNAME=fan_controller \
  -e IDRAC_PASSWORD=change-me \
  -e FAN_SPEED=10 \
  -e HIGH_FAN_SPEED=32 \
  -e CPU_TEMPERATURE_THRESHOLD=80 \
  -e CPU_TEMPERATURE_THRESHOLD_FOR_FAN_SPEED_INTERPOLATION=50 \
  -e CHECK_INTERVAL=5 \
  -e MAX_FAN_SPEED_STEP=2 \
  -e SAFETY_HYSTERESIS=6 \
  ghcr.io/mrmx/idrac-fan-controller:latest \
  run --apply
```

`MAX_FAN_SPEED_STEP` and `SAFETY_HYSTERESIS` smooth fan transitions and are enabled
by default. See [Parameters](#parameters) for every variable.

`--stop-timeout 30` (or `stop_grace_period: 30s` in Compose) gives the graceful
shutdown time to restore Dell default dynamic fan control before Docker sends
`SIGKILL`.

#### Multiple hosts in one container

To manage several iDRAC hosts from a single container (one process, lower memory
than one container per host), define `IDRAC_HOST_1`, `IDRAC_HOST_2`, ... Every
plain, un-suffixed variable is a shared default; append `_<N>` to override a
setting for one host:

```bash
docker run -d --name idrac-fan-controller \
  --restart=unless-stopped --network host --stop-timeout 30 \
  -e IDRAC_USERNAME=fan_controller \
  -e FAN_SPEED=10 -e HIGH_FAN_SPEED=32 \
  -e CPU_TEMPERATURE_THRESHOLD=80 \
  -e CPU_TEMPERATURE_THRESHOLD_FOR_FAN_SPEED_INTERPOLATION=50 \
  -e CHECK_INTERVAL=5 -e MAX_FAN_SPEED_STEP=2 -e SAFETY_HYSTERESIS=6 \
  -e IDRAC_HOST_1=10.0.90.170 -e IDRAC_NAME_1=R720XD -e IDRAC_PASSWORD_1=change-me \
  -e IDRAC_HOST_2=10.0.90.171 -e IDRAC_NAME_2=R740XD -e IDRAC_PASSWORD_2=change-me \
  -e FAN_SPEED_2=8 \
  ghcr.io/mrmx/idrac-fan-controller:latest \
  run --apply
```

Each host is scheduled independently, so a failing iDRAC does not block the others.
If `IDRAC_NAME_<N>` is omitted, the host address is used as the name. The
`compose.example.yml` file shows this single-container, multi-host setup as Compose.

### Configure with a TOML file (multi-host)

Validate configuration:

```bash
docker run --rm \
  -v ./config.toml:/config/config.toml:ro \
  ghcr.io/mrmx/idrac-fan-controller:latest \
  validate-config --config /config/config.toml
```

Run one dry-run pass:

```bash
docker run --rm \
  -v ./config.toml:/config/config.toml:ro \
  ghcr.io/mrmx/idrac-fan-controller:latest \
  run-once --config /config/config.toml
```

Run continuously and apply selected fan profiles:

```bash
docker run -d \
  --name idrac-fan-controller \
  --restart=unless-stopped \
  -v ./config.toml:/config/config.toml:ro \
  ghcr.io/mrmx/idrac-fan-controller:latest \
  run --config /config/config.toml --apply
```

Run with local host IPMI:

```bash
docker run -d \
  --name idrac-fan-controller \
  --restart=unless-stopped \
  --device=/dev/ipmi0:/dev/ipmi0:rw \
  -v ./config.toml:/config/config.toml:ro \
  ghcr.io/mrmx/idrac-fan-controller:latest \
  run --config /config/config.toml --apply
```

Use Docker Compose (one container managing both hosts via environment variables):

```bash
docker compose -f compose.example.yml up -d
```

## Publishing Docker Images

The repository includes a GitHub Actions workflow at `.github/workflows/docker.yml`.

It builds multi-architecture images for:

- `linux/amd64`
- `linux/arm64`

The workflow:

- builds images on pull requests without publishing them
- publishes to GitHub Container Registry on pushes to `main` or `master`
- publishes semver tags when pushing tags like `v0.1.0`
- publishes `latest` from the repository default branch

Published images use this GitHub Container Registry repository:

```text
ghcr.io/mrmx/idrac-fan-controller
```

Example release flow:

```bash
git tag v0.1.0
git push origin v0.1.0
```

After the workflow finishes, pull the image with:

```bash
docker pull ghcr.io/mrmx/idrac-fan-controller:0.1.0
```

## Local Development Usage

Validate configuration:

```bash
PYTHONPATH=src python3 -m idrac_fan_controller validate-config --config config.example.toml
```

Validate one host:

```bash
PYTHONPATH=src python3 -m idrac_fan_controller validate-config --config config.example.toml --host rack-server-1
```

Run one controller pass without applying fan changes:

```bash
PYTHONPATH=src python3 -m idrac_fan_controller run-once --config config.toml
```

Run one controller pass and apply the selected profile:

```bash
PYTHONPATH=src python3 -m idrac_fan_controller run-once --config config.toml --apply
```

Run continuously and apply selected profiles:

```bash
PYTHONPATH=src python3 -m idrac_fan_controller run --config config.toml --apply
```

For controlled tests, stop after a fixed number of cycles per host:

```bash
PYTHONPATH=src python3 -m idrac_fan_controller run --config config.toml --apply --max-cycles 2
```

## Parameters

### Parameters

Every setting can be provided as a TOML key (multi-host file) or as an environment
variable (single host, ideal for Docker). The two forms are equivalent.

| TOML key | Env var | Default | Description |
| --- | --- | --- | --- |
| `name` | `IDRAC_NAME` | `default` | Unique host name used in console output. |
| `idrac_host` | `IDRAC_HOST` | `local` | `local` or a remote iDRAC host/IP address. |
| `idrac_username` | `IDRAC_USERNAME` | `root` | iDRAC username for remote mode. |
| `idrac_password` | `IDRAC_PASSWORD` | `calvin` | iDRAC password for remote mode. Passed to `ipmitool` via the environment (`-E`), never on the command line. |
| `fan_speed` | `FAN_SPEED` | `5` | Base fan speed, decimal percent or hex string such as `"0x0a"`. |
| `high_fan_speed` | `HIGH_FAN_SPEED` | `40` | Upper fan speed used by interpolation. |
| `cpu_temperature_threshold` | `CPU_TEMPERATURE_THRESHOLD` | `60` | Safety threshold where Dell default dynamic fan control is selected. |
| `interpolation_temperature_threshold` | `CPU_TEMPERATURE_THRESHOLD_FOR_FAN_SPEED_INTERPOLATION` | `50` | Lower temperature where interpolation begins. |
| `check_interval_seconds` | `CHECK_INTERVAL` | `60` | Seconds between checks for each host. |
| `max_fan_speed_step` | `MAX_FAN_SPEED_STEP` | `5` | Maximum fan speed change (percent) applied per cycle, so spin-up/spin-down is gradual. `0` disables the limit. |
| `safety_hysteresis` | `SAFETY_HYSTERESIS` | `5` | Degrees the temperature must drop below `cpu_temperature_threshold` before leaving Dell default, so fans do not oscillate in and out of Dell's auto mode at the boundary. `0` disables hysteresis. |
| `disable_third_party_pcie_cooling_response` | `DISABLE_THIRD_PARTY_PCIE_CARD_DELL_DEFAULT_COOLING_RESPONSE` | `false` | Disable the Dell default cooling response to third-party PCIe cards (Gen 13 and older). Sent once on startup. |
| `keep_third_party_pcie_cooling_response_state_on_exit` | `KEEP_THIRD_PARTY_PCIE_CARD_COOLING_RESPONSE_STATE_ON_EXIT` | `false` | Keep the disabled PCIe cooling response on shutdown instead of restoring it. |

### Interpolation Example

With:

- `fan_speed = 10`
- `high_fan_speed = 50`
- `interpolation_temperature_threshold = 30`
- `cpu_temperature_threshold = 70`

| CPU temperature | Selected profile |
| --- | --- |
| `15 C` | Static `10%` |
| `30 C` | Static `10%` |
| `35 C` | Interpolated `15%` |
| `50 C` | Interpolated `30%` |
| `69 C` | Interpolated `49%` |
| `70 C` | Dell default dynamic fan control |
| `80 C` | Dell default dynamic fan control |

When using interpolation, a shorter `check_interval_seconds` such as `3` to `10` can avoid abrupt temperature overshoot.

## Troubleshooting

### `Unable to establish IPMI v2 / RMCP+ session`

Check:

- IPMI over LAN is enabled in iDRAC.
- The iDRAC host/IP is reachable from the controller.
- The username/password are correct.
- The iDRAC user has IPMI privileges.
- Firewall rules allow UDP 623.

### Server Frequently Switches To Dell Default

Check:

- CPU temperatures are close to or above `cpu_temperature_threshold`.
- `fan_speed` may be too low for the server load.
- `high_fan_speed` may need to be higher.
- `interpolation_temperature_threshold` may need to start earlier.
- The CPU heatsink or thermal paste may need maintenance.

### Local Mode Cannot Open IPMI Device

Check that the container has the host IPMI device mounted:

```bash
--device=/dev/ipmi0:/dev/ipmi0:rw
```

## Development

Run tests:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests
```

Compile modules:

```bash
PYTHONPATH=src python3 -m compileall -q src tests
```

## Safety

The test suite does not run live fan-control commands.

Use dry-run mode before applying fan changes:

```bash
PYTHONPATH=src python3 -m idrac_fan_controller run-once --config config.toml
```

When run continuously with `--apply`, the controller installs `SIGINT`/`SIGTERM`
handlers and, on shutdown, restores Dell default dynamic fan control on every host
left under manual control (and re-enables the third-party PCIe cooling response
unless `keep_third_party_pcie_cooling_response_state_on_exit` is set). This means a
`docker stop`, `Ctrl-C`, or `systemctl stop` hands cooling back to the iDRAC instead
of leaving fans pinned at a low manual speed. A `SIGKILL` (`kill -9`) bypasses this,
so prefer a graceful stop.

The iDRAC password is passed to `ipmitool` through the `IPMI_PASSWORD` environment
variable (`-E`), so it does not appear in the host process listing (`ps`).

Keep real `config.toml`, `.env`, and other credential-bearing files out of Git. `config.example.toml` is the publishable example.

## License

Released under the [MIT License](LICENSE).

This project is an independent Python reimplementation inspired by the Bash project
[`7Adrian/Dell_iDRAC_fan_controller_Docker_with_line_interpolation`](https://github.com/7Adrian/Dell_iDRAC_fan_controller_Docker_with_line_interpolation)
(itself derived from tigerblue77's original work). No source code was copied; only the
underlying idea of low-noise fan control with linear interpolation is shared. Credit to
the original authors for the concept.
