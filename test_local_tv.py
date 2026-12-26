"""Checks the link between the hub and the /tv app page. Run: python3 test_local_tv.py"""
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

import server


def page(tv, client, answer, section="80s"):
    """A stand-in for tv.js: says hello, then answers every job until it is replaced."""
    def loop():
        msg = {"client": client, "hello": True, "section": section, "set": "80s", "title": client}
        while True:
            job = tv.poll(msg)
            if "replaced" in job:
                return
            msg = {"client": client, "id": job["id"], **answer(job["js"])} if job else {"client": client}
    t = threading.Thread(target=loop, daemon=True)
    t.start()
    with tv.cond:
        assert tv.cond.wait_for(lambda: tv.client == client and tv.waiting, 2)
    return t


class Link(unittest.TestCase):
    def setUp(self):
        self.tv = server.LocalTv()

    def test_no_page_means_no_tab(self):
        self.assertIsNone(self.tv.tab())

    def test_script_goes_out_and_the_result_comes_back(self):
        page(self.tv, "a", lambda js: {"ok": True, "out": js.upper()})
        self.assertEqual(self.tv.tab()["section"], "80s")
        self.assertEqual([self.tv.run("one").stdout, self.tv.run("two").stdout], ["ONE", "TWO"])

    def test_page_error_is_a_failed_command(self):
        page(self.tv, "a", lambda js: {"ok": False, "out": "boom"})
        r = self.tv.run("x")
        self.assertEqual((r.returncode, r.stderr), (1, "boom"))

    def test_newest_page_is_the_tv_and_the_old_one_stops(self):
        first = page(self.tv, "a", lambda js: {"ok": True, "out": "a"})
        page(self.tv, "b", lambda js: {"ok": True, "out": "b"})
        first.join(2)
        self.assertFalse(first.is_alive())
        self.assertEqual(self.tv.run("who").stdout, "b")

    def test_closed_page_is_gone_at_once(self):
        page(self.tv, "a", lambda js: {"ok": True, "out": ""})
        self.tv.poll({"client": "a", "bye": True})
        self.assertIsNone(self.tv.tab())


class AutoStart(unittest.TestCase):
    def setUp(self):
        self.tv = server.LocalTv()
        self.old_tv, self.old_run, self.calls = server.LOCAL_TV, server.subprocess.run, []
        server.LOCAL_TV = self.tv
        server.subprocess.run = self.fake_run

    def tearDown(self):
        server.LOCAL_TV, server.subprocess.run = self.old_tv, self.old_run

    def fake_run(self, args, **kw):
        self.calls.append(args)

        class R:
            returncode = 0
            stdout = stderr = ""

        if server.BROWSER in args:
            page(self.tv, "app", lambda js: {"ok": True, "out": ""})
        return R()

    def test_launches_the_app_and_waits_for_it(self):
        t = server.start_tv_app(wait=3)
        self.assertEqual(t["id"], "local")
        self.assertEqual(self.calls[0], ("wmctrl", "-F", "-c", "Old TV"))  # a stray window goes first, so they never pile up
        self.assertIn("--app=http://localhost:8765/tv", self.calls[1])

    def test_uses_a_running_app_without_launching(self):
        page(self.tv, "a", lambda js: {"ok": True, "out": ""})
        self.assertEqual(server.start_tv_app(wait=0.3)["id"], "local")
        self.assertEqual(self.calls, [])


class Era(unittest.TestCase):
    """/api/era is what the phone lights its Retro TV / YouTube / decade buttons from."""

    def setUp(self):
        self.tv = server.LocalTv()
        self.old = server.LOCAL_TV, server.site_tab
        server.LOCAL_TV, server.site_tab = self.tv, lambda: None

    def tearDown(self):
        server.LOCAL_TV, server.site_tab = self.old

    def get(self, path):
        h, out = server.Handler.__new__(server.Handler), []
        h._json = lambda code, obj: out.append((code, obj))
        h._dispatch(server.urllib.parse.urlparse(path))
        return out[0]

    def test_a_closed_tv_has_no_era_but_remembers_its_last_decade(self):
        page(self.tv, "a", lambda js: {"ok": True, "out": ""}, section="youtube")
        self.assertEqual(self.get("/api/era")[1]["era"], "youtube")
        self.tv.poll({"client": "a", "bye": True})
        code, out = self.get("/api/era")
        self.assertEqual((code, out.get("era"), out["set"]), (404, None, "80s"))


class Dim(unittest.TestCase):
    """Screen brightness, on a made-up PC with two monitors on, one off and one unplugged."""

    def setUp(self):
        self.old, server.x11 = server.x11, self.x11
        self.level, self.sets, self.stuck = {"HDMI-0": "1.0", "DP-2": "1.0"}, [], False

    def tearDown(self):
        server.x11 = self.old

    def x11(self, *cmd):
        if "--brightness" in cmd:
            self.sets.append(cmd)
            if not self.stuck:
                self.level.update((cmd[i + 1], cmd[i + 3]) for i, a in enumerate(cmd) if a == "--output")
        return ("Screen 0: current 4480 x 1440\nDP-0 disconnected (normal left)\n\tCRTCs: 0\n"
                "DP-1 connected (normal left)\n\tCRTCs: 0\nHDMI-0 connected primary 2560x1440+0+0 (0x1bd) normal\n"
                "\tBrightness: %s\nDP-2 connected 1920x1080+2560+0 (0x1c0) normal\n\tBrightness: %s\n"
                % (self.level["HDMI-0"], self.level["DP-2"]))

    def test_every_lit_monitor_is_dimmed_and_comes_back(self):
        self.assertEqual(server.screen_dim("35"), (200, {"ok": True, "level": 35}))
        self.assertEqual(self.level, {"HDMI-0": "0.35", "DP-2": "0.35"})
        self.assertEqual(server.screen_dim("100")[1]["level"], 100)

    def test_the_screen_cannot_be_turned_black_from_the_phone(self):
        for bad in ("0", "1", "-50", "x"):
            self.assertEqual(server.screen_dim(bad)[0], 400)
        self.assertEqual(self.sets, [])

    def test_a_screen_that_did_not_change_is_an_error(self):
        self.stuck = True
        self.assertEqual(server.screen_dim("50")[0], 500)


class Gesture(unittest.TestCase):
    """The phone's POWER on a fresh TV page has no trusted gesture, so the hub clicks the window for real."""

    def setUp(self):
        self.tv = server.LocalTv()
        self.old_tv, self.old_click = server.LOCAL_TV, server.real_click_tv_app
        server.LOCAL_TV, self.clicked, self.jobs = self.tv, [], []
        server.real_click_tv_app = lambda: (self.clicked.append(1), True)[1]

    def tearDown(self):
        server.LOCAL_TV, server.real_click_tv_app = self.old_tv, self.old_click

    def answer(self, js):
        self.jobs.append(js)
        return {"ok": True, "out": "wait" if "userActivation" in js else "ok"}

    def test_power_gets_a_real_click_instead_of_a_synthetic_one(self):
        page(self.tv, "a", self.answer)
        code, out = server.remote_click("POWER")
        self.assertEqual((code, out["result"], len(self.clicked)), (200, "ok-gesture", 1))
        self.assertFalse(any("querySelectorAll" in js for js in self.jobs))

    def test_an_activated_page_still_takes_the_synthetic_click(self):
        page(self.tv, "a", lambda js: (self.jobs.append(js), {"ok": True, "out": "ok"})[1])
        code, out = server.remote_click("POWER")
        self.assertEqual((code, out["result"], self.clicked), (200, "ok", []))
        self.assertTrue(any("querySelectorAll" in js for js in self.jobs))


class Reach(unittest.TestCase):
    def ask(self, host, path, **kw):
        req = urllib.request.Request("http://%s:%d%s" % (host, self.hub.server_port, path), headers={"X-Hub": "1"}, **kw)
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status

    def setUp(self):
        self.hub = server.Hub(("::", 0), server.Handler)
        threading.Thread(target=self.hub.serve_forever, daemon=True).start()
        self.addCleanup(self.hub.server_close)
        self.addCleanup(self.hub.shutdown)

    def test_a_phone_gets_the_remote_over_ipv4_and_ipv6(self):
        for host in ("127.0.0.1", "[::1]"):
            for path in ("/", "/tv/tv.js"):  # the second only opens on the PC itself
                self.assertEqual(self.ask(host, path), 200, host + path)

    def test_a_head_request_does_not_get_past_the_checks(self):
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.ask("127.0.0.1", "/server.py", method="HEAD")
        self.assertEqual(e.exception.code, 405)

    def test_a_dry_sleep_never_arms_a_real_shutdown(self):
        for query, dry in (("min=5", False), ("min=5&dry", True), ("min=5&dry=1", True)):
            with mock.patch.multiple(server, sleep_set=mock.DEFAULT, sleep_running=lambda: False, sleep_left=lambda: 300) as m:
                m["sleep_set"].return_value = None
                self.assertEqual(self.ask("127.0.0.1", "/api/sleep?" + query), 200)
                m["sleep_set"].assert_called_once_with(5, dry=dry)

    def test_without_internet_the_window_keeps_its_title_and_retries(self):
        with mock.patch("urllib.request.urlopen", side_effect=OSError("offline")):
            code, ctype, page = server.tv_file("/tv/80s/", "localhost")
            self.assertEqual((code, ctype.split(";")[0]), (502, "text/html"))
            self.assertIn(b"<title>Old TV</title>", page)  # how the hub finds the window again
            self.assertIn(b'http-equiv="refresh"', page)
            self.assertEqual(server.tv_file("/tv/80s/img/tv.webp", "localhost")[1], "text/plain")

    def test_ipv6_callers_must_be_on_the_same_network(self):
        pc = mock.Mock(getsockname=lambda: ("2a02:1234:5:6::10", 8765, 0, 0))
        hub = server.Hub.__new__(server.Hub)
        for caller, ok in (("192.168.1.5", True), ("fe80::1%lo", True), ("2a02:1234:5:6::99", True), ("2a02:1234:5:7::99", False),
                           ("2606:4700::1111", False)):
            self.assertEqual(hub.verify_request(pc, (caller, 1)), ok, caller)


if __name__ == "__main__":
    unittest.main()
