import unittest

from idrac_fan_controller.config import ControllerConfig
from idrac_fan_controller.control import FanProfile, decide_fan_profile
from idrac_fan_controller.fan_speed import FanSpeed


class ControlTest(unittest.TestCase):
    def test_selects_dell_default_when_no_cpu_temperatures_exist(self) -> None:
        decision = decide_fan_profile([], ControllerConfig())
        self.assertEqual(decision.profile, FanProfile.DELL_DEFAULT)
        self.assertIsNone(decision.fan_speed)

    def test_selects_dell_default_at_safety_threshold(self) -> None:
        decision = decide_fan_profile([60], ControllerConfig())
        self.assertEqual(decision.profile, FanProfile.DELL_DEFAULT)
        self.assertIsNone(decision.fan_speed)

    def test_selects_static_speed_below_interpolation_range(self) -> None:
        decision = decide_fan_profile([45], ControllerConfig())
        self.assertEqual(decision.profile, FanProfile.STATIC)
        self.assertEqual(decision.fan_speed, FanSpeed(5))

    def test_selects_interpolated_speed_inside_range(self) -> None:
        decision = decide_fan_profile([55], ControllerConfig())
        self.assertEqual(decision.profile, FanProfile.INTERPOLATED)
        self.assertEqual(decision.fan_speed, FanSpeed(22))

    def test_uses_highest_cpu_temperature(self) -> None:
        decision = decide_fan_profile([45, 55], ControllerConfig())
        self.assertEqual(decision.profile, FanProfile.INTERPOLATED)
        self.assertEqual(decision.fan_speed, FanSpeed(22))


if __name__ == "__main__":
    unittest.main()

