<h1 align="center">
  <img src=".github/assets/logo.svg" alt="" width="72" valign="middle" /> Old TV
</h1>

<p align="center">
  <strong>A retro TV set on your PC. Your phone is the remote.</strong><br/>
  Flip through seven decades of 24/7 channels, or let the same old set play <em>your own</em> YouTube.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat&logo=python&logoColor=white" alt="Python 3.10 or newer" />
  <img src="https://img.shields.io/badge/pip%20install-nothing-3cb44b?style=flat" alt="No pip packages needed" />
  <img src="https://img.shields.io/badge/Linux-X11-f2d02c?style=flat&logo=linux&logoColor=black" alt="Linux on X11" />
  <img src="https://img.shields.io/badge/Brave%20%C2%B7%20Chrome%20%C2%B7%20Chromium-29c5d6?style=flat&logo=googlechrome&logoColor=white" alt="Brave, Chrome or Chromium" />
  <img src="https://img.shields.io/badge/YouTube-your%20own%20feed-e0352b?style=flat&logo=youtube&logoColor=white" alt="Plays your own YouTube feed" />
</p>

<p align="center">
  <img src=".github/assets/hero.webp" alt="Channel surfing through seven TV sets, from a wooden 1950s cabinet to a 2010s flat screen, with static between channels" width="880" />
</p>

<p align="center">
  <a href="#-install"><strong>Install</strong></a> &nbsp;·&nbsp;
  <a href="#-pick-your-decade"><strong>The sets</strong></a> &nbsp;·&nbsp;
  <a href="#-your-phone-is-the-remote"><strong>Phone remote</strong></a> &nbsp;·&nbsp;
  <a href="#-your-youtube-on-an-old-tv"><strong>YouTube</strong></a>
</p>

<img src=".github/assets/bars.svg" alt="" width="100%" height="6" />

## 📺 Pick Your Decade

Every decade has its own set and its own channels: cartoons, commercials, news, music, game shows and more.

<table>
<tr>
<td align="center" width="25%"><img src=".github/assets/50s.webp" alt="1950s wooden cabinet TV" /><br/><strong>1950s</strong></td>
<td align="center" width="25%"><img src=".github/assets/60s.webp" alt="1960s TV with silver dials" /><br/><strong>1960s</strong></td>
<td align="center" width="25%"><img src=".github/assets/70s.webp" alt="1970s orange and cream TV" /><br/><strong>1970s</strong></td>
<td align="center" width="25%"><img src=".github/assets/80s.webp" alt="1980s chrome TV" /><br/><strong>1980s</strong></td>
</tr>
<tr>
<td align="center"><img src=".github/assets/90s.webp" alt="1990s silver tube TV" /><br/><strong>1990s</strong></td>
<td align="center"><img src=".github/assets/00s.webp" alt="2000s widescreen TV" /><br/><strong>2000s</strong></td>
<td align="center"><img src=".github/assets/10s.webp" alt="2010s flat screen TV" /><br/><strong>2010s</strong></td>
<td align="center">📡<br/><strong>+ YouTube</strong><br/>on any of them</td>
</tr>
</table>

| | |
|:---:|---|
| 📼 | **Looks like a tube.** Scanlines, a warm picture, static between channels and a green on-screen display. Too much? *Plain picture* turns the tube effects off. |
| 🎛️ | **Feels like a TV.** Turn the dials, flip the channels, and see what's on. No thumbnails, no scrolling. |
| 🌙 | **Falls asleep with you.** The sleep timer pauses, mutes, switches Bluetooth off and shuts the PC down. |

## 📱 Your Phone Is the Remote

No app to install. Open a web page on the same Wi-Fi and start flipping.

<p align="center">
  <img src=".github/assets/remote.webp" alt="The phone remote: power, channel and volume buttons, decades, categories, brightness and the sleep timer" width="820" />
</p>

## 🍿 Your YouTube, on an Old TV

Your subscriptions, playlists and **For you** feed become channels.

- 📡 **Already on.** Like broadcast TV, a channel was running before you got there, so you land in the middle of it.
- ♾️ **For you never runs out.** Near the end of YouTube's own picks it adds videos related to them.
- 🚫 **No reruns.** It skips what already played on this TV. When a video ends the next one starts, and the finished one leaves the channels.
- 🔒 **No login in the TV.** It reads your lists through the browser you are already signed into, and nothing is stored outside that browser.

## 🚀 Install

```sh
sudo apt install wmctrl xdotool x11-utils x11-xserver-utils wireplumber curl   # Debian, Ubuntu, Mint
git clone https://github.com/HeyItWorked/retro-tv.git ~/tv-hub
~/tv-hub/install.sh
```

1. Click **Old TV** in your app menu or on your desktop, then click the set once to switch it on.
2. On your phone, on the same Wi-Fi, open the link the TV shows before you switch it on. It looks like `my-pc.local:8765`.

> [!TIP]
> The short link does not open? Some phones and routers cannot find `.local` names. Use the second one the TV shows, like `192.168.1.50:8765`. Your router may change that one some day, so check the TV again if it stops working.

You need a Linux desktop on X11 with `systemd`, Python 3.10+, and Brave, Chrome or Chromium. The hub starts at login, so the remote is always ready.

> [!NOTE]
> The remote has no password: anyone on your Wi-Fi can change your channel, or start the sleep timer. Use it on a network you trust.

<details>
<summary><strong>Add your YouTube account</strong> (once)</summary>
<br/>

The TV uses the YouTube sign-in of the browser that opens the set: the first of Brave, Chrome, Chromium found on the PC, in its default profile. A tiny extension reads your lists.

1. In that browser, sign in at https://www.youtube.com with the account you want on the TV.
2. Open `brave://extensions` (or `chrome://extensions`) and turn on **Developer mode** (top right).
3. Click **Load unpacked** and pick the `youtube-ext` folder of this repo.
4. Open the Old TV and press **YouTube** on the phone remote.

To switch accounts, sign out and in on youtube.com in that browser, then press YouTube again. The extension only reads list pages (subscriptions, feed, playlists, channels), and only for the TV page on `localhost:8765`. Without it, public playlists and channels still work: paste a link on the remote.

</details>

<details>
<summary><strong>Everything the remote and keyboard can do</strong></summary>
<br/>

- **Remote:** power, channel up/down, menu, decade and YouTube section, category and year filters, PC volume, screen dimming, fullscreen, close, sleep timer.
- **Keyboard:** `+`/`-` PC volume, `F11` fullscreen.
- **Terminal:** `./start.sh tv` opens the set.

</details>

## 🔧 How It Works

```mermaid
flowchart LR
  P["📱 Phone remote"] -- Wi-Fi --> H["🐍 server.py<br/>the hub, port 8765"]
  H --> T["📺 TV page<br/>tv.js"]
  R["🌐 myretrotvs.com"] -- decades --> H
  Y["▶️ YouTube"] -- your lists --> E["🧩 youtube-ext"] --> T
```

`/tv/<decade>/` serves the set live from the site with its code untouched, and `tv.js` links the page to the hub. `youtube.js` replaces the site's channel code in the YouTube section. `remote.html` is the phone page.

```sh
python3 test_local_tv.py && python3 test_youtube.py && python3 test_volume.py && python3 test_sleep_off.py
```

<img src=".github/assets/bars.svg" alt="" width="100%" height="6" />

## 🎬 Credits

The TV sets and the decade channels come from [myretrotvs.com](https://www.myretrotvs.com). This project is not affiliated with it or with YouTube.

The screens in these pictures show stand-in footage: *A Trip to the Moon* (Georges Méliès, 1902) and NASA film of Apollo 11 and STS-1, all public domain, plus [Big Buck Bunny](https://peach.blender.org) and [Sintel](https://durian.blender.org), © Blender Foundation, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/).
