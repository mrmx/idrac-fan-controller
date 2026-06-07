import unittest

from idrac_fan_controller.fan_speed import FanSpeed
from idrac_fan_controller.interpolation import interpolate_fan_speed


class InterpolationTest(unittest.TestCase):
    def test_matches_documented_examples(self) -> None:
        self.assertEqual(
            interpolate_fan_speed(FanSpeed(10), FanSpeed(50), 35, 30, 70),
            FanSpeed(15),
        )
        self.assertEqual(
            interpolate_fan_speed(FanSpeed(10), FanSpeed(50), 50, 30, 70),
            FanSpeed(30),
        )
        self.assertEqual(
            interpolate_fan_speed(FanSpeed(10), FanSpeed(50), 69, 30, 70),
            FanSpeed(49),
        )

    def test_clamps_below_lower_threshold(self) -> None:
        self.assertEqual(
            interpolate_fan_speed(FanSpeed(10), FanSpeed(50), 15, 30, 70),
            FanSpeed(10),
        )

    def test_clamps_above_upper_threshold(self) -> None:
        self.assertEqual(
            interpolate_fan_speed(FanSpeed(10), FanSpeed(50), 80, 30, 70),
            FanSpeed(50),
        )

    def test_rejects_invalid_temperature_range(self) -> None:
        with self.assertRaises(ValueError):
            interpolate_fan_speed(FanSpeed(10), FanSpeed(50), 50, 70, 70)


if __name__ == "__main__":
    unittest.main()

