"""tuxistant doctor and the command line, with no bus involved."""
import contextlib
import io
import os
import site
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tests.mail_index import build  # noqa: E402
from tests.test_daemon_fakes import FakeSpeech  # noqa: E402
from tuxistant import __main__ as cli  # noqa: E402
from tuxistant import goamail, mail, websearch  # noqa: E402
from tuxistant.config import Config  # noqa: E402


class Doctor(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        patcher = mock.patch.dict(os.environ, {
            "XDG_DATA_HOME": str(self.folder / "data"), "XDG_DATA_DIRS": str(self.folder / "none"),
            "TUXISTANT_FN_SOCKET": str(self.folder / "fn.sock"),
            "TUXISTANT_FN_HELPER": str(self.folder / "tuxistant-fn")})
        patcher.start()
        self.addCleanup(patcher.stop)
        # The real gsettings would read the session of whoever runs the tests, the real
        # profiles would be someone's mail, and a real search would go out through whatever
        # answers on this computer's port 8888.
        self.searches = []
        for target, name, value in ((cli, "shell_setting", self.shell_setting),
                                    (mail, "ROOTS", (str(self.folder / "mail"),)),
                                    (websearch, "search", self.search)):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.settings = {}

    def shell_setting(self, key):
        return self.settings.get(key, "")

    def search(self, query, _config):
        self.searches.append(query)
        found = getattr(self, "found", None)
        if found is None:
            raise RuntimeError(websearch.FAILED)
        return found

    def config(self, port, key="good"):
        config = Config(self.folder / "config.json")
        config.values.update(server=f"127.0.0.1:{port}", api_key=key)
        return config

    def results(self, config) -> dict:
        return {what: passed for passed, what, _ in cli.checks(config)}

    def fake(self, **options):
        http = FakeSpeech(**options)
        self.addCleanup(http.close)
        return http

    def test_healthy_server_but_nothing_installed(self):
        results = self.results(self.config(self.fake().port))
        self.assertTrue(results["server reachable"])
        self.assertTrue(results["API key accepted"])
        self.assertTrue(results["pipeline present"])
        self.assertTrue(results["voice model present"])
        self.assertTrue(results["speech to text model present"])
        self.assertTrue(results["Fn helper running"], "holding Fn is optional")
        self.assertFalse(results["GNOME extension installed"])

    def web_line(self) -> tuple[bool, str]:
        return next((passed, detail) for passed, what, detail in cli.checks(self.config(9))
                    if what == "web search")

    def test_the_web_search_line(self):
        hit = websearch.Hit("Linux", "kernel.org", "The kernel.", "https://kernel.org/")
        self.assertEqual(self.web_line(), (True, (
            "none at 127.0.0.1:8888, so facts come only from Wikipedia, and web search and "
            "research can't work")), "a search server is optional")
        self.found = websearch.Found([hit], ("bing",), ())
        self.assertEqual(self.web_line(), (True, "127.0.0.1:8888: results from bing"))
        self.found = websearch.Found([hit], ("bing",), (("brave", "CAPTCHA"),))
        self.assertEqual(self.web_line(), (False, (
            "127.0.0.1:8888: engines blocked: brave (CAPTCHA); results from bing")))
        self.assertEqual(self.searches, [websearch.DOCTOR_QUERY] * 3, "one search a run")

    def test_blocked_engines_make_doctor_fail(self):
        self.found = websearch.Found([], (), (("brave", "Suspended: too many requests"),))
        out = io.StringIO()
        with mock.patch.object(cli, "Config", return_value=self.config(self.fake().port)), \
                contextlib.redirect_stdout(out):
            self.assertEqual(cli.doctor(), 1)
        self.assertIn("FAIL  web search  127.0.0.1:8888: engines blocked: brave "
                      "(Suspended: too many requests); no results", out.getvalue())

    def mail_line(self, on=True) -> str:
        config = self.config(9)
        config.values["mail_search"] = on
        return next(detail for _, what, detail in cli.checks(config)
                    if what == "mail search available")

    def test_the_mail_line_says_what_a_search_would_search(self):
        """An empty profile has an index too, and a search goes past it to Online Accounts."""
        detail = self.mail_line
        searched = ("Thunderbird holds no mail: a search goes to the Google or Microsoft accounts "
                    "in Online Accounts whose Mail switch is on, at most 3 of them")
        off = 'off: "Search my mail" is off in Settings'
        self.assertEqual(detail(), searched)
        self.assertEqual(detail(on=False), off,
                         "with the switch off nothing is searched, Online Accounts included")
        # Only true is on, as for the search itself and the model's list of tools: a config
        # file written by hand can say "false", which a plain if took for on.
        for written in ("false", "true", 1, 0, None, [], {"on": True}):
            with self.subTest(written=written):
                self.assertEqual(detail(on=written), off)
        build(self.folder / "mail", [], "empty.default")
        self.assertEqual(detail(), searched)
        build(self.folder / "mail", [{"subject": "Hi", "author": "a@b.example", "body": "Hi."}])
        self.assertEqual(detail(), "")
        self.assertEqual(detail(on=False), off, "with mail in Thunderbird, off is still off")
        self.assertEqual(detail(on="false"), off)
        for profile in ("empty.default", "abcd1234.default"):
            (self.folder / "mail" / profile / mail.INDEX).write_bytes(b"not an index" * 100)
        self.assertEqual(detail(), "Thunderbird's mail index couldn't be read")
        self.assertEqual(detail(on=False), 'off: "Search my mail" is off in Settings')

    def test_the_mail_line_counts_the_accounts_as_a_search_does(self):
        """goamail takes the first few accounts it can use and leaves the rest, and the line
        says how many from the same number, so the two can't drift."""
        self.assertEqual(goamail.MAX_ACCOUNTS, 3)
        self.assertTrue(self.mail_line().endswith("whose Mail switch is on, at most 3 of them"))
        with mock.patch.object(goamail, "MAX_ACCOUNTS", 5):
            self.assertTrue(self.mail_line().endswith(", at most 5 of them"))
            self.assertEqual(self.mail_line(on=False), 'off: "Search my mail" is off in Settings')
        build(self.folder / "mail", [{"subject": "Hi", "author": "a@b.example", "body": "Hi."}])
        self.assertEqual(self.mail_line(), "", "with mail in Thunderbird no account is searched")

    def test_bad_key_is_reachable_but_not_accepted(self):
        results = self.results(self.config(self.fake().port, key="wrong"))
        self.assertTrue(results["server reachable"])
        self.assertFalse(results["API key accepted"])
        self.assertFalse(results["pipeline present"])

    def test_server_down(self):
        results = self.results(self.config(9))
        self.assertFalse(results["server reachable"])
        self.assertFalse(results["API key accepted"])

    def test_missing_pipeline(self):
        results = self.results(self.config(self.fake(models=("other",)).port))
        self.assertFalse(results["pipeline present"])
        self.assertFalse(results["voice model present"])

    def test_extension_and_socket_found(self):
        extension = self.folder / "data/gnome-shell/extensions" / cli.EXTENSION
        extension.mkdir(parents=True)
        (extension / "metadata.json").write_text("{}")
        import socket
        with socket.socket(socket.AF_UNIX) as s:
            s.bind(str(self.folder / "fn.sock"))
            results = self.results(self.config(self.fake().port))
        self.assertTrue(results["GNOME extension installed"])
        self.assertTrue(results["Fn helper running"])

    def test_an_installed_extension_is_not_an_enabled_one(self):
        self.settings["enabled-extensions"] = "['other@example']"
        self.assertFalse(self.results(self.config(9))["GNOME extension enabled"])
        self.settings["enabled-extensions"] = f"['other@example', '{cli.EXTENSION}']"
        self.settings["disable-user-extensions"] = "false"
        self.assertTrue(self.results(self.config(9))["GNOME extension enabled"])
        self.settings["disable-user-extensions"] = "true"
        self.assertFalse(self.results(self.config(9))["GNOME extension enabled"])

    def test_no_gsettings_counts_as_not_enabled(self):
        mock.patch.stopall()
        with mock.patch.object(cli.subprocess, "run", side_effect=FileNotFoundError):
            self.assertFalse(cli.extension_enabled())

    def test_the_daemon_has_to_be_activatable(self):
        self.assertFalse(self.results(self.config(9))["daemon can be started"])
        services = self.folder / "data/dbus-1/services"
        services.mkdir(parents=True)
        (services / "org.tuxistant.Daemon.service").write_text("")
        self.assertTrue(self.results(self.config(9))["daemon can be started"])

    def test_an_installed_helper_has_to_be_running(self):
        (self.folder / "tuxistant-fn").write_text("")
        self.assertFalse(self.results(self.config(9))["Fn helper running"])
        (self.folder / "fn.sock").write_text("")     # a plain file is not the socket
        self.assertFalse(self.results(self.config(9))["Fn helper running"])

    def test_missing_modules_are_named_and_nothing_else_is_tried(self):
        with mock.patch.dict(sys.modules, {"dbus_fast": None, "websockets": None}):
            results = cli.checks(self.config(9))
        self.assertEqual(results, [(False, "Python modules present", "on Ubuntu or Debian: "
                                    "sudo apt install python3-dbus-fast python3-websockets")])

    def doctor_without(self, *modules) -> subprocess.CompletedProcess:
        """Runs python3 -P -m tuxistant doctor in a Python started without these modules, as the
        test above hides them only once the command line is imported. A module imported before
        checks() has looked would stop doctor with a traceback instead of naming the package."""
        # None in sys.modules is how Python records a module that can't be imported.
        without = self.folder / "without"
        without.mkdir(exist_ok=True)
        (without / "sitecustomize.py").write_text(
            "import sys\n" + "".join(f"sys.modules[{name!r}] = None\n" for name in modules))
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8",
               "HOME": str(self.folder / "home"), "XDG_CONFIG_HOME": str(self.folder / "config"),
               "XDG_DATA_HOME": str(self.folder / "data"), "XDG_RUNTIME_DIR": str(self.folder),
               "XDG_STATE_HOME": str(self.folder / "state"),
               "DBUS_SESSION_BUS_ADDRESS": f"unix:path={self.folder / 'no-bus'}",
               "TUXISTANT_FN_SOCKET": str(self.folder / "fn.sock"),
               "TUXISTANT_FN_HELPER": str(self.folder / "tuxistant-fn"),
               "PYTHONPATH": os.pathsep.join((str(without), str(Path(cli.__file__).parent.parent))),
               # HOME is a temp folder, and the other modules may be in the user's site folder.
               "PYTHONUSERBASE": site.getuserbase()}
        return subprocess.run([sys.executable, "-P", "-m", "tuxistant", "doctor"], env=env,
                              cwd=self.folder, capture_output=True, text=True, timeout=60)

    def assertNames(self, done, packages):
        self.assertNotIn("Traceback", done.stderr)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertEqual(done.stdout, "FAIL  Python modules present  on Ubuntu or Debian: "
                                      f"sudo apt install {packages}\n")

    def test_a_missing_dbus_fast_is_named_by_doctor_as_it_is_run(self):
        """goamail needs dbus_fast, so the command line imports it only once doctor has looked."""
        self.assertNames(self.doctor_without("dbus_fast"), "python3-dbus-fast")

    def test_a_missing_websockets_is_named_by_doctor_as_it_is_run(self):
        """Mail search needs it, through realtime, so the command line imports mail only once
        doctor has looked. 0.9.0 imported it first and stopped with a traceback."""
        for modules, packages in ((("websockets",), "python3-websockets"),
                                  (("dbus_fast", "websockets"),
                                   "python3-dbus-fast python3-websockets")):
            with self.subTest(modules=modules):
                self.assertNames(self.doctor_without(*modules), packages)

    def test_a_command_that_needs_a_missing_module_says_so(self):
        err = io.StringIO()
        with mock.patch.object(cli, "call", side_effect=ModuleNotFoundError(name="dbus_fast")), \
                contextlib.redirect_stderr(err):
            self.assertEqual(cli.main(["toggle"]), 1)
        self.assertIn("dbus_fast is missing", err.getvalue())

    def test_version(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            cli.main(["--version"])
        self.assertRegex(out.getvalue(), r"^tuxistant \d+\.\d+\.\d+(\.dev\d+)?\n$")

    def test_the_skills_registry_has_a_line_and_needs_none(self):
        config = self.config(9)
        self.assertTrue(self.results(config)["skills registry"])
        config.values["registry_url"] = "http://not-https.example/"
        self.assertFalse(self.results(config)["skills registry"])

    def test_missing_pipewire_tools(self):
        with mock.patch.dict(os.environ, {"PATH": str(self.folder)}):
            self.assertFalse(self.results(self.config(9))["PipeWire tools present"])

    def test_doctor_prints_and_sets_the_exit_code(self):
        out = io.StringIO()
        ok = [(True, "a", ""), (True, "b", "detail")]
        with mock.patch.object(cli, "checks", return_value=ok), contextlib.redirect_stdout(out):
            self.assertEqual(cli.doctor(), 0)
        self.assertIn("ok    b  detail", out.getvalue())
        with mock.patch.object(cli, "checks", return_value=ok + [(False, "c", "")]), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.doctor(), 1)

    def test_the_key_is_never_printed(self):
        out = io.StringIO()
        with mock.patch.object(cli, "Config", return_value=self.config(self.fake().port, "hunter2")), \
                contextlib.redirect_stdout(out):
            cli.doctor()
        self.assertNotIn("hunter2", out.getvalue())

    def test_the_skill_sandbox_is_checked(self):
        from tuxistant import skillbox
        config = self.config(9)
        config.values.update(tapo_email="me@example.com", tapo_password="pw")
        for available in (True, False):
            with self.subTest(available), \
                    mock.patch.object(skillbox, "available", return_value=available), \
                    mock.patch.object(skillbox, "landlock_abi", return_value=skillbox.LANDLOCK_SCOPE_ABI):
                self.assertEqual(self.results(config)["skill sandbox ready"], available)

    def skill(self, name, permissions="{}"):
        folder = self.folder / "data/tuxistant/skills" / name
        folder.mkdir(parents=True)
        (folder / "skill.yaml").write_text(
            f"id: org.example.{name}\nname: {name.title()}\ndescription: d\n"
            f"run: [python3, main.py]\npermissions: {permissions}\n"
            f"actions: {{ {name}.go: {{ description: d }} }}\n")
        (folder / "main.py").write_text("")

    def test_no_sandbox_is_no_failure_when_nothing_needs_it(self):
        from tuxistant import skillbox
        with mock.patch.object(skillbox, "available", return_value=False):
            passed, detail = cli.sandbox_ready(self.config(9))
            self.assertTrue(passed)
            self.assertIn("can't run", detail)
            for ignored in (".git", "__pycache__", "no-manifest"):
                (self.folder / "data/tuxistant/skills" / ignored).mkdir(parents=True)
            self.assertTrue(cli.sandbox_ready(self.config(9))[0])
            self.skill("mine")
            passed, detail = cli.sandbox_ready(self.config(9))
            self.assertFalse(passed)
            self.assertIn("your skill Mine need the sandbox:", detail)
            self.assertNotIn("Tapo", detail)

    def test_half_a_tapo_account_needs_no_sandbox(self):
        for email, password in (("me@example.com", ""), ("", "pw"), ("  ", "pw")):
            config = self.config(9)
            config.values.update(tapo_email=email, tapo_password=password)
            with self.subTest(email=email, password=password):
                self.assertEqual(cli.sandbox_needs(config), {})

    def test_an_old_kernel_fails_only_what_uses_the_network(self):
        from tuxistant import skillbox
        self.skill("quiet")
        config = self.config(9)
        with mock.patch.object(skillbox, "available", return_value=True), \
                mock.patch.object(skillbox, "landlock_abi", return_value=4):
            self.assertEqual(cli.sandbox_ready(config), (True, "bubblewrap"))
            self.skill("chatty", "{ network: true }")
            config.values.update(tapo_email="me@example.com", tapo_password="pw")
            passed, detail = cli.sandbox_ready(config)
        self.assertFalse(passed)
        self.assertIn("6.12", detail)
        self.assertIn("your Tapo lights and your skill Chatty need Linux 6.12", detail)
        self.assertNotIn("Quiet", detail)

    def test_a_shared_name_cannot_hide_the_network(self):
        from tuxistant import skillbox
        self.skill("a", "{ network: true }")
        self.skill("b")
        for folder in ("a", "b"):
            path = self.folder / "data/tuxistant/skills" / folder / "skill.yaml"
            path.write_text(path.read_text().replace(f"name: {folder.title()}", "name: Same"))
        self.assertEqual(cli.sandbox_needs(self.config(9)), {"your skill Same": True})
        with mock.patch.object(skillbox, "available", return_value=True), \
                mock.patch.object(skillbox, "landlock_abi", return_value=4):
            self.assertFalse(cli.sandbox_ready(self.config(9))[0])

    def test_a_skills_folder_that_cannot_be_read_is_a_problem(self):
        own = self.folder / "data/tuxistant/skills"
        self.skill("mine")
        own.chmod(0)
        self.addCleanup(own.chmod, 0o755)
        if os.access(own, os.R_OK):
            self.skipTest("running as root, which reads anything")
        self.assertIn(str(own), cli.skill_problems(self.config(9)))

    def test_skill_problems_are_listed(self):
        config = self.config(9)
        self.assertEqual(cli.skill_problems(config), {})
        self.assertTrue(self.results(config)[cli.SKILLS_LOAD])
        broken = self.folder / "data/tuxistant/skills/broken"
        broken.mkdir(parents=True)
        (broken / "skill.yaml").write_text("id: org.example.broken\nname: Broken\n"
                                           "description: d\nrun: [python3, main.py]\n"
                                           "permissions: { shell: true }\n"
                                           "actions: { broken.go: { description: d } }\n")
        problems = cli.skill_problems(config)
        self.assertEqual(list(problems), [str(broken)])
        self.assertIn("shell", problems[str(broken)])
        self.assertFalse(self.results(config)[cli.SKILLS_LOAD])
        out = io.StringIO()
        failing = [(False, cli.SKILLS_LOAD, "1 with a problem")]
        with mock.patch.object(cli, "checks", return_value=failing), \
                mock.patch.object(cli, "Config", return_value=config), \
                contextlib.redirect_stdout(out):
            self.assertEqual(cli.doctor(), 1)
        self.assertIn(f"{broken}: It asks for shell", out.getvalue())


class Commands(unittest.TestCase):
    def test_say_joins_its_words(self):
        with mock.patch.object(cli, "call", mock.AsyncMock(return_value=[])) as call:
            self.assertEqual(cli.main(["say", "hello", "there"]), 0)
        call.assert_awaited_once_with("Say", "s", ("hello there",))

    def test_toggle_and_cancel_call_the_daemon(self):
        for word, method in (("toggle", "Toggle"), ("cancel", "Cancel")):
            with mock.patch.object(cli, "call", mock.AsyncMock(return_value=[])) as call:
                self.assertEqual(cli.main([word]), 0)
            call.assert_awaited_once_with(method)

    def test_settings_runs_the_settings_app_lazily(self):
        fake = mock.MagicMock()
        fake.main.return_value = 7
        with mock.patch.dict(sys.modules, {"tuxistant.settings_app": fake}):
            self.assertEqual(cli.main(["settings"]), 7)

    def test_unknown_command(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            cli.main(["dance"])

    def test_history_prints_what_ran(self):
        rows = '[{"ts": 0, "heard": "time?", "reply": "Noon.", "status": "ok", ' \
               '"actions": [{"name": "time.now"}]}]'
        out = io.StringIO()
        with mock.patch.object(cli, "call", mock.AsyncMock(return_value=[rows])), \
                contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["history"]), 0)
        for text in ("time?", "time.now", "Noon."):
            self.assertIn(text, out.getvalue())


if __name__ == "__main__":
    unittest.main()
