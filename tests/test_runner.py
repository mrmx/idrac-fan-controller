import unittest
from unittest.mock import patch

from idrac_fan_controller import runner
from idrac_fan_controller.config import ControllerConfig
from idrac_fan_controller.control import FanProfile, decide_fan_profile
from idrac_fan_controller.fan_speed import FanSpeed
from idrac_fan_controller.ipmi import CommandResult
from idrac_fan_controller.runner import HostState, _apply_decision, _restore_safe_state


def _ok() -> CommandResult:
    return CommandResult(stdout="", stderr="", returncode=0)


class RecordingClient:
    """Stand-in for IpmiClient that records the raw operations requested."""

    def __init__(self, config=None, *, timeout_seconds: int = 30) -> None:
        self.config = config
        self.calls: list[tuple] = []

    def set_third_party_pcie_cooling_response(self, *, disabled: bool) -> CommandResult:
        self.calls.append(("pcie", disabled))
        return _ok()

    def apply_dell_default_dynamic_fan_control(self) -> CommandResult:
        self.calls.append(("dell_default",))
        return _ok()

    def enable_manual_fan_control(self) -> CommandResult:
        self.calls.append(("manual",))
        return _ok()

    def set_fan_speed(self, fan_speed: FanSpeed) -> CommandResult:
        self.calls.append(("set_speed", fan_speed))
        return _ok()


class ApplyDecisionStateTest(unittest.TestCase):
    def setUp(self) -> None:
        self.config = ControllerConfig()
        self.state = HostState()
        self.client = RecordingClient()

    def test_enables_manual_mode_and_speed_only_when_needed(self) -> None:
        decision = decide_fan_profile([55], self.config)  # interpolated 22%
        self.assertIsNone(_apply_decision(self.client, decision, self.config, self.state))
        self.assertEqual(self.client.calls, [("manual",), ("set_speed", FanSpeed(22))])

        # Identical decision next cycle sends nothing.
        self.client.calls.clear()
        self.assertIsNone(_apply_decision(self.client, decision, self.config, self.state))
        self.assertEqual(self.client.calls, [])

        # A new speed reuses the already-enabled manual mode.
        self.client.calls.clear()
        hotter = decide_fan_profile([58], self.config)  # interpolated 33%
        _apply_decision(self.client, hotter, self.config, self.state)
        self.assertEqual(self.client.calls, [("set_speed", FanSpeed(33))])

    def test_switches_to_dell_default_once(self) -> None:
        _apply_decision(self.client, decide_fan_profile([55], self.config), self.config, self.state)
        self.client.calls.clear()

        safety = decide_fan_profile([60], self.config)  # DELL_DEFAULT
        _apply_decision(self.client, safety, self.config, self.state)
        self.assertEqual(self.client.calls, [("dell_default",)])
        self.assertFalse(self.state.manual_mode)

        # Staying in Dell default sends nothing.
        self.client.calls.clear()
        _apply_decision(self.client, safety, self.config, self.state)
        self.assertEqual(self.client.calls, [])

    def test_disables_pcie_cooling_response_once(self) -> None:
        config = ControllerConfig(disable_third_party_pcie_cooling_response=True)
        decision = decide_fan_profile([45], config)  # static
        _apply_decision(self.client, decision, config, self.state)
        self.assertIn(("pcie", True), self.client.calls)
        self.assertTrue(self.state.pcie_cooling_disabled)

        self.client.calls.clear()
        _apply_decision(self.client, decision, config, self.state)
        self.assertNotIn(("pcie", True), self.client.calls)


class RestoreSafeStateTest(unittest.TestCase):
    def _run_restore(self, configs, states):
        created: list[RecordingClient] = []

        def factory(config, *, timeout_seconds: int = 30) -> RecordingClient:
            client = RecordingClient(config)
            created.append(client)
            return client

        with patch.object(runner, "IpmiClient", factory):
            restored = _restore_safe_state(configs, states, 30)
        return restored, created

    def test_returns_manual_hosts_to_dell_default(self) -> None:
        configs = (ControllerConfig(name="a", idrac_host="192.0.2.10"),)
        states = {
            "a": HostState(profile=FanProfile.STATIC, fan_speed=FanSpeed(5), manual_mode=True)
        }
        restored, created = self._run_restore(configs, states)

        self.assertEqual(restored, ["a"])
        self.assertEqual(created[0].calls, [("dell_default",)])
        self.assertFalse(states["a"].manual_mode)

    def test_skips_hosts_that_were_never_put_in_manual_mode(self) -> None:
        configs = (ControllerConfig(name="a", idrac_host="192.0.2.10"),)
        restored, created = self._run_restore(configs, {"a": HostState()})

        self.assertEqual(restored, [])
        self.assertEqual(created, [])

    def test_reenables_pcie_unless_kept_on_exit(self) -> None:
        configs = (ControllerConfig(name="a", idrac_host="192.0.2.10"),)
        restored, created = self._run_restore(
            configs, {"a": HostState(pcie_cooling_disabled=True)}
        )
        self.assertEqual(restored, ["a"])
        self.assertIn(("pcie", False), created[0].calls)

    def test_keeps_pcie_state_when_requested(self) -> None:
        configs = (
            ControllerConfig(
                name="a",
                idrac_host="192.0.2.10",
                keep_third_party_pcie_cooling_response_state_on_exit=True,
            ),
        )
        restored, created = self._run_restore(
            configs, {"a": HostState(pcie_cooling_disabled=True)}
        )
        self.assertEqual(restored, [])
        self.assertEqual(created, [])


if __name__ == "__main__":
    unittest.main()
