"""IPMI command construction and execution."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from os import environ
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
        # Pass the password through the IPMI_PASSWORD environment variable (`-E`)
        # instead of `-P <password>` so it is never exposed in the host process
        # listing (`ps`) of the machine running the controller.
        return [
            "ipmitool",
            "-I",
            "lanplus",
            "-H",
            self._config.idrac_host,
            "-U",
            self._config.idrac_username,
            "-E",
        ]

    def command(self, *args: str) -> list[str]:
        return [*self.base_args(), *args]

    def _env(self) -> dict[str, str] | None:
        if self._config.idrac_host == "local":
            return None
        return {**environ, "IPMI_PASSWORD": self._config.idrac_password}

    def run(self, *args: str, timeout_seconds: int | None = None) -> CommandResult:
        effective_timeout = self._timeout_seconds if timeout_seconds is None else timeout_seconds
        try:
            completed = subprocess.run(
                self.command(*args),
                check=False,
                capture_output=True,
                text=True,
                timeout=effective_timeout,
                env=self._env(),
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

    def apply_dell_default_dynamic_fan_control(self) -> CommandResult:
        return self.run("raw", "0x30", "0x30", "0x01", "0x01")

    def enable_manual_fan_control(self) -> CommandResult:
        return self.run("raw", "0x30", "0x30", "0x01", "0x00")

    def set_fan_speed(self, fan_speed: FanSpeed) -> CommandResult:
        return self.run("raw", "0x30", "0x30", "0x02", "0xff", fan_speed.hex_value)

    def set_third_party_pcie_cooling_response(self, *, disabled: bool) -> CommandResult:
        """Enable or disable the Dell default cooling response to third-party PCIe cards.

        Relevant for PowerEdge Gen 13 and older. The eleventh raw byte selects the
        state: 0x01 disables the default response, 0x00 restores it.
        """

        state_byte = "0x01" if disabled else "0x00"
        return self.run(
            "raw", "0x30", "0xce", "0x00", "0x16", "0x05", "0x00", "0x00",
            "0x00", "0x05", "0x00", state_byte, "0x00", "0x00",
        )


def local_ipmi_device_exists() -> bool:
    """Return true when a known local IPMI device path exists."""

    return any(path.exists() for path in LOCAL_IPMI_DEVICES)
