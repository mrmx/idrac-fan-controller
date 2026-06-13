"""One-shot and continuous controller execution."""

from __future__ import annotations

import signal
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import dataclass
from datetime import datetime
from time import monotonic, sleep
from typing import Callable

from .config import ControllerConfig
from .control import FanDecision, FanProfile, decide_fan_profile
from .fan_speed import FanSpeed
from .ipmi import CommandResult, IpmiClient
from .sensors import ServerIdentity, TemperatureSnapshot, parse_fru_identity, parse_temperature_sdr


@dataclass
class HostState:
    """Mutable record of the last fan state applied to one host.

    Lets the continuous runner send only the IPMI commands needed to reach the
    desired state instead of re-asserting manual mode and fan speed every cycle,
    and lets shutdown restore a known-safe state.
    """

    profile: FanProfile | None = None
    fan_speed: FanSpeed | None = None
    manual_mode: bool = False
    pcie_cooling_disabled: bool = False


@dataclass(frozen=True)
class HostRunResult:
    """Result of one controller pass for one host."""

    host_name: str
    success: bool
    applied: bool
    identity: ServerIdentity | None
    temperatures: TemperatureSnapshot | None
    decision: FanDecision | None
    error: str | None


def _error_from_result(result: CommandResult) -> str:
    message = result.stderr.strip() or result.stdout.strip() or "unknown IPMI error"
    return message.splitlines()[-1]


def _apply_decision(
    client: IpmiClient,
    decision: FanDecision,
    config: ControllerConfig,
    state: HostState,
) -> CommandResult | None:
    """Apply a decision, sending only the IPMI commands needed to reach it.

    Returns the first failing ``CommandResult``, or ``None`` when every required
    command succeeded — including the case where the host is already in the
    desired state and nothing needed to be sent.
    """

    # Third-party PCIe cooling response is a one-time startup override
    # (Gen 13 and older). Send it once, before any fan command.
    if config.disable_third_party_pcie_cooling_response and not state.pcie_cooling_disabled:
        pcie_result = client.set_third_party_pcie_cooling_response(disabled=True)
        if not pcie_result.ok:
            return pcie_result
        state.pcie_cooling_disabled = True

    if decision.profile is FanProfile.DELL_DEFAULT:
        if state.profile is not FanProfile.DELL_DEFAULT:
            result = client.apply_dell_default_dynamic_fan_control()
            if not result.ok:
                return result
            state.manual_mode = False
            state.fan_speed = None
            state.profile = FanProfile.DELL_DEFAULT
        return None

    if decision.fan_speed is None:
        raise ValueError("manual fan profiles require a fan speed")

    if not state.manual_mode:
        manual_result = client.enable_manual_fan_control()
        if not manual_result.ok:
            return manual_result
        state.manual_mode = True

    if state.fan_speed != decision.fan_speed:
        speed_result = client.set_fan_speed(decision.fan_speed)
        if not speed_result.ok:
            return speed_result
        state.fan_speed = decision.fan_speed

    state.profile = decision.profile
    return None


def run_host_once(
    config: ControllerConfig,
    *,
    apply: bool = False,
    ipmi_timeout_seconds: int = 30,
    state: HostState | None = None,
) -> HostRunResult:
    """Read one host, decide the fan profile, and optionally apply it.

    When ``state`` is omitted a fresh state is used, so every required command is
    sent. The continuous runner passes a persistent per-host state to skip
    redundant commands and to track what must be restored on shutdown.
    """

    client = IpmiClient(config, timeout_seconds=ipmi_timeout_seconds)
    host_state = state if state is not None else HostState()
    identity: ServerIdentity | None = None

    fru_result = client.fru()
    if fru_result.stdout:
        identity = parse_fru_identity(fru_result.stdout)

    temperature_result = client.temperature_sdr()
    if not temperature_result.ok:
        return HostRunResult(
            host_name=config.name,
            success=False,
            applied=False,
            identity=identity,
            temperatures=None,
            decision=None,
            error=_error_from_result(temperature_result),
        )

    temperatures = parse_temperature_sdr(temperature_result.stdout)
    decision = decide_fan_profile(
        list(temperatures.cpu_temperatures),
        config,
        previous_profile=host_state.profile,
        previous_fan_speed=host_state.fan_speed,
    )

    if apply:
        failure = _apply_decision(client, decision, config, host_state)
        if failure is not None:
            return HostRunResult(
                host_name=config.name,
                success=False,
                applied=False,
                identity=identity,
                temperatures=temperatures,
                decision=decision,
                error=_error_from_result(failure),
            )

    return HostRunResult(
        host_name=config.name,
        success=True,
        applied=apply,
        identity=identity,
        temperatures=temperatures,
        decision=decision,
        error=None,
    )


def format_host_run_result(result: HostRunResult) -> str:
    """Render a concise console line for one host run."""

    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if not result.success:
        return f"{timestamp} [{result.host_name}] ERROR {result.error}"

    assert result.temperatures is not None
    assert result.decision is not None

    model = "-"
    if result.identity and result.identity.model:
        model = result.identity.model

    fan_speed = "-"
    if result.decision.fan_speed is not None:
        fan_speed = str(result.decision.fan_speed)

    action = "applied" if result.applied else "dry-run"
    return (
        f"{timestamp} [{result.host_name}] model={model} "
        f"cpu={list(result.temperatures.cpu_temperatures)} "
        f"inlet={result.temperatures.inlet_temperature} "
        f"exhaust={result.temperatures.exhaust_temperature} "
        f"profile={result.decision.profile.value} fan_speed={fan_speed} "
        f"action={action} reason=\"{result.decision.reason}\""
    )


def _install_termination_handlers() -> Callable[[], None]:
    """Make SIGINT/SIGTERM raise ``KeyboardInterrupt`` so shutdown cleanup runs.

    Returns a callable that restores the previous handlers. It is a no-op off the
    main thread, where signal handlers cannot be installed.
    """

    def handler(signum, frame):  # noqa: ANN001 - signal handler signature
        raise KeyboardInterrupt

    previous: dict[int, object] = {}
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            previous[sig] = signal.signal(sig, handler)
        except (ValueError, OSError):
            pass

    def restore() -> None:
        for sig, prev in previous.items():
            try:
                signal.signal(sig, prev)  # type: ignore[arg-type]
            except (ValueError, OSError):
                pass

    return restore


def _restore_safe_state(
    configs: tuple[ControllerConfig, ...],
    states: dict[str, HostState],
    ipmi_timeout_seconds: int,
) -> list[str]:
    """Best-effort: return every touched host to Dell default dynamic fan control.

    Fan safety takes precedence over noise reduction: on shutdown we hand cooling
    back to the iDRAC so a stopped controller cannot leave fans pinned low while
    temperatures rise. Returns the names of hosts that were restored.
    """

    restored: list[str] = []
    for config in configs:
        state = states[config.name]
        needs_fan_restore = state.manual_mode
        needs_pcie_restore = (
            state.pcie_cooling_disabled
            and not config.keep_third_party_pcie_cooling_response_state_on_exit
        )
        if not (needs_fan_restore or needs_pcie_restore):
            continue

        client = IpmiClient(config, timeout_seconds=ipmi_timeout_seconds)
        if needs_fan_restore:
            client.apply_dell_default_dynamic_fan_control()
            state.manual_mode = False
            state.profile = FanProfile.DELL_DEFAULT
            state.fan_speed = None
        if needs_pcie_restore:
            client.set_third_party_pcie_cooling_response(disabled=False)
            state.pcie_cooling_disabled = False
        restored.append(config.name)
    return restored


def run_hosts_continuously(
    configs: tuple[ControllerConfig, ...],
    *,
    apply: bool = False,
    ipmi_timeout_seconds: int = 30,
    max_cycles: int | None = None,
):
    """Yield host results from an independent per-host scheduler.

    When applying, SIGINT/SIGTERM trigger a graceful shutdown that restores Dell
    default dynamic fan control on every host left under manual control.
    """

    states = {config.name: HostState() for config in configs}
    next_run_at = {config.name: 0.0 for config in configs}
    completed_cycles = {config.name: 0 for config in configs}
    in_flight: dict[str, Future[HostRunResult]] = {}

    restore_handlers = _install_termination_handlers() if apply else (lambda: None)
    try:
        with ThreadPoolExecutor(max_workers=len(configs)) as executor:
            try:
                while True:
                    now = monotonic()

                    for config in configs:
                        if config.name in in_flight:
                            continue
                        if (
                            max_cycles is not None
                            and completed_cycles[config.name] >= max_cycles
                        ):
                            continue
                        if now >= next_run_at[config.name]:
                            in_flight[config.name] = executor.submit(
                                run_host_once,
                                config,
                                apply=apply,
                                ipmi_timeout_seconds=ipmi_timeout_seconds,
                                state=states[config.name],
                            )

                    if not in_flight:
                        if max_cycles is not None and all(
                            completed_cycles[config.name] >= max_cycles for config in configs
                        ):
                            return
                        sleep(0.2)
                        continue

                    finished_names = [
                        host_name for host_name, future in in_flight.items() if future.done()
                    ]
                    if not finished_names:
                        sleep(0.2)
                        continue

                    for host_name in finished_names:
                        future = in_flight.pop(host_name)
                        result = future.result()
                        completed_cycles[host_name] += 1
                        matching_config = next(
                            config for config in configs if config.name == host_name
                        )
                        next_run_at[host_name] = (
                            monotonic() + matching_config.check_interval_seconds
                        )
                        yield result
            finally:
                # Let any in-flight reads/applies settle so their state mutations
                # are visible before we decide what to restore, then hand cooling
                # back to the iDRAC.
                if in_flight:
                    wait(list(in_flight.values()), timeout=ipmi_timeout_seconds + 1)
                if apply:
                    _restore_safe_state(configs, states, ipmi_timeout_seconds)
    finally:
        restore_handlers()
