"""Tests for the independent state machine, without requiring Home Assistant."""

import asyncio
import importlib
import sys
import types
import unittest
from pathlib import Path

from virtual_time import VirtualLoop

package = types.ModuleType("bpc_test")
package.__path__ = [
    str(
        Path(__file__).resolve().parents[1]
        / "custom_components"
        / "button_press_controller"
    )
]
sys.modules["bpc_test"] = package
module = importlib.import_module("bpc_test.button_controller")
Button = module.Button
Settings = module.Settings

T0 = "2026-01-01T00:00:00+00:00"
T1 = "2026-01-01T00:00:01+00:00"
T2 = "2026-01-01T00:00:02+00:00"
T3 = "2026-01-01T00:00:03+00:00"
T4 = "2026-01-01T00:00:04+00:00"


class ButtonTests(unittest.IsolatedAsyncioTestCase):
    loop_factory = VirtualLoop

    def setUp(self):
        self.events = []
        self.buttons = []

    def button(self, **kwargs):
        button = Button(
            "event.button", Settings(**kwargs), lambda *event: self.events.append(event)
        )
        button.baseline(T0)
        self.buttons.append(button)
        return button

    async def asyncTearDown(self):
        tasks = [task for b in self.buttons if (task := b.stop("test")) is not None]
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    async def test_normalization_and_duplicate_ordering(self):
        button = self.button()
        button.process(T0, T1, "multi_press_1")
        button.process(T1, T2, "multi_press_2")
        button.process(T2, T3, "multi_press_3")
        button.process(T3, T3, "multi_press_3")
        button.process(T3, T1, "multi_press_1")
        button.process(T3, T4, "invalid")
        self.assertEqual(
            [e[1] for e in self.events],
            ["single_press", "double_press", "triple_press"],
        )
        self.assertEqual(button.ignored_events, 3)
        self.assertEqual(button.state, "IDLE")

    async def test_standard_button_events_and_multi_press_count(self):
        button = self.button()
        button.process(T0, T1, "single_press")
        button.process(T1, T2, "multi_press", 2)
        button.process(T2, T3, "multi_press", 3)
        button.process(T3, T4, "multi_press", 4)
        self.assertEqual(
            [event[1] for event in self.events],
            ["single_press", "double_press", "triple_press"],
        )
        self.assertEqual(button.ignored_events, 1)

    async def test_fixed_count_and_release(self):
        button = self.button(mode="fixed", interval=0.05, max_repeats=2, timeout=1)
        button.process(T0, T1, "long_press")
        await asyncio.sleep(0.3)
        self.assertEqual(
            [e[1] for e in self.events],
            ["long_press_start", "long_press_repeat", "long_press_repeat"],
        )
        self.assertEqual(button.last_abort_reason, "max_repeats")
        button.process(T1, T2, "long_release")
        await asyncio.sleep(0.15)
        self.assertEqual(self.events[-1], ("event.button", "long_press_end", 2))
        self.assertEqual(button.state, "IDLE")

    async def test_until_release_stops_and_count_is_not_limited(self):
        button = self.button(
            mode="until_release", interval=0.05, max_repeats=1, timeout=1
        )
        button.process(T0, T1, "long_press")

        async def wait_for_repeats():
            while button.repeat_count <= 1:
                await asyncio.sleep(0.05)

        await asyncio.wait_for(wait_for_repeats(), timeout=0.8)
        button.process(T1, T2, "long_release")
        count = len(self.events)
        await asyncio.sleep(0.15)
        self.assertEqual(len(self.events), count)
        self.assertGreater(self.events[-1][2], 1)

    async def test_limited_timeout_and_missing_release(self):
        button = self.button(
            mode="until_release_limited", interval=0.05, max_repeats=100, timeout=0.2
        )
        button.process(T0, T1, "long_press")
        await asyncio.sleep(0.4)
        count = len(self.events)
        await asyncio.sleep(0.15)
        self.assertEqual(len(self.events), count)
        self.assertEqual(button.last_abort_reason, "timeout")
        self.assertEqual(button.state, "IDLE")
        button.process(T1, T2, "long_release")
        self.assertEqual(len(self.events), count)

    async def test_limited_mode_respects_count(self):
        button = self.button(
            mode="until_release_limited", interval=0.05, max_repeats=1, timeout=1
        )
        button.process(T0, T1, "long_press")
        await asyncio.sleep(0.25)
        self.assertEqual(button.repeat_count, 1)
        self.assertEqual(button.last_abort_reason, "max_repeats")

    async def test_simultaneous_buttons_are_independent(self):
        first = self.button(mode="until_release", interval=0.05)
        second = self.button(mode="until_release", interval=0.05)
        first.entity_id = "event.first"
        second.entity_id = "event.second"
        first.process(T0, T1, "long_press")
        second.process(T0, T1, "long_press")
        await asyncio.sleep(0.2)
        first.process(T1, T2, "long_release")
        before = second.repeat_count
        await asyncio.sleep(0.2)
        self.assertGreater(second.repeat_count, before)
        self.assertEqual(first.state, "IDLE")
        self.assertEqual(second.state, "HOLDING")

    async def test_reconnect_baseline_and_out_of_order(self):
        button = self.button(mode="until_release", interval=0.05)
        button.process(T0, T1, "long_press")
        button.process(T1, "unavailable", None)
        self.assertEqual(button.last_abort_reason, "connection_lost")
        button.process("unavailable", T1, "long_press")
        button.process(T1, T0, "multi_press_1")
        button.process(T0, T2, "multi_press_2")
        self.assertEqual(
            [e[1] for e in self.events], ["long_press_start", "double_press"]
        )

    async def test_startup_snapshot_not_replayed(self):
        button = self.button()
        button.process(T0, T0, "multi_press_1")
        button.process(T0, T1, "multi_press_1")
        self.assertEqual(len(self.events), 1)
        self.assertEqual(self.events[0][1], "single_press")

    async def test_new_press_cancels_hold(self):
        button = self.button(mode="until_release", interval=0.05)
        button.process(T0, T1, "long_press")
        button.process(T1, T2, "multi_press_1")
        await asyncio.sleep(0.2)
        self.assertEqual(
            [e[1] for e in self.events], ["long_press_start", "single_press"]
        )
        self.assertEqual(button.last_abort_reason, "new_press")
