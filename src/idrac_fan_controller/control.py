"""Fan profile decision logic."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from .config import ControllerConfig
from .fan_speed import FanSpeed
from .interpolation import interpolate_fan_speed


class FanProfile(str, Enum):
    """Fan profile selected by the controller."""

    DELL_DEFAULT = "dell_default"
    STATIC = "static"
    INTERPOLATED = "interpolated"


@dataclass(frozen=True)
class FanDecision:
    """A controller decision for one sensor snapshot."""

    profile: FanProfile
    fan_speed: FanSpeed | None
    reason: str


def limit_fan_speed_step(
    target: FanSpeed,
    previous: FanSpeed | None,
    max_step: int,
) -> FanSpeed:
    """Clamp the change from ``previous`` to ``target`` to at most ``max_step`` percent.

    With ``max_step <= 0`` or no previous speed, the target is returned unchanged.
    This eases fan spin-up and spin-down across cycles instead of jumping, which
    is what makes the audible behavior smooth.
    """

    if previous is None or max_step <= 0:
        return target

    delta = target.percent - previous.percent
    if delta > max_step:
        return FanSpeed(previous.percent + max_step)
    if delta < -max_step:
        return FanSpeed(previous.percent - max_step)
    return target


def decide_fan_profile(
    cpu_temperatures: list[int],
    config: ControllerConfig,
    *,
    previous_profile: FanProfile | None = None,
    previous_fan_speed: FanSpeed | None = None,
) -> FanDecision:
    """Decide the safest fan profile for the current CPU temperatures.

    ``previous_profile`` / ``previous_fan_speed`` carry the last applied state so
    the decision can apply hysteresis around the safety threshold and limit the
    per-cycle fan speed change. They default to ``None`` (stateless), preserving
    the original behavior for one-shot runs and tests.
    """

    if not cpu_temperatures:
        return FanDecision(
            FanProfile.DELL_DEFAULT,
            None,
            "No CPU temperature sensors were parsed.",
        )

    highest_cpu_temperature = max(cpu_temperatures)

    # Safety threshold, with optional hysteresis: once Dell default dynamic fan
    # control has taken over, stay there until the temperature drops a margin
    # below the threshold, so the fans don't oscillate in and out of Dell's
    # aggressive auto mode at the boundary.
    in_dell_default = previous_profile is FanProfile.DELL_DEFAULT
    release_threshold = config.cpu_temperature_threshold - config.safety_hysteresis
    if highest_cpu_temperature >= config.cpu_temperature_threshold or (
        in_dell_default and highest_cpu_temperature >= release_threshold
    ):
        return FanDecision(
            FanProfile.DELL_DEFAULT,
            None,
            "CPU temperature reached the safety threshold.",
        )

    if (
        config.interpolation_enabled
        and highest_cpu_temperature > config.interpolation_temperature_threshold
    ):
        target = interpolate_fan_speed(
            config.fan_speed,
            config.high_fan_speed,
            highest_cpu_temperature,
            config.interpolation_temperature_threshold,
            config.cpu_temperature_threshold,
        )
        profile = FanProfile.INTERPOLATED
        reason = "CPU temperature is inside the interpolation range."
    else:
        target = config.fan_speed
        profile = FanProfile.STATIC
        reason = "CPU temperature is below the interpolation range."

    # When re-taking manual control from Dell default we have no prior manual
    # speed; ease down from the top manual speed so fans ramp down smoothly
    # instead of dropping straight to the static floor.
    slew_from = previous_fan_speed
    if slew_from is None and in_dell_default:
        slew_from = config.high_fan_speed

    fan_speed = limit_fan_speed_step(target, slew_from, config.max_fan_speed_step)
    return FanDecision(profile, fan_speed, reason)

