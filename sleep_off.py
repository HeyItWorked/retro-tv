#!/usr/bin/env python3
"""Sleep sequence, started by the tvhub-sleep systemd timer: pause -> silence -> Bluetooth off -> power off.

--dry prints the plan using the real devices and players, and changes nothing.
"""
import json
import re
import subprocess
import sys
import urllib.request

import server

# Sockets first: otherwise any client that reconnects would start the audio server again.
AUDIO_UNITS = [
    "pipewire.socket", "pipewire-pulse.socket",
    "filter-chain.service", "pipewire-pulse.service", "wireplumber.service", "pipewire.service",
]
BT_AUDIO_UUIDS = ("0000110b-", "00001108-", "0000111e-")  # audio sink, headset, handsfree
DRY = False


def read(*cmd):
    """Run a command that only looks. Returns its output, or '' if it fails."""
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def act(*cmd, timeout=15):
    """Run a command that changes something. A failure is logged and never stops the sequence."""
    print(("DRY " if DRY else "RUN ") + " ".join(cmd), flush=True)
    if DRY:
        return True
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as e:
        print("  failed: %s" % e, flush=True)
        return False
    if r.returncode:
        print("  failed: %s" % (r.stderr or r.stdout).strip()[:200], flush=True)
    return r.returncode == 0


def app_tv_off():
    """The TV app is linked to the hub process, so ask the hub. False if the hub is down or the app is off or closed."""
    req = urllib.request.Request(
        "http://127.0.0.1:%d/api/tvoff%s" % (server.PORT, "?dry=1" if DRY else ""), headers={"X-Hub": "1"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)["was_on"]
    except (OSError, ValueError, KeyError):
        return False


def pause_tv():
    for name, off in (("app", app_tv_off), ("site tab", lambda: server.tv_off(server.site_tab(), DRY))):
        done = off()
        print("%sTV %s: %s" % ("DRY " if DRY and done else "", name, "muted, POWER pressed" if done else "not playing"), flush=True)


def pause_players():
    for name in re.findall(r"^org\.mpris\.MediaPlayer2\.\S+", read("busctl", "--user", "list", "--no-legend"), re.M):
        # Brave's media key pauses the TV clip, which starts the static; silence() covers its other tabs.
        if ".brave." not in name:
            act("busctl", "--user", "call", name, "/org/mpris/MediaPlayer2",
                "org.mpris.MediaPlayer2.Player", "Pause", timeout=5)


def silence():
    """Stop the audio servers: no sound can play or move to the speakers. They start again at next boot."""
    act("systemctl", "--user", "stop", *AUDIO_UNITS)
    if DRY:
        return
    states = read("systemctl", "--user", "is-active", *AUDIO_UNITS).split()
    if not states or not set(states) <= {"inactive", "failed", "unknown"}:
        print("audio still running, muting every output instead", flush=True)
        for line in read("pactl", "list", "short", "sinks").splitlines():
            act("pactl", "set-sink-mute", line.split("\t")[0], "1", timeout=5)


def disconnect_bluetooth():
    for mac in re.findall(r"^Device (\S+)", read("bluetoothctl", "devices", "Connected"), re.M):
        if any(u in read("bluetoothctl", "info", mac) for u in BT_AUDIO_UUIDS):
            act("bluetoothctl", "disconnect", mac)


def main():
    for step in (pause_tv, pause_players, silence, disconnect_bluetooth):
        try:
            step()
        except Exception as e:  # nobody is awake to retry: a broken step must not leave the PC on
            print("%s failed: %r" % (step.__name__, e), flush=True)
    act("systemctl", "--no-ask-password", "poweroff")


if __name__ == "__main__":
    DRY = "--dry" in sys.argv[1:]
    main()
