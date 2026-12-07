"""Playing by name, with no way to a real app, to Wikidata or to the session bus.

Every class but PrivateBus runs with the app list made up, the launcher recording rather than
starting anything, subprocess failing the test, Wikidata answered from the made-up finds below and
the session bus replaced by Bus, which holds made-up players. PrivateBus hands an address to a
stand-in Spotify on a throwaway bus that RunsOnPrivateBus starts with dbus-run-session.
"""
import json
import os
import shutil
import site
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tests.test_media import BUS_CONFIG, FAKE_PLAYER, calls, on_the_bus  # noqa: E402
from tuxistant import apps, catalogue, media, play  # noqa: E402
from tuxistant.config import DEFAULTS  # noqa: E402
from tuxistant.gate import APP_SAYS, Session  # noqa: E402
from tuxistant.players import freetube, riff, spotify  # noqa: E402
from tuxistant.skills import Skills  # noqa: E402

PRIVATE, REAL_BUS = "TUXISTANT_TEST_PRIVATE_BUS", "TUXISTANT_TEST_REAL_BUS"
FLATPAK = "/var/lib/flatpak/exports/share/applications"
EPICA_ARTIST, METALLICA_ALBUM = "5HA5aLY3jJV7eimXWkRBBp", "2Kh43m04B1UkVcpcRa1Zug"
NEM_VIDEO = "tAGnKpE4NCI"
VIDEO, ARTIST = "https://www.youtube.com/watch?v=", "https://open.spotify.com/artist/"


def claim(value, rank="normal"):
    return {"rank": rank, "mainsnak": {"datavalue": {"value": value}}}


# What Wikidata answered on 2026-12-06, cut down to what is read: the search, in its order, and
# each item's statements.
WIKIDATA = {
    "epica": [
        ("Q596772", "Epica", "2003 studio album by Kamelot", {}),
        ("Q1302300", "Epicauta", "genus of insects", {}),
        ("Q76244", "Epica", "Dutch musical group; symphonic metal band",
         {"P1902": [claim(EPICA_ARTIST)], "P2397": [claim("UC82lIgiaLTBkzhEebHWoazA")]}),
    ],
    "nothing else matters": [
        ("Q66057506", "Nothing Else Matters", "1992 single by Metallica",
         {"P1651": [claim(NEM_VIDEO)]}),
        ("Q55641288", "Nothing Else Matters", "2016 single by Little Mix",
         {"P1651": [claim("RlSzahonkTk")]}),
    ],
    "metallica": [
        ("Q15920", "Metallica", "American heavy metal band",
         {"P1902": [claim("2ye2Wgw4gimLv2eAKyk1NB")]}),
        ("Q213516", "Metallica", "1991 studio album by Metallica",
         {"P2205": [claim(METALLICA_ALBUM)]}),
    ],
    "jazz": [
        ("Q8341", "jazz", "musical style and genre", {"P31": [claim({"id": "Q188451"})]}),
        ("Q270083", "Jazz", "1978 studio album by Queen",
         {"P2205": [claim("21HMAUrbbYSj9NiPPlGumy")]}),
    ],
    "rock": [
        ("Q11399", "rock music", "genre of popular music", {"P31": [claim({"id": "Q188451"})]}),
    ],
}


class Wikidata:
    """Answers as the real API does, from WIKIDATA, and keeps what it was asked."""

    def __init__(self, items=None, down=False):
        self.items, self.down, self.asked = items or WIKIDATA, down, []

    def __call__(self, params):
        self.asked.append(params)
        if self.down:
            raise LookupError(catalogue.NO_LOOKUP)
        if params["action"] == "wbsearchentities":
            text = " ".join(params["search"].casefold().split())
            hits = []
            for q, label, about, _claims in self.items.get(text, []):
                match = {"type": "label", "text": label}
                if text == "rock":
                    match = {"type": "alias", "text": "rock"}
                hits.append({"id": q, "label": label, "description": about, "match": match})
            return {"search": hits}
        wanted = params["ids"].split("|")
        return {"entities": {q: {"claims": claims} for items in self.items.values()
                             for q, _label, _about, claims in items if q in wanted}}


def entry(desktop_id, name, kind="Flatpak", folder=FLATPAK):
    return apps.App(desktop_id, name, f"{folder}/{desktop_id}", kind, True,
                    apps._forms([name]), frozenset(), frozenset(),
                    apps._words(apps._id_word(desktop_id)))


FREETUBE = entry("io.freetubeapp.FreeTube.desktop", "FreeTube")
RIFF = entry("dev.diegovsky.Riff.desktop", "Riff")
SPOTIFY = entry("com.spotify.Client.desktop", "Spotify")
FIREFOX = entry("firefox.desktop", "Firefox", "system", "/usr/share/applications")


class Bus:
    """The session bus, with made-up players on it. Spotify takes an address and plays it, and
    one that isn't running shows up a set number of polls after it is started."""

    def __init__(self, test, players=None):
        self.test, self.players, self.sent = test, dict(players or {}), []
        self.appears_after = None

    def add(self, name, identity, status="Paused", title="Heroes"):
        self.players[media.PREFIX + name] = {"Identity": identity, "status": status,
                                             "title": title}

    async def call(self, name, _path, interface, member, _signature="", body=()):
        if member == "ListNames":
            return [list(self.players)]
        if member == "NameHasOwner":
            if body[0] not in self.players and self.appears_after is not None:
                self.appears_after -= 1
                if self.appears_after <= 0:
                    self.add("spotify", "Spotify", "Stopped", "")
            return [body[0] in self.players]
        player = self.players.get(name)
        if player is None:
            raise media.Refused("org.freedesktop.DBus.Error.ServiceUnknown")
        if member == "GetAll":
            if body[0] == media.ROOT:
                return [{"Identity": player["Identity"]}]
            return [{"PlaybackStatus": player["status"],
                     "Metadata": {"xesam:title": player["title"]}}]
        self.sent.append((name.removeprefix(media.PREFIX), member, list(body)))
        if member == "OpenUri":
            player.update(status="Playing", title=body[0])
        elif member == "Play":
            player["status"] = "Playing"
        return []

    def close(self):
        pass


def would_start(*_args, **_kwargs):
    raise AssertionError("would start something for real")


class OffTheDesktop(unittest.TestCase):
    def setUp(self):
        self.entries = [FREETUBE, RIFF, SPOTIFY, FIREFOX]
        self.launched, self.wikidata, self.bus = [], Wikidata(), Bus(self)
        play._handed.clear()

        async def connect():
            return self.bus

        for patch in (mock.patch.object(apps, "_installed", lambda: list(self.entries)),
                      mock.patch.object(apps, "_launch", self.record),
                      mock.patch.object(apps.subprocess, "run", would_start),
                      mock.patch.object(apps.subprocess, "Popen", would_start),
                      mock.patch.object(catalogue, "_get", lambda params: self.wikidata(params)),
                      mock.patch.object(catalogue, "_opener", None),
                      mock.patch.object(media, "_connect", connect),
                      mock.patch.object(media, "POLL_S", 0.005),
                      mock.patch.object(media, "SETTLE_S", 0.2),
                      mock.patch.object(play, "POLL_S", 0.001),
                      mock.patch.object(play, "SETTLED_S", 0),
                      mock.patch.object(play, "START_S", 0.5)):
            patch.start()
            self.addCleanup(patch.stop)

    def record(self, path, uri=None):
        self.launched.append((Path(path).name, uri))
        return True

    def said(self, **args) -> str:
        session = Session()
        self.assertEqual(play.HANDLERS["media.play"](args, DEFAULTS, session), {APP_SAYS: True})
        self.assertEqual(len(session.after), 1)
        return session.after[0].text


class Choosing(OffTheDesktop):
    def test_the_request_from_the_log(self):
        """"Play Epica on FreeTube", 2026-12-06: Wikidata has the band, but no video of theirs,
        so FreeTube is shown its own search."""
        self.assertEqual(self.said(what="Epica on FreeTube"),
                         "Here's what FreeTube finds for Epica.")
        self.assertEqual(self.launched, [(FREETUBE.id, "https://www.youtube.com/results?"
                                                       "search_query=Epica")])

    def test_a_video_wikidata_knows_opens_in_freetube(self):
        self.assertEqual(self.said(what="Nothing Else Matters", app="FreeTube"),
                         "Opening Nothing Else Matters, 1992 single by Metallica, in FreeTube.")
        self.assertEqual(self.launched, [(FREETUBE.id, VIDEO + NEM_VIDEO)])

    def test_whose_it_is_picks_among_the_same_name(self):
        self.said(what="Nothing Else Matters by Little Mix", app="FreeTube")
        self.assertEqual(self.launched, [(FREETUBE.id, VIDEO + "RlSzahonkTk")])

    def test_riff_opens_the_page_and_says_to_press_play(self):
        self.assertEqual(self.said(what="Epica", app="Riff"),
                         "Opening Epica, Dutch musical group, in Riff. Press play there: Riff "
                         "can't be started from here.")
        self.assertEqual(self.launched,
                         [(RIFF.id, f"https://open.spotify.com/artist/{EPICA_ARTIST}")])

    def test_riff_with_nothing_found_says_why(self):
        self.assertEqual(self.said(what="Aubrium", app="Riff"),
                         "I couldn't find Aubrium on Spotify, and Riff can't search by itself.")
        self.assertEqual(self.launched, [])

    def test_spotify_plays_over_mpris(self):
        self.bus.add("spotify", "Spotify")
        self.assertEqual(self.said(what="Epica", app="Spotify"),
                         "Playing Epica, Dutch musical group, in Spotify.")
        self.assertEqual(self.bus.sent,
                         [("spotify", "OpenUri", [f"spotify:artist:{EPICA_ARTIST}"])])
        self.assertEqual(self.launched, [])

    def test_spotify_that_isnt_running_is_started_then_handed_it(self):
        self.bus.appears_after = 3
        self.assertEqual(self.said(what="Metallica", app="Spotify"),
                         "Playing Metallica, American heavy metal band, in Spotify.")
        self.assertEqual(self.launched, [(SPOTIFY.id, None)])
        self.assertEqual(self.bus.sent,
                         [("spotify", "OpenUri", ["spotify:artist:2ye2Wgw4gimLv2eAKyk1NB"])])

    def test_spotify_that_never_shows_up(self):
        self.assertEqual(self.said(what="Metallica", app="Spotify"),
                         "Spotify didn't start in time, so I couldn't hand it that.")
        self.assertEqual(self.bus.sent, [])

    def test_spotify_that_doesnt_start_playing_is_not_said_to(self):
        self.bus.add("spotify", "Spotify")
        with mock.patch.object(Bus, "call", deaf_to_open_uri(Bus.call)):
            self.assertEqual(self.said(what="Epica", app="Spotify"),
                             "I asked Spotify to play Epica, Dutch musical group, and it hasn't "
                             "started.")

    def test_a_kind_of_music_is_searched_for_not_guessed(self):
        """The item named Jazz with a Spotify id is Queen's album."""
        self.bus.add("spotify", "Spotify")
        self.assertEqual(self.said(what="some jazz", app="Spotify"),
                         "Here's what Spotify finds for jazz.")
        self.assertEqual(self.bus.sent, [("spotify", "OpenUri", ["spotify:search:jazz"])])
        self.assertEqual(self.said(what="rock", app="FreeTube"),
                         "Here's what FreeTube finds for rock.")
        self.assertEqual(self.said(what="jazz", app="Riff"),
                         "I couldn't find jazz on Spotify, and Riff can't search by itself.")

    def test_spotify_means_riff_when_only_riff_is_here(self):
        self.entries = [FREETUBE, RIFF]
        self.said(what="Epica", app="Spotify")
        self.assertEqual(self.launched,
                         [(RIFF.id, f"https://open.spotify.com/artist/{EPICA_ARTIST}")])

    def test_youtube_means_freetube(self):
        self.said(what="Nothing Else Matters", app="YouTube")
        self.assertEqual(self.launched[0][0], FREETUBE.id)

    def test_an_app_that_isnt_here_or_isnt_one_of_these(self):
        self.entries = [FREETUBE]
        self.assertEqual(self.said(what="Epica", app="Spotify"), "Spotify isn't installed here.")
        self.assertEqual(self.said(what="Epica", app="Riff"), "Riff isn't installed here.")
        self.assertEqual(self.said(what="Epica", app="VLC"),
                         "I can only play things by name in FreeTube, Riff or Spotify.")
        self.assertEqual(self.launched, [])

    def test_none_of_them_here(self):
        self.entries = [FIREFOX]
        self.assertEqual(self.said(what="Epica"), "I can play things by name in FreeTube, Riff "
                                                  "or Spotify, and none of them is installed here.")

    def test_only_one_a_package_installed(self):
        """A FreeTube entry in the home folder could run anything with the address it is given."""
        self.entries = [entry(FREETUBE.id, "FreeTube", "home", "/home/u/.local/share/applications")]
        self.assertIn("none of them is installed here", self.said(what="Epica", app="FreeTube"))
        self.assertEqual(self.launched, [])

    def test_nothing_named_plays_where_it_will_play(self):
        """Spotify comes first, and plays."""
        self.bus.add("spotify", "Spotify")
        self.assertEqual(self.said(what="Epica"), "Playing Epica, Dutch musical group, in Spotify.")

    def test_nothing_named_prefers_the_app_that_will_play_it(self):
        """Riff could only open a page, and FreeTube plays the video."""
        self.entries = [RIFF, FREETUBE]
        self.said(what="Nothing Else Matters")
        self.assertEqual(self.launched, [(FREETUBE.id, VIDEO + NEM_VIDEO)])

    def test_nothing_named_prefers_the_app_already_open(self):
        self.entries = [RIFF, FREETUBE]
        self.bus.add("chromium.instance42", "FreeTube")
        self.said(what="Epica")
        self.assertEqual(self.launched[0][0], FREETUBE.id)

    def test_without_wikidata_the_apps_search_themselves(self):
        self.wikidata = Wikidata(down=True)
        self.assertEqual(self.said(what="Epica", app="FreeTube"),
                         "Here's what FreeTube finds for Epica.")
        self.assertEqual(self.said(what="Epica", app="Riff"),
                         "I can't reach Wikidata to look that up right now. Riff can't search by "
                         "itself.")

    def test_the_same_call_twice_in_one_reply_hands_it_over_once(self):
        first = self.said(what="Epica", app="FreeTube")
        self.assertEqual(self.said(what="Epica", app="FreeTube"), first)
        self.assertEqual(len(self.launched), 1)

    def test_a_launch_that_fails_says_so_and_is_tried_again(self):
        with mock.patch.object(apps, "_launch", lambda *_args: False):
            self.assertEqual(self.said(what="Epica", app="FreeTube"), "FreeTube wouldn't open.")
        self.said(what="Epica", app="FreeTube")
        self.assertEqual(len(self.launched), 1)


def deaf_to_open_uri(call):
    async def deaf(self, name, path, interface, member, signature="", body=()):
        if member == "OpenUri":
            self.sent.append(("spotify", member, list(body)))
            return []
        return await call(self, name, path, interface, member, signature, body)
    return deaf


class NothingToFind(OffTheDesktop):
    """With nothing to find, it starts or resumes an app, as media.control's play does."""

    def test_play_an_app_that_isnt_open_starts_it(self):
        self.assertEqual(self.said(app="Spotify"), "Opening Spotify.")
        self.assertEqual(self.said(what="FreeTube"), "Opening FreeTube.")
        self.assertEqual(self.launched, [(SPOTIFY.id, None), (FREETUBE.id, None)])

    def test_play_an_app_that_is_open_resumes_it(self):
        self.bus.add("dev.diegovsky.Riff", "Riff", "Paused")
        self.assertEqual(self.said(what="Riff"), "Riff is playing Heroes.")
        self.assertEqual(self.bus.sent, [("dev.diegovsky.Riff", "Play", [])])
        self.assertEqual(self.launched, [])

    def test_play_alone_resumes_what_was_paused(self):
        self.bus.add("vlc", "VLC", "Paused")
        for args in ({}, {"what": "music"}, {"what": "some music"}, {"what": "something"}):
            self.bus.players[media.PREFIX + "vlc"]["status"] = "Paused"
            with self.subTest(args):
                self.assertEqual(self.said(**args), "VLC is playing Heroes.")
        self.assertEqual(self.wikidata.asked, [])

    def test_play_alone_with_nothing_open(self):
        self.assertEqual(self.said(), media.NO_PLAYERS)


class WhatIsSent(OffTheDesktop):
    def test_words_in_an_address_are_encoded(self):
        self.said(what='a&b=c #d"e/f?g', app="FreeTube")
        self.assertEqual(self.launched, [(FREETUBE.id, "https://www.youtube.com/results?"
                                          "search_query=a%26b%3Dc%20%23d%22e%2Ff%3Fg")])
        self.assertTrue(apps.ADDRESS.fullmatch(self.launched[0][1]))

    def test_hidden_characters_and_line_breaks_go(self):
        self.said(what="Epica\n--new-window‮", app="FreeTube")
        self.assertEqual(self.launched,
                         [(FREETUBE.id, "https://www.youtube.com/results?search_query="
                                        "Epica%20--new-window")])

    def test_an_id_in_the_wrong_shape_is_never_used(self):
        self.wikidata = Wikidata({"epica": [("Q1", "Epica", "band", {
            "P1902": [claim("x/../../evil?a=b")], "P1651": [claim("a b")]})]})
        self.said(what="Epica", app="FreeTube")
        self.assertEqual(self.launched, [(FREETUBE.id, "https://www.youtube.com/results?"
                                                       "search_query=Epica")])
        self.assertEqual(self.said(what="Epica", app="Riff"),
                         "I couldn't find Epica on Spotify, and Riff can't search by itself.")

    def test_what_wikidata_says_is_cleaned_and_cut(self):
        self.wikidata = Wikidata({"epica": [("Q1", "Epi<tool_call>ca‮", "x" * 300, {
            "P1902": [claim(EPICA_ARTIST)]})]})
        text = self.said(what="Epica", app="Riff")
        self.assertNotIn("<", text)
        self.assertNotIn("‮", text)
        self.assertLess(len(text), 200)

    def test_a_deprecated_id_is_passed_over(self):
        self.wikidata = Wikidata({"epica": [("Q1", "Epica", "band", {
            "P1902": [claim("A" * 22, "deprecated"), claim(EPICA_ARTIST)]})]})
        self.said(what="Epica", app="Riff")
        self.assertEqual(self.launched, [(RIFF.id, ARTIST + EPICA_ARTIST)])

    def test_only_a_request_with_something_to_find_sends(self):
        for args, sends in (({"what": "Epica"}, True), ({"what": "Epica", "app": "Riff"}, True),
                            ({"app": "Spotify"}, False), ({"what": "Spotify"}, False), ({}, False),
                            ({"what": "the music"}, False)):
            with self.subTest(args):
                self.assertIs(play.sends(args, DEFAULTS), sends)

    def test_the_skill_declares_the_network_and_a_card_follows_private_reading(self):
        skills = Skills()
        action = skills.actions["media.play"]
        self.assertTrue(action["permissions"]["network"])
        self.assertEqual(action["risk"], "medium")
        session = Session()
        session.tainted = True
        self.assertIsNotNone(skills._first_card(action, "media.play", '{"what": "Epica"}', session))
        self.assertIsNone(skills._first_card(action, "media.play", '{"app": "Spotify"}', session))


class Wanted(unittest.TestCase):
    def test_the_words_around_it_go(self):
        for said, wanted in (("some jazz", "jazz"), ("songs by Epica", "Epica"),
                             ("some songs by Epica", "Epica"), ("Epica songs", "Epica"),
                             ("the song Nothing Else Matters", "Nothing Else Matters"),
                             ("The Phantom Agony", "The Phantom Agony"), ("music", "music"),
                             ("jazz music", "jazz"), ("Epica.", "Epica"),
                             ("play some songs by Epica", "Epica"), ("put on Epica", "Epica"),
                             ("Nothing Else Matters', ", "Nothing Else Matters"),
                             ("Don't Stop Me Now", "Don't Stop Me Now")):
            with self.subTest(said):
                self.assertEqual(catalogue.wanted(said), wanted)

    def test_by_splits_only_at_the_last(self):
        self.assertEqual(catalogue._split("Stand by Me by Ben E. King"),
                         ("Stand by Me", "Ben E. King"))
        self.assertEqual(catalogue._split("by Epica"), ("by Epica", ""))


class Plugins(unittest.TestCase):
    """What each says, with nothing found and with each kind of id."""

    def found(self, **ids):
        return catalogue.Found([catalogue.Item("X", "thing", ids, True, False)], False)

    def test_each_only_uses_what_its_app_can_take(self):
        nothing = catalogue.Found([], False)
        self.assertEqual(freetube.plan(nothing, "a b").uri,
                         "https://www.youtube.com/results?search_query=a%20b")
        self.assertIsNone(riff.plan(nothing, "a b"))
        self.assertEqual(spotify.plan(nothing, "a b").uri, "spotify:search:a%20b")
        song = self.found(spotify_track="T" * 22)
        self.assertIsNone(riff.plan(song, "x"), "Riff 26.10 can't open a song's address")
        self.assertEqual(spotify.plan(song, "x").uri, "spotify:track:" + "T" * 22)
        album = self.found(spotify_album="A" * 22)
        self.assertEqual(riff.plan(album, "x").uri, "https://open.spotify.com/album/" + "A" * 22)

    def test_every_address_passes_the_launchers_check(self):
        for plugin in (freetube, riff, spotify):
            for found in (catalogue.Found([], False), self.found(
                    spotify_artist="a" * 22, spotify_album="b" * 22, spotify_track="c" * 22,
                    youtube_video="d" * 11)):
                if plan := plugin.plan(found, "x y&z"):
                    self.assertTrue(apps.ADDRESS.fullmatch(plan.uri), plan.uri)


@unittest.skipUnless(shutil.which("dbus-run-session"), "needs dbus-run-session")
class RunsOnPrivateBus(unittest.TestCase):
    @unittest.skipIf(os.environ.get(PRIVATE), "already on the private bus")
    def test_against_a_stand_in_spotify_on_a_private_bus(self):
        expected = len(unittest.defaultTestLoader.getTestCaseNames(PrivateBus))
        with tempfile.TemporaryDirectory() as folder:
            config = Path(folder) / "bus.conf"
            config.write_text(BUS_CONFIG)
            env = {**os.environ, PRIVATE: "1", "XDG_RUNTIME_DIR": folder, "HOME": folder,
                   REAL_BUS: os.environ.get("DBUS_SESSION_BUS_ADDRESS", ""),
                   "PYTHONUSERBASE": site.getuserbase()}
            env.pop("DBUS_SESSION_BUS_ADDRESS", None)
            done = subprocess.run(
                ["dbus-run-session", f"--config-file={config}", "--", sys.executable, "-m",
                 "unittest", "tests.test_play.PrivateBus"],
                cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr[-6000:])
        self.assertEqual(done.stderr.strip().splitlines()[-1], "OK", done.stderr[-2000:])
        self.assertIn(f"Ran {expected} tests", done.stderr)


@unittest.skipUnless(os.environ.get(PRIVATE), "needs dbus-run-session")
class PrivateBus(unittest.TestCase):
    """OpenUri over real D-Bus, which a stand-in Bus can't prove: its signature, and that a
    player which takes it is read back as playing."""

    @classmethod
    def setUpClass(cls):
        address = os.environ.get("DBUS_SESSION_BUS_ADDRESS", "")
        if not address or REAL_BUS not in os.environ or address == os.environ[REAL_BUS]:
            raise RuntimeError("refusing to run on the real session bus")
        if any(name.startswith("org.mpris.") for name in on_the_bus()):
            raise RuntimeError("this bus already has players on it, so it isn't the test's")

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        play._handed.clear()
        for patch in (mock.patch.object(apps, "_installed", lambda: [SPOTIFY]),
                      mock.patch.object(apps, "_launch", would_start),
                      mock.patch.object(catalogue, "_get", Wikidata()),
                      mock.patch.object(media, "CALL_S", 0.5)):
            patch.start()
            self.addCleanup(patch.stop)

    def start(self, **spec) -> Path:
        log = self.folder / "spotify.log"
        log.touch()
        child = subprocess.Popen(
            [sys.executable, str(FAKE_PLAYER),
             json.dumps({"name": "spotify", "identity": "Spotify", "status": "Paused",
                         "log": str(log), **spec})],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.addCleanup(self.stop, child)
        if child.stdout.readline().strip() != "ready":
            raise AssertionError(f"the stand-in didn't start: {child.stderr.read()[-2000:]}")
        return log

    def stop(self, child):
        child.terminate()
        child.wait(10)
        child.stdout.close()
        child.stderr.close()
        deadline = time.monotonic() + 5
        while any(name.startswith("org.mpris.") for name in on_the_bus()):
            self.assertLess(time.monotonic(), deadline, "the stand-in outlived its test")
            time.sleep(0.05)

    def said(self, **args) -> str:
        session = Session()
        play.HANDLERS["media.play"](args, DEFAULTS, session)
        return session.after[0].text

    def test_open_uri_reaches_spotify_with_the_address_alone(self):
        log = self.start(opens=True)
        self.assertEqual(self.said(what="Epica", app="Spotify"),
                         "Playing Epica, Dutch musical group, in Spotify.")
        sent = [entry for entry in calls(log) if not entry[0].startswith(media.PROPERTIES)]
        self.assertEqual(sent, [[f"{media.PLAYER}.OpenUri", [f"spotify:artist:{EPICA_ARTIST}"]]])

    def test_a_spotify_that_takes_it_and_doesnt_play_is_not_said_to(self):
        self.start()
        self.assertEqual(self.said(what="Epica", app="Spotify"),
                         "I asked Spotify to play Epica, Dutch musical group, and it hasn't "
                         "started.")

    def test_a_spotify_that_refuses_says_so(self):
        self.start(refuses=True)
        self.assertEqual(self.said(what="Epica", app="Spotify"), "Spotify didn't take that.")


if __name__ == "__main__":
    unittest.main()
