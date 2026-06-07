"""Fan speed parsing and formatting."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, order=True)
class FanSpeed:
    """A fan speed percentage normalized to an integer from 0 to 100."""

    percent: int

    def __post_init__(self) -> None:
        if not 0 <= self.percent <= 100:
            raise ValueError("fan speed must be between 0 and 100 percent")

    @classmethod
    def parse(cls, value: object) -> "FanSpeed":
        """Parse a decimal percentage or hexadecimal value such as `0x0a`."""

        if isinstance(value, cls):
            return value
        if isinstance(value, int):
            return cls(value)
        if not isinstance(value, str):
            raise TypeError("fan speed must be a string or integer")

        normalized = value.strip().lower()
        if not normalized:
            raise ValueError("fan speed cannot be empty")
        if normalized.startswith("0x"):
            return cls(int(normalized, 16))
        return cls(int(normalized, 10))

    @property
    def hex_value(self) -> str:
        """Return the IPMI raw command hex representation."""

        return f"0x{self.percent:02x}"

    def __str__(self) -> str:
        return f"{self.percent}%"

