from pathlib import Path
import tempfile
import unittest

from idrac_fan_controller.config import AppConfig, ControllerConfig, load_config_file, parse_bool
from idrac_fan_controller.fan_speed import FanSpeed


class ConfigTest(unittest.TestCase):
    def test_loads_defaults(self) -> None:
        config = ControllerConfig.from_env({})
        self.assertEqual(config.name, "default")
        self.assertEqual(config.idrac_host, "local")
        self.assertEqual(config.fan_speed, FanSpeed(5))
        self.assertEqual(config.high_fan_speed, FanSpeed(40))
        self.assertTrue(config.interpolation_enabled)
        # Smoothing is enabled by default.
        self.assertEqual(config.max_fan_speed_step, 5)
        self.assertEqual(config.safety_hysteresis, 5)

    def test_loads_env_values(self) -> None:
        config = ControllerConfig.from_env(
            {
                "IDRAC_HOST": "192.0.2.10",
                "IDRAC_USERNAME": "admin",
                "IDRAC_PASSWORD": "secret",
                "FAN_SPEED": "0x0a",
                "HIGH_FAN_SPEED": "50",
                "CPU_TEMPERATURE_THRESHOLD": "70",
                "CPU_TEMPERATURE_THRESHOLD_FOR_FAN_SPEED_INTERPOLATION": "30",
                "CHECK_INTERVAL": "3",
                "MAX_FAN_SPEED_STEP": "2",
                "SAFETY_HYSTERESIS": "8",
                "DISABLE_THIRD_PARTY_PCIE_CARD_DELL_DEFAULT_COOLING_RESPONSE": "true",
                "KEEP_THIRD_PARTY_PCIE_CARD_COOLING_RESPONSE_STATE_ON_EXIT": "yes",
            }
        )
        self.assertEqual(config.name, "default")
        self.assertTrue(config.lan_mode)
        self.assertEqual(config.fan_speed, FanSpeed(10))
        self.assertEqual(config.high_fan_speed, FanSpeed(50))
        self.assertEqual(config.cpu_temperature_threshold, 70)
        self.assertEqual(config.interpolation_temperature_threshold, 30)
        self.assertEqual(config.check_interval_seconds, 3)
        self.assertEqual(config.max_fan_speed_step, 2)
        self.assertEqual(config.safety_hysteresis, 8)
        self.assertTrue(config.disable_third_party_pcie_cooling_response)
        self.assertTrue(config.keep_third_party_pcie_cooling_response_state_on_exit)

    def test_single_host_env_remains_single(self) -> None:
        app = AppConfig.from_env({"IDRAC_HOST": "192.0.2.10"})
        self.assertEqual(len(app.hosts), 1)
        self.assertEqual(app.hosts[0].idrac_host, "192.0.2.10")

    def test_loads_multi_host_from_indexed_env(self) -> None:
        app = AppConfig.from_env(
            {
                "IDRAC_USERNAME": "fan_controller",
                "FAN_SPEED": "10",
                "CPU_TEMPERATURE_THRESHOLD": "80",
                "IDRAC_HOST_1": "10.0.90.170",
                "IDRAC_NAME_1": "R720XD",
                "IDRAC_PASSWORD_1": "a",
                "IDRAC_HOST_2": "10.0.90.171",
                "IDRAC_NAME_2": "R740XD",
                "IDRAC_PASSWORD_2": "b",
                "FAN_SPEED_2": "8",
            }
        )
        self.assertEqual([h.name for h in app.hosts], ["R720XD", "R740XD"])
        # Shared default applies to both; the _2 suffix overrides only host 2.
        self.assertEqual(app.get_host("R720XD").fan_speed, FanSpeed(10))
        self.assertEqual(app.get_host("R740XD").fan_speed, FanSpeed(8))
        self.assertEqual(app.get_host("R720XD").cpu_temperature_threshold, 80)
        self.assertEqual(app.get_host("R740XD").cpu_temperature_threshold, 80)
        self.assertEqual(app.get_host("R740XD").idrac_password, "b")

    def test_indexed_host_name_defaults_to_host(self) -> None:
        app = AppConfig.from_env({"IDRAC_HOST_1": "10.0.0.5", "IDRAC_HOST_2": "10.0.0.6"})
        self.assertEqual([h.name for h in app.hosts], ["10.0.0.5", "10.0.0.6"])

    def test_equal_temperature_thresholds_disable_interpolation(self) -> None:
        config = ControllerConfig.from_env(
            {
                "CPU_TEMPERATURE_THRESHOLD": "60",
                "CPU_TEMPERATURE_THRESHOLD_FOR_FAN_SPEED_INTERPOLATION": "60",
            }
        )
        self.assertFalse(config.interpolation_enabled)

    def test_rejects_high_speed_lower_than_low_speed(self) -> None:
        with self.assertRaises(ValueError):
            ControllerConfig.from_env({"FAN_SPEED": "50", "HIGH_FAN_SPEED": "10"})

    def test_rejects_negative_max_fan_speed_step(self) -> None:
        with self.assertRaises(ValueError):
            ControllerConfig(max_fan_speed_step=-1)

    def test_rejects_hysteresis_not_below_safety_threshold(self) -> None:
        with self.assertRaises(ValueError):
            ControllerConfig(cpu_temperature_threshold=60, safety_hysteresis=60)

    def test_parse_bool(self) -> None:
        self.assertTrue(parse_bool("on"))
        self.assertFalse(parse_bool("off"))
        with self.assertRaises(ValueError):
            parse_bool("maybe")

    def test_loads_multi_host_config_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            config_path = Path(temp_dir) / "config.toml"
            config_path.write_text(
                """
[defaults]
idrac_username = "root"
fan_speed = "0x0a"
high_fan_speed = 50
cpu_temperature_threshold = 70
interpolation_temperature_threshold = 30
check_interval_seconds = 3
disable_third_party_pcie_cooling_response = true

[[hosts]]
name = "rack-a"
idrac_host = "192.0.2.10"
idrac_password = "secret-a"

[[hosts]]
name = "rack-b"
idrac_host = "192.0.2.11"
idrac_password = "secret-b"
fan_speed = 12
""",
                encoding="utf-8",
            )

            app_config = load_config_file(config_path)

        self.assertEqual([host.name for host in app_config.hosts], ["rack-a", "rack-b"])
        self.assertEqual(app_config.get_host("rack-a").fan_speed, FanSpeed(10))
        self.assertEqual(app_config.get_host("rack-b").fan_speed, FanSpeed(12))
        self.assertEqual(app_config.get_host("rack-a").check_interval_seconds, 3)
        self.assertTrue(app_config.get_host("rack-b").disable_third_party_pcie_cooling_response)

    def test_rejects_duplicate_host_names(self) -> None:
        with self.assertRaises(ValueError):
            AppConfig.from_mapping(
                {
                    "hosts": [
                        {"name": "duplicate", "idrac_host": "192.0.2.10"},
                        {"name": "duplicate", "idrac_host": "192.0.2.11"},
                    ]
                }
            )

    def test_rejects_config_file_without_hosts(self) -> None:
        with self.assertRaises(ValueError):
            AppConfig.from_mapping({"defaults": {"fan_speed": 10}})


if __name__ == "__main__":
    unittest.main()
