"""IPMI command construction and execution."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path

from .config import ControllerConfig
from .fan_speed import FanSpeed


LOCAL_IPMI_DEVICES = (
    Path("/dev/ipmi0"),
    Path("/dev/ipmi/0"),
    Path("/dev/ipmidev/0"),
)


@dataclass(frozen=True)
class CommandResult:
    """Completed command result."""

    stdout: str
    stderr: str
    returncode: int

    @property
    def ok(self) -> bool:
        return self.returncode == 0


class IpmiClient:
    """Small wrapper around `ipmitool` command arguments."""

    def __init__(self, config: ControllerConfig, *, timeout_seconds: int = 30) -> None:
        self._config = config
        self._timeout_seconds = timeout_seconds

    def base_args(self) -> list[str]:
        if self._config.idrac_host == "local":
            return ["ipmitool", "-I", "open"]
        return [
            "ipmitool",
            "-I",
            "lanplus",
            "-H",
            self._config.idrac_host,
            "-U",
            self._config.idrac_username,
            "-P",
            self._config.idrac_password,
        ]

    def command(self, *args: str) -> list[str]:
        return [*self.base_args(), *args]

    def run(self, *args: str, timeout_seconds: int | None = None) -> CommandResult:
        effective_timeout = self._timeout_seconds if timeout_seconds is None else timeout_seconds
        try:
            completed = subprocess.run(
                self.command(*args),
                check=False,
                capture_output=True,
                text=True,
                timeout=effective_timeout,
            )
        except subprocess.TimeoutExpired:
            return CommandResult(
                stdout="",
                stderr=f"ipmitool command timed out after {effective_timeout} seconds",
                returncode=124,
            )
        except FileNotFoundError:
            return CommandResult(
                stdout="",
                stderr="ipmitool executable was not found",
                returncode=127,
            )
        return CommandResult(
            stdout=completed.stdout,
            stderr=completed.stderr,
            returncode=completed.returncode,
        )

    def temperature_sdr(self) -> CommandResult:
        return self.run("sdr", "type", "temperature")

    def fru(self) -> CommandResult:
        return self.run("fru")

    def dell_default_dynamic_fan_control_command(self) -> list[str]:
        return self.command("raw", "0x30", "0x30", "0x01", "0x01")

    def manual_fan_control_command(self) -> list[str]:
        return self.command("raw", "0x30", "0x30", "0x01", "0x00")

    def set_fan_speed_command(self, fan_speed: FanSpeed) -> list[str]:
        return self.command("raw", "0x30", "0x30", "0x02", "0xff", fan_speed.hex_value)

    def apply_dell_default_dynamic_fan_control(self) -> CommandResult:
        return self.run("raw", "0x30", "0x30", "0x01", "0x01")

    def enable_manual_fan_control(self) -> CommandResult:
        return self.run("raw", "0x30", "0x30", "0x01", "0x00")

    def set_fan_speed(self, fan_speed: FanSpeed) -> CommandResult:
        return self.run("raw", "0x30", "0x30", "0x02", "0xff", fan_speed.hex_value)


def local_ipmi_device_exists() -> bool:
    """Return true when a known local IPMI device path exists."""

    return any(path.exists() for path in LOCAL_IPMI_DEVICES)
