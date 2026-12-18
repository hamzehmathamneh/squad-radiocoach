import unittest

import numpy as np

from listener import BLOCK, RATE, CallRecorder, Listener
from settings import Settings

BLOCKS_PER_SECOND = RATE / BLOCK


def hold(recorder, key, seconds):
    out = []
    for _ in range(round(seconds * BLOCKS_PER_SECOND)):
        call = recorder.feed(np.zeros(BLOCK, np.float32), key)
        if call:
            out.append(call)
    return out


class Recorder(unittest.TestCase):
    def test_a_held_key_gives_one_call_with_lead_in_and_tail(self):
        r = CallRecorder()
        calls = hold(r, None, 1) + hold(r, "B", 2) + hold(r, None, 1)
        self.assertEqual([k for k, _ in calls], ["B"])
        self.assertAlmostEqual(len(calls[0][1]) / RATE, 2.55, delta=0.1)

    def test_taps_and_silence_give_nothing(self):
        r = CallRecorder()
        self.assertEqual(hold(r, None, 1) + hold(r, "V", 0.2) + hold(r, None, 1), [])

    def test_very_long_hold_is_cut_off(self):
        r = CallRecorder()
        calls = hold(r, "G", 21)
        self.assertEqual(len(calls), 1)


    def test_a_tap_counts_only_on_f8_and_f9(self):
        r = CallRecorder(tap_keys=("F8", "F9"))
        self.assertEqual(hold(r, "F8", 0.2) + hold(r, None, 1), [("F8", None)])
        self.assertEqual(hold(r, "V", 0.2) + hold(r, None, 1), [])
        [(key, audio)] = hold(r, "F8", 1) + hold(r, None, 1)
        self.assertEqual((key, audio is None), ("F8", False))


class Focus(unittest.TestCase):
    def held(self, title, down="B", **kw):
        s = Settings(keys={"V": "LOCAL", "B": "SQUAD", "G": "COMMAND"}, **kw)
        return Listener(s, None, key_down=lambda k: k == down, title=lambda: title).held_key()

    def test_keys_count_only_in_the_game(self):
        self.assertEqual(self.held("Squad  "), "B")
        self.assertIsNone(self.held("Discord"))
        self.assertEqual(self.held("Squad", down="F8"), "F8")
        self.assertEqual(self.held("Squad", down="F9"), "F9")
        self.assertIsNone(self.held("Discord", down="F9"))
        self.assertIsNone(self.held("Discord", down="F8"))
        self.assertEqual(self.held("Discord", only_when_game_is_active=False), "B")


if __name__ == "__main__":
    unittest.main()
