"""Checks the PC volume buttons with wpctl faked. Run: python3 test_volume.py"""
import subprocess
import unittest
from unittest import mock

import server


class PcVolume(unittest.TestCase):
    def press(self, returncode=0, out="Volume: 0.29\n"):
        run = mock.Mock(return_value=subprocess.CompletedProcess([], returncode, out, "Could not connect to PipeWire"))
        with mock.patch.object(server.subprocess, "run", run), mock.patch.object(server, "retro_tab", lambda: None):
            return server.pc_volume("5%+"), run

    def test_works_without_a_tv_tab_and_never_exceeds_100(self):
        (code, body), run = self.press()
        self.assertEqual((code, body["result"]), (200, "PC volume 29%"))
        self.assertEqual(run.call_args_list[0].args[0], ["wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", "5%+"])

    def test_muted_is_reported(self):
        self.assertEqual(self.press(out="Volume: 0.29 [MUTED]\n")[0][1]["result"], "PC volume 29% (muted)")

    def test_stopped_audio_is_an_error_and_nothing_restarts_it(self):
        (code, body), run = self.press(returncode=2, out="")
        self.assertEqual(code, 503)
        self.assertIn("error", body)
        self.assertEqual(run.call_count, 1)


if __name__ == "__main__":
    unittest.main()
