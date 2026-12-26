"""Checks how YouTube pages are read, on small made-up pages. Run: python3 test_youtube.py"""
import unittest

import youtube


def lockup(vid, title, badge, kind="VIDEO"):
    return {"lockupViewModel": {
        "contentId": vid, "contentType": "LOCKUP_CONTENT_TYPE_" + kind,
        "contentImage": {"x": [{"thumbnailBadgeViewModel": {"text": badge}}]},
        "metadata": {"lockupMetadataViewModel": {
            "title": {"content": title},
            "metadata": {"rows": [{"text": {"content": "Some Channel"}}]}}}}}


class Pages(unittest.TestCase):
    def test_feed_keeps_only_what_can_be_watched(self):
        page = {"contents": [lockup("aaaaaaaaaaa", "One", "10:01"), lockup("aaaaaaaaaaa", "One", "10:01"),
                             lockup("bbbbbbbbbbb", "Soon", "Upcoming"), lockup("ccccccccccc", "Now", "LIVE"),
                             lockup("PLx", "A list", "5 videos", "PLAYLIST"), {"shortsLockupViewModel": {"contentId": "s"}}]}
        self.assertEqual([v["id"] for v in youtube.videos(page)], ["aaaaaaaaaaa", "ccccccccccc"])
        self.assertEqual(youtube.videos(page)[0], {"id": "aaaaaaaaaaa", "title": "One", "by": "Some Channel", "secs": 601})

    def test_playlist_skips_private_and_deleted_videos(self):
        row = lambda i, **k: {"playlistVideoRenderer": {"videoId": i, "title": {"runs": [{"text": "T" + i}]}, **k}}
        page = [row("1", isPlayable=True), row("2")]
        self.assertEqual(youtube.videos(page), [{"id": "1", "title": "T1", "by": "", "secs": 0}])
        self.assertEqual([youtube.seconds(c) for c in ("0:59", "1:02:03", "LIVE", "")], [59, 3723, 0, 0])

    def test_pasted_sources(self):
        pl, uc = "PL" + "a" * 32, "UC" + "b" * 22
        for text, key in ((pl, pl), ("https://www.youtube.com/watch?v=x&list=%s&index=2" % pl, pl),
                          ("https://youtube.com/channel/%s/videos" % uc, uc), ("https://www.youtube.com/@some.one/featured", "@some.one"),
                          (" @someone", "@someone")):
            self.assertEqual(youtube.parse_source(text.strip()), key)
        for bad in ("", "home", "https://evil.com/", "PL../../account", "https://youtu.be/dQw4w9WgXcQ"):
            with self.assertRaises(ValueError):
                youtube.parse_source(bad)


class Reader(unittest.TestCase):
    MINE = {"signed_in": True, "data": {"x": [lockup("PLa", "Mine", "", "PLAYLIST"), lockup("PLb", "Mine", "", "PLAYLIST"),
                                              lockup("RDx", "Mix", "", "PLAYLIST")]}}

    def test_the_tv_is_asked_once_and_lists_get_different_names(self):
        r = youtube.YouTube()
        with self.assertRaises(youtube.NeedPage) as need:
            r.lists()
        self.assertEqual(str(need.exception), "/feed/playlists")
        self.assertEqual([x["name"] for x in r.lists(self.MINE)["lists"]], ["Subscriptions", "For you", "Mine", "Mine 2"])
        self.assertEqual(len(r.lists()["lists"]), 4)  # fresh, so the TV is not asked again

    def test_without_the_extension_public_lists_still_load(self):
        r = youtube.YouTube()
        r._signed_out = lambda path: {"signed_in": False, "data": {"x": [lockup("aaaaaaaaaaa", "One", "10:01")]}}
        self.assertEqual(r.lists({}), {"signed_in": False, "lists": []})
        self.assertEqual(len(r.videos("PL" + "a" * 32, {})["videos"]), 1)

    def test_related_videos_are_asked_for_signed_out_and_only_by_video_id(self):
        r, asked = youtube.YouTube(), []
        r._signed_out = lambda path: asked.append(path) or {"signed_in": False, "data": {"x": [lockup("bbbbbbbbbbb", "Two", "3:00")]}}
        self.assertEqual([v["id"] for v in r.related("aaaaaaaaaaa")["videos"]], ["bbbbbbbbbbb"])
        for bad in ("", "short", "aaaaaaaaaaa&x=1", "../../account"):
            with self.assertRaises(ValueError):
                r.related(bad)
        self.assertEqual(asked, ["/watch?v=aaaaaaaaaaa"])

    def test_a_failed_refresh_keeps_the_last_good_list(self):
        r = youtube.YouTube()
        good = r.lists(self.MINE)
        r.cache = {k: (0, page) for k, (_, page) in r.cache.items()}  # long expired
        r._signed_out = lambda path: {"signed_in": False, "data": {}}
        self.assertEqual(r.lists({}), good)

        def offline(path):
            raise OSError("no internet")
        r._signed_out = offline
        self.assertEqual(r.lists({}), good)


if __name__ == "__main__":
    unittest.main()
