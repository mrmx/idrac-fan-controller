"""Parsers for iDRAC/IPMI sensor output."""

from __future__ import annotations

from dataclasses import dataclass
import re


TEMPERATURE_RE = re.compile(
    r"^\s*(?P<name>[^|]+?)\s*\|\s*[^|]*\|\s*(?P<status>[^|]+?)\s*"
    r"\|\s*(?P<entity>[0-9]+\.[0-9]+)\s*\|\s*(?P<value>[0-9]+)\s+degrees\s+C\s*$"
)


@dataclass(frozen=True)
class TemperatureSnapshot:
    """Parsed temperature sensor values."""

    cpu_temperatures: tuple[int, ...]
    inlet_temperature: int | None
    exhaust_temperature: int | None

    @property
    def highest_cpu_temperature(self) -> int | None:
        if not self.cpu_temperatures:
            return None
        return max(self.cpu_temperatures)


@dataclass(frozen=True)
class ServerIdentity:
    """Parsed server manufacturer/model."""

    manufacturer: str | None
    model: str | None


def parse_temperature_sdr(output: str) -> TemperatureSnapshot:
    """Parse `ipmitool sdr type temperature` output."""

    cpu_temperatures: list[int] = []
    inlet_temperature: int | None = None
    exhaust_temperature: int | None = None

    for line in output.splitlines():
        match = TEMPERATURE_RE.match(line)
        if not match:
            continue

        name = match.group("name").strip().lower()
        entity = match.group("entity")
        value = int(match.group("value"))

        if name.startswith("inlet"):
            inlet_temperature = value
        elif name.startswith("exhaust"):
            exhaust_temperature = value
        elif entity.startswith("3."):
            cpu_temperatures.append(value)

    return TemperatureSnapshot(
        cpu_temperatures=tuple(cpu_temperatures),
        inlet_temperature=inlet_temperature,
        exhaust_temperature=exhaust_temperature,
    )


def parse_fru_identity(output: str) -> ServerIdentity:
    """Parse manufacturer/model from `ipmitool fru` output."""

    manufacturer: str | None = None
    model: str | None = None
    board_manufacturer: str | None = None
    board_model: str | None = None

    for line in output.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        normalized_key = " ".join(key.split())
        normalized_value = value.strip()
        if not normalized_value:
            continue

        if normalized_key == "Product Manufacturer" and manufacturer is None:
            manufacturer = normalized_value
        elif normalized_key == "Product Name" and model is None:
            model = normalized_value
        elif normalized_key == "Board Mfg" and board_manufacturer is None:
            board_manufacturer = normalized_value
        elif normalized_key == "Board Product" and board_model is None:
            board_model = normalized_value

    return ServerIdentity(
        manufacturer=manufacturer or board_manufacturer,
        model=model or board_model,
    )

