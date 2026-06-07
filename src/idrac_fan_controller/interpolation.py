"""Pure fan speed interpolation helpers."""

from __future__ import annotations

from .fan_speed import FanSpeed


def interpolate_fan_speed(
    low_speed: FanSpeed,
    high_speed: FanSpeed,
    current_temperature: int,
    lower_temperature: int,
    upper_temperature: int,
) -> FanSpeed:
    """Linearly interpolate fan speed between two temperature thresholds.

    The result uses integer floor division to keep IPMI fan speed values stable
    and predictable.
    """

    if upper_temperature <= lower_temperature:
        raise ValueError("upper temperature must be greater than lower temperature")
    if high_speed.percent < low_speed.percent:
        raise ValueError("high fan speed must be greater than or equal to low fan speed")

    if current_temperature <= lower_temperature:
        return low_speed
    if current_temperature >= upper_temperature:
        return high_speed

    temperature_offset = current_temperature - lower_temperature
    temperature_range = upper_temperature - lower_temperature
    speed_range = high_speed.percent - low_speed.percent
    return FanSpeed(low_speed.percent + (speed_range * temperature_offset) // temperature_range)

