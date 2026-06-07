"""One-shot controller execution."""

from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from time import monotonic, sleep

from .config import ControllerConfig
from .control import FanDecision, FanProfile, decide_fan_profile
from .ipmi import CommandResult, IpmiClient
from .sensors import ServerIdentity, TemperatureSnapshot, parse_fru_identity, parse_temperature_sdr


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


def _apply_decision(client: IpmiClient, decision: FanDecision) -> CommandResult:
    if decision.profile is FanProfile.DELL_DEFAULT:
        return client.apply_dell_default_dynamic_fan_control()
    if decision.fan_speed is None:
        raise ValueError("manual fan profiles require a fan speed")

    manual_result = client.enable_manual_fan_control()
    if not manual_result.ok:
        return manual_result
    return client.set_fan_speed(decision.fan_speed)


def run_host_once(
    config: ControllerConfig,
    *,
    apply: bool = False,
    ipmi_timeout_seconds: int = 30,
) -> HostRunResult:
    """Read one host, decide the fan profile, and optionally apply it."""

    client = IpmiClient(config, timeout_seconds=ipmi_timeout_seconds)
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
    decision = decide_fan_profile(list(temperatures.cpu_temperatures), config)

    if apply:
        apply_result = _apply_decision(client, decision)
        if not apply_result.ok:
            return HostRunResult(
                host_name=config.name,
                success=False,
                applied=False,
                identity=identity,
                temperatures=temperatures,
                decision=decision,
                error=_error_from_result(apply_result),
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


def run_hosts_continuously(
    configs: tuple[ControllerConfig, ...],
    *,
    apply: bool = False,
    ipmi_timeout_seconds: int = 30,
    max_cycles: int | None = None,
):
    """Yield host results from an independent per-host scheduler."""

    next_run_at = {config.name: 0.0 for config in configs}
    completed_cycles = {config.name: 0 for config in configs}
    in_flight: dict[str, Future[HostRunResult]] = {}

    with ThreadPoolExecutor(max_workers=len(configs)) as executor:
        while True:
            now = monotonic()

            for config in configs:
                if config.name in in_flight:
                    continue
                if max_cycles is not None and completed_cycles[config.name] >= max_cycles:
                    continue
                if now >= next_run_at[config.name]:
                    in_flight[config.name] = executor.submit(
                        run_host_once,
                        config,
                        apply=apply,
                        ipmi_timeout_seconds=ipmi_timeout_seconds,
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
                matching_config = next(config for config in configs if config.name == host_name)
                next_run_at[host_name] = monotonic() + matching_config.check_interval_seconds
                yield result
