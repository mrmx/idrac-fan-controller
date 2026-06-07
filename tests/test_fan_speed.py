import unittest

from idrac_fan_controller.fan_speed import FanSpeed


class FanSpeedTest(unittest.TestCase):
    def test_parses_decimal_speed(self) -> None:
        self.assertEqual(FanSpeed.parse("10").percent, 10)

    def test_parses_hexadecimal_speed(self) -> None:
        self.assertEqual(FanSpeed.parse("0x0a").percent, 10)

    def test_formats_hexadecimal_for_ipmi(self) -> None:
        self.assertEqual(FanSpeed(10).hex_value, "0x0a")

    def test_rejects_out_of_range_speed(self) -> None:
        with self.assertRaises(ValueError):
            FanSpeed.parse("101")


if __name__ == "__main__":
    unittest.main()

