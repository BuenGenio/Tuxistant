"""Whose figures Tux tells. Asked about two other machines, it gave this computer's disk as both.

    python3 -m unittest tests.test_whose

tools/eval_whose.py asks the real model what the lists here leave open.
"""
import asyncio
import sys
import unittest
from collections import namedtuple
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tuxistant import serverstatus, system, whose  # noqa: E402
from tuxistant.config import DEFAULTS  # noqa: E402
from tuxistant.gate import APP_SAYS, Session  # noqa: E402
from tuxistant.realtime import Realtime, RealtimeError  # noqa: E402

CONFIG = {**DEFAULTS, "server": "zephyr.example:8080"}
HERE = ("How much disk space do I have?", "How long has this computer been on?", "what's my IP address",
        "Is my laptop's battery charging?", "uptime", "How much memory am I using?", "And the memory?",
        "Which folder takes the most space?", "Скільки вільного місця на диску?", "Який у мене IP?",
        "Is the disk nearly full?", "How busy is the CPU right now?", "How much space is left on juno?")
OTHERS = ("How much disk space is left on my server?", "How much storage does my phone have?",
          "Is the NAS full?", "What's the IP of the printer?", "Скільки місця на сервері?",
          "Сколько памяти на телефоне?", "uptime on the servers", "How full is the disk on my iPhone?")
OPEN = ("How much disk space is free on orion?", "uptime on gandalf", "and on hal9?", "plexbox",
        "Скільки місця на orion?", "Is my Samsung drive full?")


def session(*heard) -> Session:
    made = Session()
    for text in heard:
        made.hears(text)
    return made


class Lists(unittest.TestCase):
    def test_what_the_lists_settle(self):
        for text in HERE:
            with self.subTest(text):
                self.assertIs(whose.lists(text, {"juno"}), False)
        for text in OTHERS:
            with self.subTest(text):
                self.assertIs(whose.lists(text), True)
        for text in OPEN:
            with self.subTest(text):
                self.assertIsNone(whose.lists(text))

    def test_my_server_is_this_computer_when_the_voice_server_runs_here(self):
        self.assertIs(whose.lists("Is the disk on my server full?", server_is_here=True), False)
        self.assertIs(whose.lists("Is the disk on my phone full?", server_is_here=True), True)


class Told(unittest.TestCase):
    def setUp(self):
        self.brain = mock.AsyncMock(return_value="OTHER")
        for target, name, value in ((whose, "_brain", self.brain),
                                    (serverstatus, "_this_computer", lambda: {"juno", "juno.local"})):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def told(self, action, made, **args) -> str:
        result = asyncio.run(system.HANDLERS[action](args, CONFIG, made))
        self.assertEqual(result, {APP_SAYS: True}, "the model is given no figure to pass on")
        return made.take_after()[0].text

    def test_another_machine_gets_no_figures_and_nothing_is_read(self):
        with mock.patch.object(system, "info", side_effect=AssertionError("read")), \
                mock.patch.object(system, "disk", side_effect=AssertionError("read")), \
                mock.patch.object(system, "folders", side_effect=AssertionError("read")):
            for text in (*OTHERS, *OPEN):
                for action in ("system.info", "disk.usage", "disk.folders"):
                    with self.subTest(text, action=action):
                        self.assertEqual(self.told(action, session(text)), whose.ELSEWHERE)

    def test_two_machines_never_get_the_same_figures(self):
        made = session("How much disk space is free on orion?")
        self.assertEqual(self.told("disk.usage", made), whose.ELSEWHERE)
        made.hears("And on gandalf?")
        self.assertEqual(self.told("disk.usage", made), whose.ELSEWHERE)

    def test_this_computers_figures_say_whose_they_are(self):
        for about in system.FACTS:
            with self.subTest(about), mock.patch.object(system, "_tool", return_value=""):
                self.assertRegex(self.told("system.info", session(HERE[0]), about=about), r"[Tt]his computer")
        self.assertTrue(self.told("disk.usage", session(HERE[0])).startswith("This computer's disk is "))
        self.brain.assert_not_called()

    def test_figures_whose_request_was_never_heard_still_say_so(self):
        self.assertIn("This computer", self.told("disk.usage", Session()))

    def test_the_request_after_one_about_another_machine(self):
        made = session("What's the uptime of my server?")
        self.told("system.info", made, about="uptime")
        made.hears("And the memory?")
        self.assertEqual(self.told("system.info", made, about="memory"), whose.ELSEWHERE)
        made.hears("And the CPU?")
        self.assertEqual(self.told("system.info", made, about="cpu"), whose.ELSEWHERE, "it goes on")
        made.hears("How much memory does this computer have?")
        self.assertIn("This computer's memory", self.told("system.info", made, about="memory"))
        made.hears("And the CPU?")
        self.assertIn("This computer's processor", self.told("system.info", made, about="cpu"))

    def test_a_request_in_between_ends_it(self):
        made = session("What's the uptime of my server?")
        self.told("system.info", made, about="uptime")
        made.hears("Play some jazz")
        made.hears("How full is the disk?")
        self.assertIn("This computer's disk", self.told("disk.usage", made))

    def test_what_runs_on_the_server_then_its_memory(self):
        made = session("Is docker running on my server?")
        with mock.patch.object(serverstatus, "answer", return_value="On your server, yes."):
            asyncio.run(asyncio.to_thread(system.running, {"name": "docker", "on": "my server"}, CONFIG, made))
        made.take_after()
        made.hears("And how much memory is free?")
        self.assertEqual(self.told("system.info", made, about="memory"), whose.ELSEWHERE)

    def test_no_answer_from_the_model_is_this_computer_by_name(self):
        for failure in (TimeoutError(), RealtimeError("down")):
            self.brain.side_effect = failure
            self.assertTrue(self.told("disk.usage", session("free space on orion")).startswith("This computer's"))

    def test_a_folder_that_is_here_is_no_machines_name(self):
        with mock.patch.object(system, "_folder_words", return_value="Invoices"), \
                mock.patch.object(system, "folders", return_value={"size": "1 GB"}):
            made = session("How big is my Invoices folder?")
            self.assertEqual(asyncio.run(system.tell_folders({"folder": "Invoices"}, CONFIG, made)), {"size": "1 GB"})
        self.brain.assert_not_called()

    def test_only_the_words_go_to_the_model_cut_short(self):
        asyncio.run(whose.another(session("orion " * 200), CONFIG))
        system_text, message = self.brain.call_args.args[1:3]
        self.assertEqual(system_text, whose.SORT)
        self.assertLess(len(message), whose.MAX_CHARS + 20)


class Disk(unittest.TestCase):
    Usage = namedtuple("Usage", "total used free")

    def test_how_full_counts_as_df_does(self):
        with mock.patch.object(system.shutil, "disk_usage",
                               return_value=self.Usage(676_700_000_000, 643_000_000_000, 6_700_000_000)):
            self.assertEqual(system.disk(None), "This computer's disk is 99 percent full: 6.7 GB free of 676.7 GB.")

    def test_a_name_is_looked_for_in_the_home_folder_and_not_where_the_daemon_started(self):
        with self.assertRaisesRegex(ValueError, "can't find tuxistant on this computer"), \
                mock.patch.object(system.Path, "home", return_value=Path("/nowhere")):
            system.disk("tuxistant")
        for path in ("/no/such/dir", "~no_such_user_xyz", 5):
            with self.subTest(path), self.assertRaisesRegex(ValueError, "on this computer"):
                system.disk(path)


class Heard(unittest.TestCase):
    """The user's own words reach the session from the client, for both kinds of turn."""

    def client(self, hold):
        made = Realtime(CONFIG, mock.Mock(), lambda _event: None, hold=hold)
        made._send = mock.AsyncMock()
        return made

    def test_a_hold_is_known_by_the_words_sent_and_no_late_transcript_replaces_them(self):
        made = self.client(hold=True)
        asyncio.run(made.say("uptime on orion"))
        self.assertEqual(made.session.asked, "uptime on orion")
        late = {"type": "conversation.item.input_audio_transcription.completed", "transcript": "old"}
        asyncio.run(made._handle(late))
        self.assertEqual(made.session.asked, "uptime on orion")

    def test_a_tap_is_known_once_the_server_has_heard_it(self):
        made = self.client(hold=False)
        made.session.hears("the request before")
        asyncio.run(made._handle({"type": "input_audio_buffer.speech_started"}))
        self.assertIsNone(made.session.asked)
        asyncio.run(made._handle({"type": "conversation.item.input_audio_transcription.completed",
                                  "transcript": "uptime on orion"}))
        self.assertEqual(made.session.asked, "uptime on orion")


if __name__ == "__main__":
    unittest.main()
