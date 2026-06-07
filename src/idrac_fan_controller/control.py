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


def decide_fan_profile(cpu_temperatures: list[int], config: ControllerConfig) -> FanDecision:
    """Decide the safest fan profile for the current CPU temperatures."""

    if not cpu_temperatures:
        return FanDecision(
            FanProfile.DELL_DEFAULT,
            None,
            "No CPU temperature sensors were parsed.",
        )

    highest_cpu_temperature = max(cpu_temperatures)
    if highest_cpu_temperature >= config.cpu_temperature_threshold:
        return FanDecision(
            FanProfile.DELL_DEFAULT,
            None,
            "CPU temperature reached the safety threshold.",
        )

    if (
        config.interpolation_enabled
        and highest_cpu_temperature > config.interpolation_temperature_threshold
    ):
        fan_speed = interpolate_fan_speed(
            config.fan_speed,
            config.high_fan_speed,
            highest_cpu_temperature,
            config.interpolation_temperature_threshold,
            config.cpu_temperature_threshold,
        )
        return FanDecision(
            FanProfile.INTERPOLATED,
            fan_speed,
            "CPU temperature is inside the interpolation range.",
        )

    return FanDecision(
        FanProfile.STATIC,
        config.fan_speed,
        "CPU temperature is below the interpolation range.",
    )

