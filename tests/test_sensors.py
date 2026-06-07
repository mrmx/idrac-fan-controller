import unittest

from idrac_fan_controller.sensors import parse_fru_identity, parse_temperature_sdr


class SensorsTest(unittest.TestCase):
    def test_parses_temperature_sdr(self) -> None:
        output = """
Temp             | 01h | ok  |  3.1 | 66 degrees C
Temp             | 02h | ok  |  3.2 | 65 degrees C
Inlet Temp       | 05h | ok  |  7.1 | 26 degrees C
GPU1 Temp        | 89h | ns  |  7.1 | Disabled
Exhaust Temp     | 06h | ok  |  7.1 | 36 degrees C
"""
        snapshot = parse_temperature_sdr(output)
        self.assertEqual(snapshot.cpu_temperatures, (66, 65))
        self.assertEqual(snapshot.inlet_temperature, 26)
        self.assertEqual(snapshot.exhaust_temperature, 36)
        self.assertEqual(snapshot.highest_cpu_temperature, 66)

    def test_parses_fru_identity(self) -> None:
        output = """
 Board Mfg             : DELL
 Board Product         : PowerEdge R740xd
 Product Manufacturer  : DELL
 Product Name          : PowerEdge R740xd
"""
        identity = parse_fru_identity(output)
        self.assertEqual(identity.manufacturer, "DELL")
        self.assertEqual(identity.model, "PowerEdge R740xd")


if __name__ == "__main__":
    unittest.main()
