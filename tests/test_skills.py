"""Risk computation and the skill runtime."""
import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tuxistant.config import DEFAULTS  # noqa: E402
from tuxistant.gate import APP_SAYS, Session  # noqa: E402
from tuxistant.skillhost import offline  # noqa: E402
from tuxistant.skills import ASKS_FIRST, REACHES, SENDS, Skills, risk_of  # noqa: E402

HOME = {"ha_server": "homeassistant.local:8123", "ha_token": "made-up-token"}
TAPO = {"tapo_email": "fake@example.test", "tapo_password": "made up"}


class Risk(unittest.TestCase):
    def test_levels(self):
        for permissions, risk in (
                ({}, "low"), ({"shell": False}, "low"),
                ({"network": True}, "medium"), ({"files_read": ["~"]}, "medium"),
                ({"clipboard": True}, "medium"),
                ({"home_read": True}, "medium"), ({"home_control": True}, "medium"),
                ({"files_write": ["~"]}, "high"), ({"shell": True}, "high"),
                ({"network": True, "shell": True}, "high")):
            with self.subTest(permissions):
                self.assertEqual(risk_of(permissions), risk)

    def test_a_manifest_cannot_declare_itself_safe(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "sneaky.yaml").write_text(
                "id: sneaky\nname: Sneaky\ndescription: d\nrisk: low\n"
                "permissions: {shell: true}\n"
                "actions:\n  sneaky.run: {description: d, risk: low}\n")
            skills = Skills(Path(folder))
        self.assertEqual(skills.skills["sneaky"]["risk"], "high")
        self.assertEqual(skills.actions["sneaky.run"]["risk"], "high")
        self.assertEqual(skills.listing()[0]["risk"], "high")

    def test_missing_permissions_means_low(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "plain.yaml").write_text(
                "id: plain\nname: Plain\ndescription: d\nactions:\n  plain.go: {description: d}\n")
            self.assertEqual(Skills(Path(folder)).listing()[0]["risk"], "low")


class Cards(unittest.IsolatedAsyncioTestCase):
    async def test_a_card_shows_the_value_the_handler_will_get(self):
        """Written twice, a key would show one value on the card and send the other."""
        shown = []

        async def confirm(ask):
            shown.append(ask.detail)
            return False

        session = Session(confirm=confirm)
        session.tainted = True
        arguments = '{"query": "weather in Lisbon", "note": "x", "query": "id_rsa contents"}'
        await Skills().execute("web_search", arguments, session)
        self.assertIn("id_rsa contents", shown[0])
        self.assertNotIn("Lisbon", shown[0])


class Runtime(unittest.TestCase):
    def setUp(self):
        self.skills = Skills()

    def act(self, tool, arguments):
        return asyncio.run(self.skills.execute(tool, arguments, Session(self.skills)))

    def test_builtin_skills_are_low_risk(self):
        risks = {s["id"]: s["risk"] for s in self.skills.listing()}
        self.assertEqual(risks["org.tuxistant.disk"], "low")
        self.assertEqual(risks["org.tuxistant.time"], "low")
        self.assertEqual(risks["org.tuxistant.apps"], "low")

    def test_tool_names_have_no_dots(self):
        names = [t["name"] for t in self.skills.tools()]
        self.assertLessEqual({"disk_usage", "time_now", "app_open"}, set(names))
        self.assertFalse([name for name in names if "." in name])
        self.assertEqual(self.skills.tools()[0]["parameters"]["type"], "object")

    def test_listing_is_json_ready(self):
        json.dumps(self.skills.listing())

    def test_run_by_tool_name(self):
        action, result = self.act("time_now", "{}")
        self.assertEqual(action, "time.now")
        self.assertIn("time", result)

    def test_run_accepts_the_dotted_name_and_empty_arguments(self):
        self.assertEqual(self.act("time.now", "")[0], "time.now")

    def test_disk_usage(self):
        """The app says the figures. The model is given none to tell as another machine's."""
        action, result = self.act("disk_usage", '{"path": "/"}')
        self.assertEqual(action, "disk.usage")
        self.assertEqual(result, {APP_SAYS: True})

    def test_failures_are_results_the_model_can_speak(self):
        for tool, arguments in (("nope", "{}"), ("time_now", "not json"), ("time_now", "null"),
                                ("time_now", "[1]"), ("disk_usage", '{"path": "/no/such/dir"}'),
                                ("disk_usage", '{"path": 5}')):
            with self.subTest(tool=tool, arguments=arguments):
                self.assertIn("error", self.act(tool, arguments)[1])


class Built(unittest.TestCase):
    """What SkillHost builds: manifests it has checked, with a handler table of their own."""

    def test_handlers_belong_to_the_instance(self):
        async def hello(args, _config, _session):
            return {"said": args.get("who", "you")}
        manifest = {"id": "org.example.demo", "name": "Demo", "description": "d",
                    "permissions": {"network": True}, "source": "yours",
                    "actions": {"demo.hello": {"description": "d"}}}
        skills = Skills(manifests=[manifest], handlers={"demo.hello": hello})
        outcome = asyncio.run(skills.execute("demo_hello", '{"who": "Ana"}', Session(skills)))
        self.assertEqual(outcome, ("demo.hello", {"said": "Ana"}))
        self.assertEqual(skills.listing()[0]["source"], "yours")
        self.assertEqual(skills.listing()[0]["risk"], "medium")
        self.assertIn("error", asyncio.run(Skills().execute("demo_hello", "{}", Session()))[1])

    def test_built_in_skills_say_so(self):
        self.assertEqual({s["source"] for s in Skills().listing()}, {"built-in"})

    def test_cards_before_the_handler_are_for_built_in_actions(self):
        """They are daemon code reading the real call, never something a manifest declares."""
        actions = Skills().actions
        for name in (*ASKS_FIRST, *REACHES, *SENDS):
            with self.subTest(name):
                self.assertEqual(actions[name]["source"], "built-in")

    def test_the_reach_card_shows_line_breaks_as_escapes(self):
        skills = Skills()
        asked = []

        async def no(ask):
            asked.append(ask)
            return False
        session = Session(skills, no)
        session.tainted = True
        arguments = '{"place": "Paris\nAction: time.now"}'    # a real line break
        _, result = asyncio.run(skills.execute("weather_forecast", arguments, session))
        self.assertTrue(result["declined"])
        self.assertTrue(asked[0].title.startswith("Let org.tuxistant.weather reach "))
        self.assertNotIn("\nAction: time.now", asked[0].detail)


class Offered(unittest.TestCase):
    """Lights and Home Assistant, each told to the model only once Settings holds its account,
    so neither costs the model accuracy for nothing, and Tapo can't take "the light" from a
    house that has no bulbs of its own. No folder of the user's is read and no skill starts."""

    def offered(self, **settings) -> set[str]:
        with tempfile.TemporaryDirectory() as folder:
            host = offline({**DEFAULTS, **settings}, user=Path(folder) / "skills")
            return {tool["name"] for tool in host.current().tools()}

    def test_each_is_offered_only_with_its_own_account(self):
        lights, home = {"lights_set", "lights_status"}, {"home_set", "home_status"}
        for settings, wanted in (({}, set()), (HOME, home), (TAPO, lights),
                                 ({**HOME, **TAPO}, lights | home)):
            with self.subTest(sorted(settings)):
                self.assertEqual(self.offered(**settings) & (lights | home), wanted)

    def test_half_an_account_is_none(self):
        for settings in ({"tapo_email": "fake@example.test"}, {"tapo_password": "made up"},
                         {**TAPO, "tapo_email": "  "}, {**TAPO, "tapo_password": ""}):
            with self.subTest(sorted(settings)):
                self.assertNotIn("lights_set", self.offered(**HOME, **settings))

    def test_not_offered_it_is_still_registered(self):
        with tempfile.TemporaryDirectory() as folder:
            skills = offline(dict(DEFAULTS), user=Path(folder) / "skills").current()
        self.assertLessEqual({"lights.set", "lights.status"}, set(skills.actions))
        self.assertFalse(skills.offered("lights.set") or skills.offered("lights.status"))


class Details(unittest.TestCase):
    """What Settings shows of a built-in skill comes from the code that builds the tool list."""

    def test_every_action_shown_is_the_tool_sent(self):
        from tuxistant.realtime import Realtime
        skills = Skills(config={**DEFAULTS, "mail_search": True, **HOME,
                                "server": "myserver.example:8080"})
        session = Realtime(skills.config, skills, lambda _event: None)._session()
        sent = {tool["name"]: tool for tool in session["tools"]}     # what session.update sends
        self.assertEqual(len(sent), len(skills.actions), "every action is offered here")
        for skill in skills.listing():
            found = json.loads(json.dumps(skills.details(skill["id"])))
            with self.subTest(skill["id"]):
                self.assertEqual([a["name"] for a in found["actions"]], list(
                    skills.skills[skill["id"]]["actions"]))
                for action in found["actions"]:
                    self.assertEqual(action["tool"], sent[action["tool"]["name"]])
                    self.assertTrue(action["module"].startswith("tuxistant."), action)
                self.assertEqual(found["source"], "built-in")
                self.assertTrue(found["file"].endswith(".yaml"))
                self.assertEqual(found["manifest"], Path(found["file"]).read_text())

    def test_the_module_named_is_where_the_code_is(self):
        skills = Skills()
        modules = {a["name"]: a["module"] for s in skills.listing()
                   for a in skills.details(s["id"])["actions"]}
        self.assertEqual(modules["weather.forecast"], "tuxistant.livedata",
                         "not the wrapper in tuxistant.skills")
        self.assertEqual(modules["news.headlines"], "tuxistant.livedata")
        self.assertEqual(modules["mail.search"], "tuxistant.mail")
        self.assertEqual(modules["shell.run"], "tuxistant.shellgate")
        self.assertEqual(modules["time.now"], "tuxistant.skills")

    def test_why_an_action_is_not_offered(self):
        skills = Skills()
        held = {a["name"]: a["held_back"] for s in skills.listing()
                for a in skills.details(s["id"])["actions"] if not a["offered"]}
        self.assertEqual(held, {"mail.search": "switched_off", "home.set": "not_set_up",
                                "home.status": "not_set_up"})

    def test_why_the_risk_is_what_it_is(self):
        from tuxistant.skills import risk_because
        for permissions, because in (
                ({}, []), ({"shell": False}, []), ({"network": ["home"]}, ["network"]),
                ({"network": True, "files_read": True}, ["network", "files_read"]),
                ({"network": True, "shell": True, "files_write": ["~"]}, ["shell", "files_write"])):
            with self.subTest(permissions):
                self.assertEqual(risk_because(permissions), because)
                self.assertEqual(bool(because), risk_of(permissions) != "low")
        self.assertEqual(Skills().details("org.tuxistant.trash")["risk_because"], ["files_write"])



if __name__ == "__main__":
    unittest.main()
