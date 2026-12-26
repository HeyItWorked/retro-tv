"""Reads the user's YouTube lists for the TV's YouTube section. Read-only: it only ever GETs YouTube pages.

The TV page fetches them through the youtube-ext extension in Brave, so the browser's own sign-in applies and no
cookie or password ever reaches the hub. Without the extension, public playlists and channels still load.
"""
import json
import re
import threading
import time
import urllib.request

FEEDS = {"subs": ("Subscriptions", "/feed/subscriptions"), "home": ("For you", "/")}
KEEP = 600  # seconds a fetched list stays fresh

class NeedPage(Exception):
    """The TV page has to fetch this YouTube path and send it in."""


def list_path(key):
    """The YouTube page behind a list key. Raises ValueError for anything that is not a list."""
    if key in FEEDS:
        return FEEDS[key][1]
    if re.fullmatch(r"@[\w.-]{3,30}", key):
        return "/%s/videos" % key
    if re.fullmatch(r"UC[\w-]{22}", key):
        return "/channel/%s/videos" % key
    if re.fullmatch(r"WL|LL|(PL|UU|OL|FL)[\w-]{10,60}", key):
        return "/playlist?list=" + key
    raise ValueError("not a YouTube playlist or channel")


def parse_source(text):
    """List key from whatever was pasted: a playlist or channel link, a playlist or channel ID, or an @handle."""
    m = (re.search(r"[?&]list=([\w-]+)", text) or re.search(r"(?:^|/)(@[\w.-]+)", text)
         or re.search(r"/channel/(UC[\w-]{22})", text) or re.fullmatch(r"\s*([\w-]+)\s*", text))
    key = m[1] if m else ""
    if key in FEEDS:
        key = ""
    list_path(key)
    return key


def find(node, *names):
    """Every value stored under one of these names, in page order."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k in names:
                yield k, v
            else:
                yield from find(v, *names)
    elif isinstance(node, list):
        for v in node:
            yield from find(v, *names)


def text(node):
    """The first text inside a title-like node."""
    for _, v in find(node, "content", "text", "simpleText"):
        found = v if isinstance(v, str) else text(v)
        if found:
            return found
    return ""


def seconds(clock):
    """'1:02:03' -> 3723. 0 when there is no length, as on a live stream."""
    if not re.fullmatch(r"\d+(:\d\d)+", clock):
        return 0
    n = 0
    for part in clock.split(":"):
        n = n * 60 + int(part)
    return n


def videos(data):
    """Playable videos on a page. Shorts, adverts, private and not yet aired videos are left out."""
    out = {}
    for kind, v in find(data, "lockupViewModel", "playlistVideoRenderer"):
        if kind == "playlistVideoRenderer":
            vid, title, by, ok = v.get("videoId"), text(v.get("title")), text(v.get("shortBylineText")), v.get("isPlayable")
            length = text(v.get("lengthText"))
        else:
            meta = v.get("metadata", {}).get("lockupMetadataViewModel", {})
            vid, title, by = v.get("contentId"), text(meta.get("title")), text(meta.get("metadata"))
            badges = [str(b.get("text")) for _, b in find(v.get("contentImage"), "thumbnailBadgeViewModel")]
            length = next((b for b in badges if seconds(b)), "")
            ok = v.get("contentType") == "LOCKUP_CONTENT_TYPE_VIDEO" and any(re.match(r"\d+:|LIVE", b) for b in badges)
        if ok and vid and vid not in out:
            out[vid] = {"id": vid, "title": title, "by": by, "secs": seconds(length)}
    return list(out.values())


def playlists(data):
    """[(key, name)] of the playlists page. Mixes are skipped: YouTube makes them up while you watch."""
    out = []
    for _, v in find(data, "lockupViewModel"):
        key = str(v.get("contentId"))
        if v.get("contentType") == "LOCKUP_CONTENT_TYPE_PLAYLIST" and not key.startswith("RD"):
            out.append((key, text(v.get("metadata", {}).get("lockupMetadataViewModel", {}).get("title"))))
    return out


class YouTube:
    def __init__(self):
        self.lock = threading.Lock()
        self.cache = {}

    def _page(self, path, sent):
        """sent: what the TV page fetched, {} if it has no extension, None if it was not asked yet."""
        with self.lock:
            hit = self.cache.get(path)
            if hit and time.time() - hit[0] < KEEP:
                return hit[1]
            if sent is None:
                raise NeedPage(path)
            try:
                page = sent or self._signed_out(path)
            except (OSError, ValueError):
                if hit:
                    return hit[1]
                raise
            if hit and hit[1]["signed_in"] and not page["signed_in"]:
                return hit[1]  # signed out or no extension: an older list beats an empty TV
            if page["data"] and (page["signed_in"] or not path.startswith("/feed/")):
                self.cache[path] = (time.time(), page)
            return page

    def _signed_out(self, path):
        req = urllib.request.Request("https://www.youtube.com" + path, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en"})
        with urllib.request.urlopen(req, timeout=15) as r:
            m = re.search(r"var ytInitialData = (\{.*?\});</script>", r.read().decode("utf-8"), re.S)
        return {"signed_in": False, "data": json.loads(m[1]) if m else {}}

    def lists(self, sent=None):
        page = self._page("/feed/playlists", sent)
        found = [(k, FEEDS[k][0]) for k in FEEDS] + playlists(page["data"]) if page["signed_in"] else []
        names, out = set(), []
        for key, name in found:
            label, n = name, 1
            while label in names:  # the phone picks a list by its name
                n += 1
                label = "%s %d" % (name, n)
            names.add(label)
            out.append({"key": key, "name": label})
        return {"signed_in": page["signed_in"], "lists": out}

    def videos(self, key, sent=None):
        # shortcut: only the first page of a list (up to 100 videos); follow YouTube's continuation tokens if that is too short
        data = self._page(list_path(key), sent)["data"]
        name = next((v.get("title") for _, v in find(data, "playlistMetadataRenderer", "channelMetadataRenderer")), key)
        return {"name": name, "videos": videos(data)}

    def related(self, vid):
        """What YouTube suggests next to a video. Asked signed out, so nothing lands in the account's history."""
        if not re.fullmatch(r"[\w-]{11}", vid):
            raise ValueError("not a YouTube video")
        return {"videos": videos(self._signed_out("/watch?v=" + vid)["data"])}
