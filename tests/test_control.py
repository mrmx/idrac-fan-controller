import unittest

from idrac_fan_controller.config import ControllerConfig
from idrac_fan_controller.control import FanProfile, decide_fan_profile, limit_fan_speed_step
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


class SmoothingTest(unittest.TestCase):
    def test_limit_fan_speed_step_clamps_both_directions(self) -> None:
        self.assertEqual(limit_fan_speed_step(FanSpeed(30), FanSpeed(10), 5), FanSpeed(15))
        self.assertEqual(limit_fan_speed_step(FanSpeed(10), FanSpeed(30), 5), FanSpeed(25))
        self.assertEqual(limit_fan_speed_step(FanSpeed(12), FanSpeed(10), 5), FanSpeed(12))

    def test_limit_fan_speed_step_is_disabled_without_step_or_previous(self) -> None:
        self.assertEqual(limit_fan_speed_step(FanSpeed(30), FanSpeed(10), 0), FanSpeed(30))
        self.assertEqual(limit_fan_speed_step(FanSpeed(30), None, 5), FanSpeed(30))

    def test_decision_eases_toward_target_from_previous_speed(self) -> None:
        config = ControllerConfig(max_fan_speed_step=2)
        decision = decide_fan_profile(
            [58],
            config,
            previous_profile=FanProfile.INTERPOLATED,
            previous_fan_speed=FanSpeed(10),
        )
        self.assertEqual(decision.profile, FanProfile.INTERPOLATED)
        self.assertEqual(decision.fan_speed, FanSpeed(12))

    def test_hysteresis_holds_dell_default_until_release_threshold(self) -> None:
        config = ControllerConfig(
            cpu_temperature_threshold=60,
            interpolation_temperature_threshold=50,
            safety_hysteresis=5,
        )
        held = decide_fan_profile([57], config, previous_profile=FanProfile.DELL_DEFAULT)
        self.assertEqual(held.profile, FanProfile.DELL_DEFAULT)

        released = decide_fan_profile([54], config, previous_profile=FanProfile.DELL_DEFAULT)
        self.assertNotEqual(released.profile, FanProfile.DELL_DEFAULT)

    def test_no_hysteresis_when_disabled(self) -> None:
        config = ControllerConfig(cpu_temperature_threshold=60, safety_hysteresis=0)
        decision = decide_fan_profile([57], config, previous_profile=FanProfile.DELL_DEFAULT)
        self.assertNotEqual(decision.profile, FanProfile.DELL_DEFAULT)


if __name__ == "__main__":
    unittest.main()

