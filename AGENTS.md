# AGENTS.md

## Project Goal

Build and maintain an independent, testable Python controller for Dell PowerEdge iDRAC/IPMI fan management.

All repository-generated documentation, comments, code identifiers, commit messages, and user-facing application text should be written in English unless the user explicitly asks otherwise.

## Current Workspace State

- This workspace contains the standalone Python project.
- The current root contains helper launchers (`claude.sh`, `codex.sh`), this `AGENTS.md`, and the Python package/test skeleton.
- This root is not currently initialized as a Git repository.

Current Python files:

- `pyproject.toml`: setuptools project metadata and console script entry point.
- `README.md`: public project documentation, including original-project attribution, Docker usage, parameters, troubleshooting, and development commands.
- `Dockerfile`: Python 3.11 slim runtime with `ipmitool`.
- `.dockerignore`: excludes secrets, build output, Git metadata, and Python caches from Docker builds.
- `compose.example.yml`: publishable Docker Compose examples for LAN and local IPMI usage.
- `.github/workflows/test.yml`: Python unit test and compile workflow.
- `.github/workflows/docker.yml`: multi-architecture Docker build and GHCR publish workflow.
- `config.example.toml`: example multi-host configuration file.
- `src/idrac_fan_controller/fan_speed.py`: fan speed parsing and IPMI hex formatting.
- `src/idrac_fan_controller/interpolation.py`: pure linear interpolation.
- `src/idrac_fan_controller/config.py`: environment parsing, TOML loading, multi-host config, and validation.
- `src/idrac_fan_controller/control.py`: pure fan profile decision logic.
- `src/idrac_fan_controller/ipmi.py`: initial `ipmitool` command builder and runner wrapper.
- `src/idrac_fan_controller/sensors.py`: parsers for FRU identity and temperature SDR output.
- `src/idrac_fan_controller/runner.py`: one-shot host execution and console formatting.
- `src/idrac_fan_controller/cli.py`: minimal CLI with `validate-config` and `version`.
- `tests/`: stdlib `unittest` coverage for the pure modules.

## Existing Behavior To Preserve

- Keep README attribution to the original Bash inspiration:
  `https://github.com/7Adrian/Dell_iDRAC_fan_controller_Docker_with_line_interpolation`
- Support local IPMI mode through `/dev/ipmi0`, `/dev/ipmi/0`, or `/dev/ipmidev/0`.
- Support LAN IPMI mode through `ipmitool -I lanplus -H <host> -U <user> -P <password>`.
- Read configuration from environment variables:
  - `IDRAC_HOST`
  - `IDRAC_USERNAME`
  - `IDRAC_PASSWORD`
  - `FAN_SPEED`
  - `HIGH_FAN_SPEED`
  - `CPU_TEMPERATURE_THRESHOLD`
  - `CPU_TEMPERATURE_THRESHOLD_FOR_FAN_SPEED_INTERPOLATION`
  - `CHECK_INTERVAL`
  - `DISABLE_THIRD_PARTY_PCIE_CARD_DELL_DEFAULT_COOLING_RESPONSE`
  - `KEEP_THIRD_PARTY_PCIE_CARD_COOLING_RESPONSE_STATE_ON_EXIT`
- Accept fan speeds as decimal percentages or hexadecimal values.
- Detect Dell server manufacturer/model through `ipmitool fru`.
- Use different CPU temperature indexes for Dell PowerEdge Gen 14 or newer.
- Apply Dell default dynamic fan control when CPU temperature exceeds the safety threshold.
- Apply static user fan control below the interpolation lower threshold.
- Apply interpolated fan speed between lower and upper CPU thresholds.
- Optionally disable the Dell third-party PCIe card cooling response on Gen 13 or older systems.
- Restore Dell default fan control on shutdown for safety.

## Known Legacy Issues And Risks

- The Bash code shells out repeatedly (`ipmitool`, `grep`, `awk`, `printf`, `date`) in the hot loop.
- `calculate_interpolated_fan_speed` uses Bash `return` but callers assign it with `$(...)`; this captures stdout, not the return status, so interpolation can produce an empty fan speed.
- The interpolation arithmetic performs integer division too early:
  `((highest - lower) / (upper - lower))` becomes `0` for most intermediate values.
- The script compares `FAN_SPEED` numerically before fully normalizing hexadecimal input against `HIGH_FAN_SPEED`.
- Strict Bash mode is disabled due compatibility problems, so unset variables and failed commands can continue silently.
- Temperature parsing depends on fragile text patterns such as `grep "3\."`, `grep -Po '\d{2}'`, and positional `awk` indexes.
- Credentials are interpolated into command arguments, which may expose secrets through process listings.
- `set_fans_speed` enables manual mode and sends speed commands on every loop even when the desired state is already active.
- PCIe cooling response commands are sent every loop instead of only when state changes.
- `graceful_exit` may run Gen 13-only PCIe cooling commands even on newer systems.
- Sensor absence handling is based on empty string checks and does not distinguish missing sensors from parse failures.
- The Docker image uses `ubuntu:latest`, broad file permissions (`0777`), and unpinned package installs.
- There is no automated test suite or mock IPMI fixture coverage.

## Recommended Port Direction

Use a language and structure that make the controller testable without live iDRAC hardware. Python is the conservative default unless the user chooses another stack, because it fits a small daemon/CLI, has strong standard-library support, and can wrap `ipmitool` cleanly.

Suggested architecture:

- `config`: TOML/env parsing, per-host defaults, validation, and typed fan-speed normalization.
- `ipmi`: command runner abstraction with local/LAN modes and explicit command result objects.
- `sensors`: parser for `ipmitool` temperature and FRU output, backed by fixture tests.
- `control`: pure fan profile decision logic.
- `interpolation`: pure linear interpolation with boundary tests.
- `daemon`: monitor loop, signal handling, state transitions, and logging.
- `container`: Dockerfile, entrypoint, health check, and runtime examples.

Keep all hardware-facing code behind interfaces so tests can run with captured `ipmitool` output.

## Implementation Priorities

1. Create the new project skeleton and package/test tooling.
2. Convert environment configuration into typed validated settings.
3. Implement fan-speed normalization and interpolation as pure tested functions.
4. Add fixture-based parsers for FRU and temperature SDR output.
5. Implement an IPMI runner abstraction without changing live fan state in tests.
6. Implement stateful fan-control decisions that avoid sending duplicate commands.
7. Add graceful shutdown behavior that always attempts Dell default dynamic fan control.
8. Replace the Docker image with a pinned, minimal runtime image.
9. Update README and compose examples after behavior is implemented.

## Safety Rules

- Do not run real fan-control `ipmitool raw` commands unless the user explicitly asks and confirms the target environment.
- Do not commit credentials, `.env` files with real secrets, hostnames, or IPMI passwords.
- Prefer fixture-driven tests over testing against live hardware.
- If a behavior is unclear, preserve documented user-facing behavior over incidental legacy behavior.
- Fan safety takes precedence over noise reduction. On parse failures, IPMI failures, or unknown unsafe states, prefer Dell default dynamic fan control.

## Expected Developer Workflow

- Add focused tests alongside each pure behavior module before wiring the daemon loop.
- Run available tests/checks before handing work back:
  - `PYTHONPATH=src python3 -m unittest discover -s tests`
  - `PYTHONPATH=src python3 -m compileall -q src tests`
- Docker publishing workflow:
  - Pull requests build the image but do not push it.
  - Pushes to `main`/`master` publish branch and `latest` tags to GHCR.
  - Tags like `v0.1.0` publish semver tags.
  - Published image repository is `ghcr.io/mrmx/idrac-fan-controller`.
- Validate normalized configuration with:
  - `PYTHONPATH=src python3 -m idrac_fan_controller validate-config`
  - `PYTHONPATH=src python3 -m idrac_fan_controller validate-config --config config.example.toml`
- Run one pass without applying fan changes:
  - `PYTHONPATH=src python3 -m idrac_fan_controller run-once --config config.toml`
- Run one pass and apply fan changes only after the target has been confirmed:
  - `PYTHONPATH=src python3 -m idrac_fan_controller run-once --config config.toml --apply`
- Run continuously after the target has been confirmed:
  - `PYTHONPATH=src python3 -m idrac_fan_controller run --config config.toml --apply`
  - Use `--max-cycles <n>` for bounded real-world tests.
- Document commands in README once the stack exists.

## Open Decisions

- Final project license before publishing.
- Multi-architecture image publishing strategy.
- Logging format: human table output parity, structured logs, or both.
- Whether to keep `ipmitool` as the backend or add a native IPMI implementation later.
- Whether to add a production health check that verifies each configured host instead of only validating configuration.
