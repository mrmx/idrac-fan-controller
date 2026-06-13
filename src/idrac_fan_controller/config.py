"""Configuration loading and validation."""

from __future__ import annotations

from dataclasses import dataclass
from os import environ
from pathlib import Path
import tomllib
from typing import Mapping

from .fan_speed import FanSpeed


DEFAULT_CONFIG_PATH = Path("/config/config.toml")
TRUE_VALUES = {"1", "true", "yes", "y", "on"}
FALSE_VALUES = {"0", "false", "no", "n", "off"}


def parse_bool(value: object) -> bool:
    """Parse Docker-friendly boolean environment values."""

    if isinstance(value, bool):
        return value
    if not isinstance(value, str):
        raise TypeError("boolean value must be a string or bool")

    normalized = value.strip().lower()
    if normalized in TRUE_VALUES:
        return True
    if normalized in FALSE_VALUES:
        return False
    raise ValueError(f"invalid boolean value: {value!r}")


def _parse_int(value: object, field_name: str) -> int:
    if isinstance(value, bool):
        raise TypeError(f"{field_name} must be an integer")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        return int(value.strip(), 10)
    raise TypeError(f"{field_name} must be an integer")


def _parse_int_env(env: Mapping[str, str], key: str, default: int) -> int:
    raw_value = env.get(key)
    if raw_value is None or raw_value == "":
        return default
    return _parse_int(raw_value, key)


def _parse_bool_env(env: Mapping[str, str], key: str, default: bool) -> bool:
    raw_value = env.get(key)
    if raw_value is None or raw_value == "":
        return default
    return parse_bool(raw_value)


@dataclass(frozen=True)
class ControllerConfig:
    """Validated controller settings."""

    name: str = "default"
    idrac_host: str = "local"
    idrac_username: str = "root"
    idrac_password: str = "calvin"
    fan_speed: FanSpeed = FanSpeed(5)
    high_fan_speed: FanSpeed = FanSpeed(40)
    cpu_temperature_threshold: int = 60
    interpolation_temperature_threshold: int = 50
    check_interval_seconds: int = 60
    max_fan_speed_step: int = 5
    safety_hysteresis: int = 5
    disable_third_party_pcie_cooling_response: bool = False
    keep_third_party_pcie_cooling_response_state_on_exit: bool = False

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("host name cannot be empty")
        if not self.idrac_host:
            raise ValueError("IDRAC_HOST cannot be empty")
        if self.check_interval_seconds <= 0:
            raise ValueError("CHECK_INTERVAL must be greater than zero")
        if self.cpu_temperature_threshold <= 0:
            raise ValueError("CPU_TEMPERATURE_THRESHOLD must be greater than zero")
        if self.interpolation_temperature_threshold <= 0:
            raise ValueError(
                "CPU_TEMPERATURE_THRESHOLD_FOR_FAN_SPEED_INTERPOLATION must be greater than zero"
            )
        if self.interpolation_temperature_threshold > self.cpu_temperature_threshold:
            raise ValueError(
                "CPU_TEMPERATURE_THRESHOLD_FOR_FAN_SPEED_INTERPOLATION must be less "
                "than or equal to CPU_TEMPERATURE_THRESHOLD"
            )
        if self.high_fan_speed.percent < self.fan_speed.percent:
            raise ValueError("HIGH_FAN_SPEED must be greater than or equal to FAN_SPEED")
        if self.max_fan_speed_step < 0:
            raise ValueError("MAX_FAN_SPEED_STEP cannot be negative")
        if self.safety_hysteresis < 0:
            raise ValueError("SAFETY_HYSTERESIS cannot be negative")
        if self.safety_hysteresis >= self.cpu_temperature_threshold:
            raise ValueError("SAFETY_HYSTERESIS must be less than CPU_TEMPERATURE_THRESHOLD")

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "ControllerConfig":
        """Build configuration from environment variables."""

        source = environ if env is None else env
        return cls(
            name=source.get("IDRAC_NAME", "default"),
            idrac_host=source.get("IDRAC_HOST", "local"),
            idrac_username=source.get("IDRAC_USERNAME", "root"),
            idrac_password=source.get("IDRAC_PASSWORD", "calvin"),
            fan_speed=FanSpeed.parse(source.get("FAN_SPEED", "5")),
            high_fan_speed=FanSpeed.parse(source.get("HIGH_FAN_SPEED", "40")),
            cpu_temperature_threshold=_parse_int_env(source, "CPU_TEMPERATURE_THRESHOLD", 60),
            interpolation_temperature_threshold=_parse_int_env(
                source,
                "CPU_TEMPERATURE_THRESHOLD_FOR_FAN_SPEED_INTERPOLATION",
                50,
            ),
            check_interval_seconds=_parse_int_env(source, "CHECK_INTERVAL", 60),
            max_fan_speed_step=_parse_int_env(source, "MAX_FAN_SPEED_STEP", 5),
            safety_hysteresis=_parse_int_env(source, "SAFETY_HYSTERESIS", 5),
            disable_third_party_pcie_cooling_response=_parse_bool_env(
                source,
                "DISABLE_THIRD_PARTY_PCIE_CARD_DELL_DEFAULT_COOLING_RESPONSE",
                False,
            ),
            keep_third_party_pcie_cooling_response_state_on_exit=_parse_bool_env(
                source,
                "KEEP_THIRD_PARTY_PCIE_CARD_COOLING_RESPONSE_STATE_ON_EXIT",
                False,
            ),
        )

    @classmethod
    def from_mapping(
        cls,
        data: Mapping[str, object],
        defaults: Mapping[str, object] | None = None,
    ) -> "ControllerConfig":
        """Build host configuration from TOML-friendly mappings."""

        merged: dict[str, object] = {}
        if defaults:
            merged.update(defaults)
        merged.update(data)

        return cls(
            name=str(merged.get("name", "default")),
            idrac_host=str(merged.get("idrac_host", "local")),
            idrac_username=str(merged.get("idrac_username", "root")),
            idrac_password=str(merged.get("idrac_password", "calvin")),
            fan_speed=FanSpeed.parse(merged.get("fan_speed", 5)),
            high_fan_speed=FanSpeed.parse(merged.get("high_fan_speed", 40)),
            cpu_temperature_threshold=_parse_int(
                merged.get("cpu_temperature_threshold", 60),
                "cpu_temperature_threshold",
            ),
            interpolation_temperature_threshold=_parse_int(
                merged.get("interpolation_temperature_threshold", 50),
                "interpolation_temperature_threshold",
            ),
            check_interval_seconds=_parse_int(
                merged.get("check_interval_seconds", 60),
                "check_interval_seconds",
            ),
            max_fan_speed_step=_parse_int(
                merged.get("max_fan_speed_step", 5),
                "max_fan_speed_step",
            ),
            safety_hysteresis=_parse_int(
                merged.get("safety_hysteresis", 5),
                "safety_hysteresis",
            ),
            disable_third_party_pcie_cooling_response=parse_bool(
                merged.get("disable_third_party_pcie_cooling_response", False)
            ),
            keep_third_party_pcie_cooling_response_state_on_exit=parse_bool(
                merged.get("keep_third_party_pcie_cooling_response_state_on_exit", False)
            ),
        )

    @property
    def lan_mode(self) -> bool:
        return self.idrac_host != "local"

    @property
    def interpolation_enabled(self) -> bool:
        return self.interpolation_temperature_threshold < self.cpu_temperature_threshold


@dataclass(frozen=True)
class AppConfig:
    """Full controller configuration for one or more independent hosts."""

    hosts: tuple[ControllerConfig, ...]

    def __post_init__(self) -> None:
        if not self.hosts:
            raise ValueError("at least one host must be configured")

        names = [host.name for host in self.hosts]
        duplicate_names = sorted({name for name in names if names.count(name) > 1})
        if duplicate_names:
            raise ValueError(f"duplicate host names: {', '.join(duplicate_names)}")

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "AppConfig":
        """Build a single-host app config from environment variables."""

        return cls(hosts=(ControllerConfig.from_env(env),))

    @classmethod
    def from_mapping(cls, data: Mapping[str, object]) -> "AppConfig":
        """Build a multi-host app config from parsed TOML data."""

        defaults = data.get("defaults", {})
        if not isinstance(defaults, Mapping):
            raise TypeError("defaults must be a table")

        hosts = data.get("hosts")
        if not isinstance(hosts, list):
            raise ValueError("configuration file must define at least one [[hosts]] table")

        parsed_hosts: list[ControllerConfig] = []
        for index, host_data in enumerate(hosts, start=1):
            if not isinstance(host_data, Mapping):
                raise TypeError(f"hosts entry {index} must be a table")
            parsed_hosts.append(ControllerConfig.from_mapping(host_data, defaults))

        return cls(hosts=tuple(parsed_hosts))

    def get_host(self, name: str) -> ControllerConfig:
        for host in self.hosts:
            if host.name == name:
                return host
        raise KeyError(f"unknown host: {name}")


def load_config_file(path: str | Path) -> AppConfig:
    """Load multi-host configuration from a TOML file."""

    with Path(path).open("rb") as config_file:
        data = tomllib.load(config_file)
    return AppConfig.from_mapping(data)


def load_app_config(
    config_path: str | Path | None = None,
    env: Mapping[str, str] | None = None,
) -> AppConfig:
    """Load config from a TOML file when present, otherwise from environment."""

    source_env = environ if env is None else env
    configured_path = config_path or source_env.get("IDRAC_CONFIG_FILE")
    if configured_path:
        return load_config_file(configured_path)
    if DEFAULT_CONFIG_PATH.exists():
        return load_config_file(DEFAULT_CONFIG_PATH)
    return AppConfig.from_env(source_env)
