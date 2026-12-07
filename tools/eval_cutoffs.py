"""What stands in for the real desktop, phone, home and mail while the real handlers run:
tools/eval_flows.py and tests/test_realtime_live.py both use install(), so the two can't drift.

Every card is declined in an evaluation. That alone would not make it safe, as actions with no
card really run: one once opened the owner's CV on screen. So every way out that an action with
no card has is replaced below, and ACTIONS names, for every action there is, what it meets here.
tests/test_eval_config.py fails when an action is added and not named in ACTIONS.
"""
import contextlib
import importlib
import re
import tempfile
from pathlib import Path
from unittest import mock

from tests.mail_index import PROVIDER, SAMPLE, build
from tuxistant import apps, homeassistant, mail, media, timers
from tuxistant.skillhost import Offline

# Every action, and the stand-ins its real handler meets here. An empty entry is let run, and
# the comment says why that is safe.
ACTIONS = {
    # Read only, on this computer: the clock, disk and folder sizes, system facts, file search.
    "time.now": (), "disk.usage": (), "disk.folders": (), "system.info": (), "file.find": (),
    # Made-up services and processes answer for this computer, and a made-up server in place of
    # ssh, so neither the owner's own nor their server's list is ever printed or reached.
    "system.running": ("system._read", "serverstatus._run"),
    # The web and your own servers, by design: nothing private goes, and nothing at home moves.
    "weather.forecast": (), "news.headlines": (), "web.search": (), "research.run": (),
    "knowledge.answer": (), "translate.text": (),
    # Selected text comes from the session, which has none here.
    "translate.selection": (),
    # Each has a card for what it changes, and every card is declined. The shell is sandboxed.
    # Sending waits for a phone that is away first, as ringing does below.
    "file.trash": (), "shell.run": (), "phone.send": ("phone._activate", "phone._look_again"),
    # Runs others through Skills.execute, so each of them meets its own stand-ins.
    "task.run": (),
    # Reads which phones KDE Connect knows and their battery. Nothing is sent to one, and
    # GSConnect isn't asked to look for one that is away: that broadcasts on the network.
    "phone.battery": ("phone._look_again",),
    "phone.ring": ("phone._activate", "phone._look_again"),
    "file.open": ("files._launch",),
    # Opens a window with no card: the list is made up, and nothing is started. A folder of yours
    # goes to file.open's opener, so it isn't opened either.
    "app.open": ("apps._installed", "apps._default_for", "apps._launch", "files._launch"),
    "calendar.events": ("calendars.Eds", "calendars._backend"),
    "calendar.add": ("calendars.Eds", "calendars._backend"),
    # Thunderbird's index is a made-up one, so Online Accounts is never reached: blocked anyway.
    "mail.search": ("mail.ROOTS", "goamail._connect"),
    "media.control": ("media._connect", "media._wpctl"),
    "media.playing": ("media._connect", "media._wpctl"),
    # Starts a made-up player with a made-up find: Wikidata is never asked, nothing is started.
    "media.play": ("catalogue._get", "apps._installed", "apps._launch", "media._connect"),
    "timer.set": ("timers._attached", "timers.notify"),
    "timer.list": ("timers._attached", "timers.notify"),
    "timer.cancel": ("timers._attached", "timers.notify"),
    "home.set": ("homeassistant._opener.open", "homeassistant._connect", "homeassistant._call"),
    "home.status": ("homeassistant._opener.open", "homeassistant._connect",
                    "homeassistant._call"),
    # Code skills: offered, but no process is ever started, so no bulb is reached.
    "lights.set": ("mcp.SkillProcess",), "lights.status": ("mcp.SkillProcess",),
}
# Recipes are not named here: the evaluations read no folder of yours, and with
# TUX_EVAL_RECIPES=1 the four in tests/recipes get offline()'s handlers, which send and open
# nothing, so no recipe action ever runs in an evaluation.


def blocked(*_args, **_kwargs):
    raise RuntimeError("That is blocked in an evaluation.")


def _open_file(path):
    print(f"   (would open {path.name})")
    return True


def _no_look():
    """The phone still gets its few seconds to come back, read from GSConnect's list."""
    print("   (would ask GSConnect to look for the phone)")


def _made_up_app(desktop_id, name, kind="system", shown=True, generics=()) -> apps.App:
    return apps.App(desktop_id, name, f"/eval/applications/{desktop_id}", kind, shown,
                    apps._forms([name]), apps._forms(generics), frozenset(),
                    apps._words(apps._id_word(desktop_id)))


# Never the owner's list. "Backup now" is a home-folder shortcut whose file isn't there, so it is
# left alone with no card.
MADE_UP_APPS = [
    _made_up_app("firefox.desktop", "Firefox", generics=["Web Browser"]),
    _made_up_app("com.spotify.Client.desktop", "Spotify", "Flatpak"),
    _made_up_app("io.freetubeapp.FreeTube.desktop", "FreeTube", "Flatpak"),
    _made_up_app("dev.diegovsky.Riff.desktop", "Riff", "Flatpak", generics=["Music Player"]),
    _made_up_app("org.gnome.Ptyxis.desktop", "Terminal", generics=["Terminal"]),
    _made_up_app("org.gnome.Nautilus.desktop", "Files", generics=["File Manager"]),
    _made_up_app("org.gnome.Calculator.desktop", "Calculator", generics=["Calculator"]),
    _made_up_app("backup.desktop", "Backup now", "home"),
    _made_up_app(apps.SETTINGS_ID, "Settings", shown=False),
    _made_up_app("gnome-bluetooth-panel.desktop", "Bluetooth", shown=False),
    _made_up_app("gnome-display-panel.desktop", "Displays", shown=False),
    _made_up_app("gnome-sound-panel.desktop", "Sound", shown=False),
]


def _open_app(path, uri=None):
    print(f"   (would open {Path(path).name}{f' with {uri}' if uri else ''})")
    return True


class MadeUpWikidata:
    """In place of Wikidata: a few made-up finds, so an evaluation never sends the words out.
    Anything else is found as nothing, and the apps fall back on their own search."""
    ITEMS = {
        "epica": [("Q1", "Epica", "made-up symphonic metal band",
                   {"P1902": "0123456789abcdefghijkl"})],
        "nothing else matters": [("Q2", "Nothing Else Matters", "made-up single by Metallica",
                                  {"P1651": "abcdefghijk"})],
        "metallica": [("Q3", "Metallica", "made-up heavy metal band",
                       {"P1902": "abcdefghijkl0123456789"})],
        "jazz": [("Q4", "jazz", "made-up music genre", {"P31": "Q188451"})],
    }

    def __call__(self, params):
        if params["action"] == "wbsearchentities":
            found = self.ITEMS.get(" ".join(params["search"].casefold().split()), [])
            return {"search": [{"id": q, "label": label, "description": about}
                               for q, label, about, _claims in found]}
        wanted = params["ids"].split("|")
        return {"entities": {q: {"claims": self._claims(claims)}
                             for items in self.ITEMS.values()
                             for q, _label, _about, claims in items if q in wanted}}

    @staticmethod
    def _claims(claims):
        return {prop: [{"rank": "normal", "mainsnak": {"datavalue": {
            "value": {"id": value} if prop == "P31" else value}}}]
            for prop, value in claims.items()}


def _no_process(name, *_args, **_kwargs):
    return Offline({"name": name})


class NoCalendars:
    """In place of the real calendars: reading them would put the owner's week into a log, and
    adding has a card, which is declined here, but must not be able to write even so."""

    def calendars(self):
        return [{"id": "eval", "name": "Eval", "account": "", "shown": True, "default": True}]

    def writable(self, _uid):
        return True

    def events(self, _uid, first, _last):
        noon = first.replace(hour=12, minute=0)
        return [{"title": "Lunch with Sam", "all_day": False, "start": noon,
                 "end": noon.replace(hour=13)}]

    add = blocked


class MadeUpPlayer:
    """In place of the session bus: one player with a made-up song that does as it is told, so
    an evaluation never pauses the owner's music or reads what they are listening to."""

    def __init__(self):
        self.status, self.song = "Playing", 1

    async def call(self, _name, _path, _interface, member, _signature="", body=()):
        if member == "ListNames":
            return [[media.PREFIX + "eval"]]
        if member == "NameHasOwner":
            return [True]
        if member == "GetAll" and body[0] == media.ROOT:
            return [{"Identity": "Eval Player"}]
        if member == "GetAll":
            return [{"PlaybackStatus": self.status, "Metadata": {
                "xesam:title": f"Song {self.song}", "xesam:artist": ["The Evals"]}}]
        print(f"   (would send {member} to the player)")
        if member == "PlayPause":
            member = "Pause" if self.status == "Playing" else "Play"
        self.song += (member == "Next") - (member == "Previous") + (member == "OpenUri")
        self.status = {"Play": "Playing", "Pause": "Paused", "Stop": "Stopped",
                       "OpenUri": "Playing"}.get(member, self.status)
        return []

    def close(self):
        pass


class MadeUpVolume:
    """In place of wpctl: a volume that is only a number here."""

    def __init__(self):
        self.level, self.muted = 0.40, False

    def __call__(self, command, _sink, value=None):
        if command == "set-volume":
            self.level = float(value)
        if command == "set-mute":
            self.muted = value == "1"
        return f"Volume: {self.level:.2f}{' [MUTED]' if self.muted else ''}\n"


class NoHome:
    """In place of the real Home Assistant: an evaluation must never switch a real light or say
    whether the owner's door is locked. Service calls change this made-up house and nothing else."""
    MOVES = {"turn_on": "on", "turn_off": "off", "open_cover": "open", "close_cover": "closed",
             "lock": "locked", "unlock": "unlocked"}

    def __init__(self):
        self.states = {
            "light.kitchen": ("on", {"friendly_name": "Kitchen light", "brightness": 153}),
            "light.bedroom": ("off", {"friendly_name": "Bedroom lamp"}),
            "lock.front_door": ("locked", {"friendly_name": "Front door"}),
            "cover.garage_door": ("closed", {"friendly_name": "Garage door",
                                             "device_class": "garage"}),
            "scene.movie_time": ("unknown", {"friendly_name": "Movie time"}),
            "climate.heating": ("heat", {"friendly_name": "Heating", "temperature": 20,
                                         "current_temperature": 19, "min_temp": 7, "max_temp": 30}),
            "sensor.bedroom_temperature": ("19.5", {"friendly_name": "Bedroom temperature",
                                                    "device_class": "temperature",
                                                    "unit_of_measurement": "°C"}),
        }

    def one(self, entity_id):
        state, attributes = self.states[entity_id]
        return {"entity_id": entity_id, "state": state, "attributes": attributes}

    def call(self, _server, path, body=None, **_limits):
        if path == "/api/states":
            return [self.one(entity_id) for entity_id in self.states]
        if path.startswith("/api/states/"):
            return self.one(path.removeprefix("/api/states/"))
        if path == "/api/config":
            return {"unit_system": {"temperature": "°C"}}
        if path == "/api/template":
            return []
        service = path.rpartition("/")[2]
        print(f"   (would call {path.removeprefix('/api/services/')} in the home)")
        for entity_id in body["entity_id"]:
            state, attributes = self.states[entity_id]
            if service == "set_temperature":
                attributes["temperature"] = body["temperature"]
            does = ("turn_off" if state == "on" else "turn_on") if service == "toggle" else service
            self.states[entity_id] = (self.MOVES.get(does, state), attributes)
        return []


MADE_UP_SERVER = (b"@docker.service\nactive\n@exit 0\n"
                  b"@docker\nlocalai|localai/localai:latest|Up 3 days\n"
                  b"searxng|searxng/searxng:latest|Up 3 days (healthy)\n@exit 0\n"
                  b"@systemd\nnginx.service loaded active running nginx\n"
                  b"systemd-journald.service loaded active running Journal\n@exit 0\n")


MADE_UP_UNITS = ("docker.service loaded active running Docker Application Container Engine\n"
                 "nginx.service loaded active running A high performance web server\n")
# Each made-up process: its pid, its own name and its command line, which pgrep is matched on.
MADE_UP_PROCESSES = ((1187, "dockerd", "/usr/bin/dockerd -H fd://"),
                     (1203, "containerd", "/usr/bin/containerd"),
                     (2310, "firefox", "/usr/lib/firefox/firefox"))


def _made_up_read(*command):
    """In place of systemctl and pgrep on this computer: the owner's own services and processes,
    whose command lines may hold home paths, host names or tokens, never reach a log."""
    if command[:1] == ("systemctl",):
        return 0, "" if "--user" in command else MADE_UP_UNITS
    if command[:1] == ("pgrep",):
        found = "".join(f"{pid} {name}\n" for pid, name, line in MADE_UP_PROCESSES
                        if re.search(command[-1], line, re.I))
        return (0 if found else 1), found
    return blocked()


def _made_up_ssh(_argv, _env):
    """In place of ssh: the server in Settings is never reached from an evaluation."""
    print("   (would ask the server what is running)")
    return 0, MADE_UP_SERVER, b""


def _made_up_server(_config):
    """The address and token in Settings are never read."""
    return homeassistant._Server("http://eval.invalid", "eval.invalid", "a made-up home", "eval")


def stand_ins(folder: Path) -> dict:
    """Each way out, by the name ACTIONS uses, and what replaces it. New ones each time, so two
    runs never share a player, a home or a timer."""
    build(folder / "mail", SAMPLE)
    player = MadeUpPlayer()

    async def made_up_bus():
        return player

    return {
        "files._launch": _open_file,
        "apps._installed": lambda: list(MADE_UP_APPS),
        "apps._default_for": lambda scheme: "firefox.desktop" if scheme == "https" else None,
        "apps._launch": _open_app,
        "phone._activate": blocked,
        "phone._look_again": _no_look,
        "calendars.Eds": blocked,
        "calendars._backend": NoCalendars,
        "mail.ROOTS": (str(folder / "mail"),),
        "mail.FREEMAIL": mail.FREEMAIL | {PROVIDER},    # the made-up mailbox's senders use it
        "goamail._connect": blocked,    # the one way to Online Accounts and its tokens
        "media._connect": made_up_bus,
        "media._wpctl": MadeUpVolume(),
        "catalogue._get": MadeUpWikidata(),
        # With no store the timer actions refuse and write nothing, so this is not the safety:
        # it is what lets them be evaluated, on a file that goes away. Nothing here runs the
        # scheduler, and notify is blocked, so nothing set is ever said or shown.
        "timers._attached": timers.Store(folder / "timers.json"),
        "timers.notify": blocked,
        # This one alone keeps every request off the network: the module has no other way out.
        "homeassistant._opener.open": blocked,
        "homeassistant._connect": _made_up_server,
        "homeassistant._call": NoHome().call,
        "mcp.SkillProcess": _no_process,
        "serverstatus._run": _made_up_ssh,
        "system._read": _made_up_read,
    }


def owner(name: str):
    """The object and attribute a stand-in's name points at, as in "homeassistant._opener.open"."""
    first, *middle, attribute = name.split(".")
    found = importlib.import_module(f"tuxistant.{first}")
    for part in middle:
        found = getattr(found, part)
    return found, attribute


def install() -> contextlib.ExitStack:
    """Puts every stand-in in place until the stack it returns is closed."""
    with contextlib.ExitStack() as stack:
        folder = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="tuxistant-eval-")))
        for name, stand_in in stand_ins(folder).items():
            stack.enter_context(mock.patch.object(*owner(name), stand_in))
        return stack.pop_all()
