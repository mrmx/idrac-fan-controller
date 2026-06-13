"""Command-line interface."""

from __future__ import annotations

import argparse
from dataclasses import asdict

from .config import AppConfig, ControllerConfig, load_app_config
from .fan_speed import FanSpeed
from .runner import format_host_run_result, run_host_once, run_hosts_continuously


def _serialize_config(config: ControllerConfig) -> dict[str, object]:
    data = asdict(config)
    data["fan_speed"] = config.fan_speed.percent
    data["fan_speed_hex"] = config.fan_speed.hex_value
    data["high_fan_speed"] = config.high_fan_speed.percent
    data["high_fan_speed_hex"] = config.high_fan_speed.hex_value
    data["lan_mode"] = config.lan_mode
    data["interpolation_enabled"] = config.interpolation_enabled
    data["idrac_password"] = "<redacted>"
    return data


def _print_host_config(config: ControllerConfig) -> None:
    for key, value in _serialize_config(config).items():
        print(f"{key}: {value}")


def _print_app_config(config: AppConfig, host_name: str | None = None) -> None:
    hosts = config.hosts if host_name is None else (config.get_host(host_name),)
    for index, host in enumerate(hosts):
        if index:
            print()
        print(f"[{host.name}]")
        _print_host_config(host)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="idrac-fan-controller",
        description="Dell iDRAC fan controller.",
    )
    subparsers = parser.add_subparsers(dest="command")
    validate_config_parser = subparsers.add_parser(
        "validate-config",
        help="Validate configuration and print normalized values.",
    )
    validate_config_parser.add_argument(
        "-c",
        "--config",
        help="Path to a TOML config file. Defaults to IDRAC_CONFIG_FILE, /config/config.toml, or env.",
    )
    validate_config_parser.add_argument(
        "--host",
        help="Only print one configured host by name.",
    )
    run_once_parser = subparsers.add_parser(
        "run-once",
        help="Read configured hosts once, decide fan profiles, and optionally apply them.",
    )
    run_once_parser.add_argument(
        "-c",
        "--config",
        help="Path to a TOML config file. Defaults to IDRAC_CONFIG_FILE, /config/config.toml, or env.",
    )
    run_once_parser.add_argument(
        "--host",
        help="Only run one configured host by name.",
    )
    run_once_parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply the selected fan profile. Without this flag, run in dry-run mode.",
    )
    run_once_parser.add_argument(
        "--ipmi-timeout",
        type=int,
        default=30,
        help="Timeout in seconds for each ipmitool command.",
    )
    run_parser = subparsers.add_parser(
        "run",
        help="Continuously monitor configured hosts.",
    )
    run_parser.add_argument(
        "-c",
        "--config",
        help="Path to a TOML config file. Defaults to IDRAC_CONFIG_FILE, /config/config.toml, or env.",
    )
    run_parser.add_argument(
        "--host",
        help="Only run one configured host by name.",
    )
    run_parser.add_argument(
        "--apply",
        action="store_true",
        help="Apply selected fan profiles. Without this flag, run in dry-run mode.",
    )
    run_parser.add_argument(
        "--ipmi-timeout",
        type=int,
        default=30,
        help="Timeout in seconds for each ipmitool command.",
    )
    run_parser.add_argument(
        "--max-cycles",
        type=int,
        help="Stop after this many completed cycles per host. Omit for continuous operation.",
    )
    subparsers.add_parser(
        "version",
        help="Print package version.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "version":
        from . import __version__

        print(__version__)
        return 0

    if args.command in {None, "validate-config"}:
        config_path = getattr(args, "config", None)
        host_name = getattr(args, "host", None)
        _print_app_config(load_app_config(config_path), host_name)
        return 0

    if args.command == "run-once":
        app_config = load_app_config(args.config)
        hosts = app_config.hosts if args.host is None else (app_config.get_host(args.host),)
        exit_code = 0
        for host_config in hosts:
            result = run_host_once(
                host_config,
                apply=args.apply,
                ipmi_timeout_seconds=args.ipmi_timeout,
            )
            print(format_host_run_result(result))
            if not result.success:
                exit_code = 1
        return exit_code

    if args.command == "run":
        app_config = load_app_config(args.config)
        hosts = app_config.hosts if args.host is None else (app_config.get_host(args.host),)
        exit_code = 0
        runner = run_hosts_continuously(
            hosts,
            apply=args.apply,
            ipmi_timeout_seconds=args.ipmi_timeout,
            max_cycles=args.max_cycles,
        )
        try:
            for result in runner:
                print(format_host_run_result(result), flush=True)
                if not result.success:
                    exit_code = 1
        except KeyboardInterrupt:
            # Closing the generator runs its shutdown cleanup, which restores
            # Dell default dynamic fan control on every host left in manual mode.
            runner.close()
            if args.apply:
                print("Received shutdown signal; restored Dell default fan control.", flush=True)
        return exit_code

    parser.error(f"unknown command: {args.command}")
    return 2


__all__ = ["FanSpeed", "main"]
