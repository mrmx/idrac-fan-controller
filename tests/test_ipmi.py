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


if __name__ == "__main__":
    unittest.main()
