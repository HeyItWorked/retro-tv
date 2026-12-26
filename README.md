# Old TV

An old TV set on your PC, channel-surfed from your phone. Seven decades of 24/7 channels (50s to 10s, from myretrotvs.com), plus a YouTube section that plays **your own** subscriptions, "For you" feed and playlists on the same set. Nothing about your account is stored: the TV reads YouTube through the browser you are already signed into.

## Needs

- Linux desktop on X11 (uses `wmctrl`, `xdotool`, `xrandr`, `wpctl`, `systemd --user`)
- Python 3.10+, `curl`
- A Chromium browser: Brave, Google Chrome or Chromium
- Phone on the same Wi-Fi

Debian/Ubuntu/Mint: `sudo apt install wmctrl xdotool x11-xserver-utils pipewire-bin curl`

## Install

```sh
git clone https://github.com/HeyItWorked/retro-tv.git ~/tv-hub
~/tv-hub/install.sh
```

This adds an **Old TV** launcher (app menu + desktop) and starts the hub at login so the phone remote is always reachable.

### Add your YouTube account (once)

There is no login in the TV itself. It uses the YouTube sign-in of the browser that opens the set (the first of Brave, Chrome, Chromium found on the PC, in its default profile), read through a tiny extension:

1. In that browser, go to https://www.youtube.com and sign in with the Google account you want on the TV.
2. Open `brave://extensions` (or `chrome://extensions`) and turn on **Developer mode** (top right).
3. Click **Load unpacked** and pick the `youtube-ext` folder of this repo.
4. Open the Old TV, press **YouTube** on the phone remote: your Subscriptions, For you and playlists appear as channels.

To switch accounts, sign out/in on youtube.com in that browser and press YouTube again. The extension only reads list pages (subscriptions, feed, playlists, channels), only for the TV page on `localhost:8765`, and nothing is stored outside the browser. Without it, public playlists and channels still work.

## Use

- Click **Old TV** (or run `./start.sh tv`). Click the set once to switch it on: the browser keeps a page silent until you touch it.
- Phone remote: `http://<pc-name>.local:8765` (or `http://<pc-ip>:8765`). The hub prints the exact address when it starts.
- Remote: power, channel up/down, menu, decade and YouTube section, category/year filters, PC volume, screen dimming, fullscreen, close, and a sleep timer that pauses, mutes, switches Bluetooth off and powers the PC down.
- **For you** never runs out: near the end of YouTube's own picks it adds videos related to them, and it skips what already played on this TV. When a video ends the next one starts, and the finished one leaves the channels.
- Keys on the PC: `+`/`-` PC volume, `F11` fullscreen.

## Hacking

```sh
python3 test_local_tv.py && python3 test_youtube.py && python3 test_volume.py && python3 test_sleep_off.py
```

`server.py` is the hub (port 8765). `/tv/<decade>/` serves the set live from the site with its code untouched; `tv.js` links the page to the hub; `youtube.js` replaces the site's channel code in the YouTube section; `remote.html` is the phone page.
