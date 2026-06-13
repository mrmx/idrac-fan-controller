import subprocess
import unittest
from unittest.mock import patch

from idrac_fan_controller.config import ControllerConfig
from idrac_fan_controller.ipmi import IpmiClient


class IpmiClientTest(unittest.TestCase):
    def test_timeout_is_returned_as_command_result(self) -> None:
        client = IpmiClient(ControllerConfig(idrac_host="192.0.2.10"), timeout_seconds=1)
        error = subprocess.TimeoutExpired(cmd=["ipmitool"], timeout=1)
        with patch("subprocess.run", side_effect=error):
            result = client.temperature_sdr()

        self.assertEqual(result.returncode, 124)
        self.assertEqual(result.stderr, "ipmitool command timed out after 1 seconds")

    @patch("subprocess.run")
    def test_command_uses_list_arguments(self, run_mock) -> None:
        run_mock.return_value.stdout = "ok"
        run_mock.return_value.stderr = ""
        run_mock.return_value.returncode = 0

        result = IpmiClient(ControllerConfig(idrac_host="192.0.2.10")).temperature_sdr()

        self.assertTrue(result.ok)
        args = run_mock.call_args.args[0]
        self.assertEqual(args[:6], ["ipmitool", "-I", "lanplus", "-H", "192.0.2.10", "-U"])

    @patch("subprocess.run")
    def test_password_is_passed_through_env_not_argv(self, run_mock) -> None:
        run_mock.return_value.stdout = ""
        run_mock.return_value.stderr = ""
        run_mock.return_value.returncode = 0

        IpmiClient(
            ControllerConfig(idrac_host="192.0.2.10", idrac_password="secret")
        ).fru()

        args = run_mock.call_args.args[0]
        self.assertIn("-E", args)
        self.assertNotIn("-P", args)
        self.assertNotIn("secret", args)
        self.assertEqual(run_mock.call_args.kwargs["env"]["IPMI_PASSWORD"], "secret")

    @patch("subprocess.run")
    def test_local_mode_does_not_set_password_env(self, run_mock) -> None:
        run_mock.return_value.stdout = ""
        run_mock.return_value.stderr = ""
        run_mock.return_value.returncode = 0

        IpmiClient(ControllerConfig(idrac_host="local")).fru()

        self.assertEqual(run_mock.call_args.args[0][:3], ["ipmitool", "-I", "open"])
        self.assertIsNone(run_mock.call_args.kwargs["env"])

    @patch("subprocess.run")
    def test_pcie_cooling_response_command_bytes(self, run_mock) -> None:
        run_mock.return_value.stdout = ""
        run_mock.return_value.stderr = ""
        run_mock.return_value.returncode = 0

        client = IpmiClient(ControllerConfig(idrac_host="192.0.2.10"))
        client.set_third_party_pcie_cooling_response(disabled=True)
        disabled_raw = run_mock.call_args.args[0][run_mock.call_args.args[0].index("raw"):]
        self.assertEqual(
            disabled_raw,
            ["raw", "0x30", "0xce", "0x00", "0x16", "0x05", "0x00", "0x00",
             "0x00", "0x05", "0x00", "0x01", "0x00", "0x00"],
        )

        client.set_third_party_pcie_cooling_response(disabled=False)
        enabled_raw = run_mock.call_args.args[0][run_mock.call_args.args[0].index("raw"):]
        self.assertEqual(enabled_raw[11], "0x00")


if __name__ == "__main__":
    unittest.main()
