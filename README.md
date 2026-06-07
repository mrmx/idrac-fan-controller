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

Use Docker Compose:

```bash
docker compose -f compose.example.yml up -d idrac-fan-controller
```

Use the local IPMI compose profile:

```bash
docker compose -f compose.example.yml --profile local-ipmi up -d idrac-fan-controller-local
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

### TOML Parameters

| TOML key | Legacy env var | Default | Description |
| --- | --- | --- | --- |
| `name` | `IDRAC_NAME` | `default` | Unique host name used in console output. |
| `idrac_host` | `IDRAC_HOST` | `local` | `local` or a remote iDRAC host/IP address. |
| `idrac_username` | `IDRAC_USERNAME` | `root` | iDRAC username for remote mode. |
| `idrac_password` | `IDRAC_PASSWORD` | `calvin` | iDRAC password for remote mode. |
| `fan_speed` | `FAN_SPEED` | `5` | Base fan speed, decimal percent or hex string such as `"0x0a"`. |
| `high_fan_speed` | `HIGH_FAN_SPEED` | `40` | Upper fan speed used by interpolation. |
| `cpu_temperature_threshold` | `CPU_TEMPERATURE_THRESHOLD` | `60` | Safety threshold where Dell default dynamic fan control is selected. |
| `interpolation_temperature_threshold` | `CPU_TEMPERATURE_THRESHOLD_FOR_FAN_SPEED_INTERPOLATION` | `50` | Lower temperature where interpolation begins. |
| `check_interval_seconds` | `CHECK_INTERVAL` | `60` | Seconds between checks for each host. |
| `disable_third_party_pcie_cooling_response` | `DISABLE_THIRD_PARTY_PCIE_CARD_DELL_DEFAULT_COOLING_RESPONSE` | `false` | Planned compatibility option for older Dell generations. |
| `keep_third_party_pcie_cooling_response_state_on_exit` | `KEEP_THIRD_PARTY_PCIE_CARD_COOLING_RESPONSE_STATE_ON_EXIT` | `false` | Planned exit behavior option for older Dell generations. |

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

Keep real `config.toml`, `.env`, and other credential-bearing files out of Git. `config.example.toml` is the publishable example.

## License

License metadata is currently set in `pyproject.toml`. Review the final license before publishing the repository.
