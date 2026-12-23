"""Checks the sleep sequence with every command faked. Run: python3 test_sleep_off.py"""
import subprocess
import unittest
from unittest import mock

import sleep_off

PLAYERS = "org.mpris.MediaPlayer2.brave.instance1 1 brave\norg.mpris.MediaPlayer2.celluloid 2 celluloid\n"
AUDIO = "UUID: Audio Sink (0000110b-0000-1000-8000-00805f9b34fb)"


class SleepSequence(unittest.TestCase):
    def fire(self, dry=False, audio_state="inactive\n", broken=()):
        """Run the sequence for real or dry; return every command that changes something, in order."""
        done = []
        reads = {
            "busctl --user list": PLAYERS,
            "systemctl --user is-active": audio_state,
            "pactl list": "56\tspeakers\n616\theadset\n",
            "bluetoothctl devices": "Device AA:AA Headset\nDevice BB:BB Mouse\n",
            "bluetoothctl info AA:AA": AUDIO,
            "bluetoothctl info BB:BB": "UUID: Human Interface Device",
        }

        def run(cmd, **kw):
            line = " ".join(cmd)
            for prefix, out in reads.items():
                if line.startswith(prefix):
                    return subprocess.CompletedProcess(cmd, 0, out, "")
            done.append(line)
            if any(b in line for b in broken):
                raise subprocess.TimeoutExpired(cmd, 1)
            return subprocess.CompletedProcess(cmd, 0, "", "")

        def bridge(*args):
            if "Howler" in args[-1]:
                done.append("mute site sounds")
            return subprocess.CompletedProcess(args, 0, "visible\n", "")

        with mock.patch.object(sleep_off.subprocess, "run", run), \
                mock.patch.object(sleep_off, "DRY", dry), \
                mock.patch.object(sleep_off.server, "site_tab", lambda: {"id": 1}), \
                mock.patch.object(sleep_off.server, "bridge", bridge), \
                mock.patch.object(sleep_off.server, "remote_click", lambda c, tab: done.append("TV " + c)), \
                mock.patch.object(sleep_off, "app_tv_off", lambda: False), \
                mock.patch("builtins.print"):
            sleep_off.main()
        return done

    def test_order(self):
        self.assertEqual(self.fire(), [
            "mute site sounds",
            "TV POWER",
            "busctl --user call org.mpris.MediaPlayer2.celluloid /org/mpris/MediaPlayer2 org.mpris.MediaPlayer2.Player Pause",
            "systemctl --user stop " + " ".join(sleep_off.AUDIO_UNITS),
            "bluetoothctl disconnect AA:AA",
            "systemctl --no-ask-password poweroff",
        ])

    def test_dry_run_changes_nothing(self):
        self.assertEqual(self.fire(dry=True), [])

    def test_audio_that_will_not_stop_is_muted_before_bluetooth(self):
        done = self.fire(audio_state="inactive\nactive\n")
        self.assertLess(done.index("pactl set-sink-mute 616 1"), done.index("bluetoothctl disconnect AA:AA"))
        self.assertIn("pactl set-sink-mute 56 1", done)

    def test_failures_still_reach_poweroff(self):
        done = self.fire(broken=("busctl", "stop", "disconnect"))
        self.assertEqual(done[-1], "systemctl --no-ask-password poweroff")


if __name__ == "__main__":
    unittest.main()
