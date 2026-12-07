"""Playing a song, an artist, an album or a video by name, in an app that can be handed one.

"Play Epica on FreeTube" names something to find and an app to find it in. Wikidata is asked
what Epica is (tuxistant/catalogue.py), the app's plugin (tuxistant/players/) says which address
to hand it, and this starts the app with that address or, for Spotify, gives it over MPRIS. A
request that names nothing to find, "play Spotify", starts or resumes that app, and "play" alone
resumes whatever is paused, as media.control does.

Nothing the model writes reaches a command line or a D-Bus call as it came. The address is built
by a plugin from an id in its service's own shape, or from the words with every character that
means something in an address encoded, and it goes only to a desktop file from Gio's own list
that a package installed, or to the MPRIS name of the one app that takes it. What Wikidata says
is anyone's edit, so every reply is said by the app and never handed back to the model.
"""
import asyncio
import threading
import time

from . import apps, catalogue, media
from .gate import APP_SAYS, Speak
from .players import PLUGINS

AGAIN_S = 5         # a 4B often sends the same call twice in one reply
START_S = 15        # for an app started to be handed an address over MPRIS to show up
SETTLED_S = 1.0     # after it shows up, before it is told anything: it may not be listening yet
POLL_S = 0.25
MAX_WHAT_CHARS = 100
NAMES = "FreeTube, Riff or Spotify"
# What a small model puts where the thing to play goes when nobody named one.
NOTHING_NAMED = media.NOT_NAMES | {"something", "anything", "stuff", "some", "please", "play",
                                   "start", "resume", "again", "now", "back"}
JOINERS = {"on", "in", "with", "using", "via", "through", "from"}

NONE_HERE = f"I can play things by name in {NAMES}, and none of them is installed here."
NOT_HERE = "{name} isn't installed here."
NOT_OURS = f"I can only play things by name in {NAMES}."
WONT_OPEN = "{name} wouldn't open."
DIDNT_START = "{name} didn't start in time, so I couldn't hand it that."
DIDNT_TAKE = "{name} didn't take that."
RIFF_ALONE = "I couldn't find {what} on Spotify, and Riff can't search by itself."
RIFF_OFFLINE = catalogue.NO_LOOKUP + " Riff can't search by itself."
PLAYING = "Playing {item} in {name}."
STARTED_NOT = "I asked {name} to play {item} and it hasn't started."
OPENING = "Opening {item} in {name}."
PAGE = "Opening {item} in {name}. Press play there: {name} can't be started from here."
SEARCHING = "Here's what {name} finds for {what}."
OPENING_APP = "Opening {name}."


def _words(text) -> list[str]:
    return media._tokens(text)


def _joined(text) -> str:
    return "".join(word for word in _words(text) if word not in NOTHING_NAMED)


def _app_word(word: str) -> bool:
    return any(word in (*plugin.SAID, *plugin.ALSO) for plugin in PLUGINS)


def _asked(args: dict) -> tuple[str, str]:
    """What to find and the app named, as plain text. The model puts "on FreeTube" in what to
    find as often as in the app, and an app alone there: "play Spotify"."""
    what = " ".join(str(args.get("what") or "").split())[:MAX_WHAT_CHARS]
    app = " ".join(str(args.get("app") or "").split())[:MAX_WHAT_CHARS]
    words = what.split(" ")
    for size in (1, 2):     # "on Spotify", "on Free Tube"
        tail = " ".join(words[-size:])
        if (len(words) > size + 1 and words[-size - 1].casefold() in JOINERS
                and _app_word(_joined(tail))):
            app, what = app or tail, " ".join(words[:-size - 1])
            break
    if not app and _app_word(_joined(what)):
        app, what = what, ""
    what = catalogue.wanted(what)
    return ("" if not _joined(what) else what), app


def sends(args: dict, _config) -> bool:
    """Whether the words go anywhere: a lookup or an app's own search. Starting or resuming an
    app sends nothing, so it needs no card after something private was read."""
    return bool(_asked(args)[0])


def _installed() -> list[tuple]:
    """(plugin, desktop entry) for each app here, in PLUGINS order. Only one a package installed:
    an entry in the home folder could run anything with the address it is given."""
    entries = {entry.id: entry for entry in apps._installed() if entry.kind in apps.PACKAGED}
    found = []
    for plugin in PLUGINS:
        if entry := next((entries[i] for i in plugin.DESKTOP_IDS if i in entries), None):
            found.append((plugin, entry))
    return found


def _named(installed: list, said: str) -> tuple:
    """The app a spoken name means. Spotify is Riff when only Riff is here, and YouTube FreeTube."""
    word = _joined(said)
    for words in ("SAID", "ALSO"):
        for plugin, entry in installed:
            if word in getattr(plugin, words):
                return plugin, entry
    for plugin in PLUGINS:
        if word in (*plugin.SAID, *plugin.ALSO):
            raise ValueError(NOT_HERE.format(name=plugin.NAME))
    raise ValueError(NOT_OURS)


def _players() -> list[dict]:
    try:
        return media._run(media._players())
    except ValueError:      # no session bus: then nothing is open that we could tell
        return []


def _open(plugin, players: list) -> bool:
    return bool(media._named(players, plugin.NAME))


def _resume(choice: tuple | None) -> str:
    """Play with nothing named: the app named, resumed if it is open and started if it isn't,
    or whatever was paused."""
    if choice is None:
        return media._run(media._act("play", None))
    plugin, entry = choice
    if _open(plugin, _players()):
        return media._run(media._act("play", plugin.NAME))
    if not _launch(entry, None):
        raise ValueError(WONT_OPEN.format(name=plugin.NAME))
    return OPENING_APP.format(name=plugin.NAME)


def _look(what: str) -> tuple:
    """What Wikidata knows by that name, and whether it could be asked."""
    try:
        return catalogue.find(what), True
    except LookupError:
        return catalogue.Found([], False), False


def _choose(choices: list, found, what: str, players: list) -> tuple | None:
    """The app and what to hand it. One that is open wins if it can do anything with this, then
    one that will play it, then the first that can do anything."""
    planned = [(plugin, entry, plugin.plan(found, what)) for plugin, entry in choices]
    able = [choice for choice in planned if choice[2]]
    for prefer in (lambda c: _open(c[0], players), lambda c: c[2].outcome in ("plays", "opens"),
                   lambda c: True):
        if picked := next((choice for choice in able if prefer(choice)), None):
            return picked
    return None


def play(args: dict, _config) -> str:
    what, app = _asked(args)
    installed = _installed()
    if not installed:
        raise ValueError(NONE_HERE)
    choice = _named(installed, app) if _joined(app) else None
    if not what:
        return _resume(choice)
    players = [] if choice else _players()
    choices = [choice] if choice else installed
    found, asked = _look(what)
    picked = _choose(choices, found, what, players)
    if picked is None:      # only Riff is here, or was named, and Wikidata gave it nothing
        raise ValueError(RIFF_ALONE.format(what=what) if asked else RIFF_OFFLINE)
    return _carry_out(*picked, what)


def _carry_out(plugin, entry, plan, what: str) -> str:
    name, item = plugin.NAME, _named_item(plan.item)
    if not _again((entry.id, plan.uri)):
        if plan.how == "mpris":
            started = media._run(_hand_over(plugin, entry, plan.uri, plan.outcome == "plays"))
            if not started:
                return STARTED_NOT.format(name=name, item=catalogue.said(plan.item) + ",")
        elif not _launch(entry, plan.uri):
            raise ValueError(WONT_OPEN.format(name=name))
        _remember((entry.id, plan.uri))
    if plan.outcome == "searches":
        return SEARCHING.format(name=name, what=what)
    sentence = {"plays": PLAYING, "opens": OPENING, "page": PAGE}[plan.outcome]
    return sentence.format(name=name, item=item)


def _named_item(item) -> str:
    """"Epica, Dutch musical group," with its comma, to sit inside a sentence."""
    return item and catalogue.said(item) + ("," if item.about else "")


def _launch(entry, uri: str | None) -> bool:
    return apps._launch(entry.path, uri)


async def _hand_over(plugin, entry, uri: str, plays: bool) -> bool:
    """OpenUri on the app's own name, after starting it if it isn't running. Whether it is
    playing afterwards, read back from it, for an address that should play."""
    bus = await media._connect()
    try:
        if not await _owned(bus, plugin.BUS):
            await _start(bus, plugin, entry)
        before = await media._state(bus, plugin.BUS)
        try:
            await bus.call(plugin.BUS, media.OBJECT, media.PLAYER, "OpenUri", "s", [uri])
        except media.Refused as e:
            raise ValueError(DIDNT_TAKE.format(name=plugin.NAME)) from e
        return not plays or await _playing(bus, plugin.BUS, before)
    finally:
        bus.close()


async def _owned(bus, name: str) -> bool:
    try:
        return bool((await bus.call(media.DBUS, media.DBUS_PATH, media.DBUS, "NameHasOwner", "s",
                                    [name]))[0])
    except (media.Refused, LookupError, TypeError):
        return False


async def _start(bus, plugin, entry) -> None:
    if not await asyncio.to_thread(_launch, entry, None):
        raise ValueError(WONT_OPEN.format(name=plugin.NAME))
    deadline = asyncio.get_running_loop().time() + START_S
    while not await _owned(bus, plugin.BUS):
        if asyncio.get_running_loop().time() >= deadline:
            raise ValueError(DIDNT_START.format(name=plugin.NAME))
        await asyncio.sleep(POLL_S)
    await asyncio.sleep(SETTLED_S)


async def _playing(bus, name: str, before: dict | None) -> bool:
    """Playing something other than before, within the time any player gets to show it."""
    deadline = asyncio.get_running_loop().time() + media.SETTLE_S
    while True:
        now = await media._state(bus, name)
        if now and now["status"] == "playing" and (not before or now["mark"] != before["mark"]
                                                   or before["status"] != "playing"):
            return True
        if asyncio.get_running_loop().time() >= deadline:
            return False
        await asyncio.sleep(media.POLL_S)


# Only what was really handed over, so a second copy after a failure tries again.
_handed: dict = {}
_handed_lock = threading.Lock()


def _again(key: tuple) -> bool:
    with _handed_lock:
        return time.monotonic() - _handed.get(key, -AGAIN_S) < AGAIN_S


def _remember(key: tuple) -> None:
    with _handed_lock:
        _handed[key] = time.monotonic()


def _spoken(args: dict, config, session) -> dict:
    """Everything here is said by the app: a title from Wikidata is anyone's edit."""
    try:
        text = play(args, config)
    except (ValueError, LookupError, RuntimeError) as error:
        text = str(error)
    session.after.append(Speak(text, config["voice"]))
    return {APP_SAYS: True}


HANDLERS = {"media.play": _spoken}
