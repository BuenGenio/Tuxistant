"""Finding a song, an artist or an album by name, so an app can be asked to play it.

Wikidata holds the Spotify ids of most artists and of many albums and songs, and the YouTube ids
of many music videos, and asking it needs no key or account. Two requests: a search of its names,
then what the items found are. The words go to Wikimedia, as a question of fact does to
Wikipedia, which is why the skill declares the network.

Everything here is anyone's edit. Labels and descriptions are cleaned and cut, and only ever said
by the app. An id is kept only in the shape its service gives one, so an edit can choose which
song plays, but not what an address says.
"""
import http.client
import json
import re
import urllib.parse
import urllib.request
from typing import NamedTuple

from .knowledge import USER_AGENT
from .realtime import _opener
from .webfetch import clean

API = "https://www.wikidata.org/w/api.php"
LOOKUP_S = 6
MAX_BYTES = 4 << 20         # what a few big items' statements come to, at most
CANDIDATES = 8
MAX_QUERY_CHARS = 100
MAX_LABEL_CHARS = 60
MAX_ABOUT_CHARS = 60
# The statements read, by what they hold, and the shape each id must have.
IDS = {"P1902": "spotify_artist", "P2205": "spotify_album", "P2207": "spotify_track",
       "P1651": "youtube_video"}
SHAPES = {"spotify_artist": r"[0-9A-Za-z]{22}", "spotify_album": r"[0-9A-Za-z]{22}",
          "spotify_track": r"[0-9A-Za-z]{22}", "youtube_video": r"[0-9A-Za-z_-]{11}"}
GENRE = "Q188451"       # music genre, which jazz, rock music and blues are each an instance of
# Said around what is wanted, and never part of it: "some jazz", "songs by Epica", "the song
# Hurt", and the request itself, which the 4B often passes whole. "The" alone stays, as in The
# Phantom Agony.
LEADING = re.compile(r"^(?:play|put on|listen to|find|search for)\s+"
                     r"|^(?:some|a bit of|a little|any)\s+"
                     r"|^(?:the\s+)?(?:music|songs?|tracks?|stuff|something|anything|albums?"
                     r"|videos?)\s+(?:by|from|of|called)\s+"
                     r"|^the\s+(?:song|album|track|video|band|artist|group)\s+", re.IGNORECASE)
# Left at either end by the 4B, which once sent "Nothing Else Matters', ".
ENDS = " .,!?;:'\"`"
TRAILING = re.compile(r"\s+(?:music|songs?|tracks?|please)$", re.IGNORECASE)

NO_LOOKUP = "I can't reach Wikidata to look that up right now."


class Item(NamedTuple):
    label: str          # its name, cleaned
    about: str          # what Wikidata says it is, such as "1992 single by Metallica", cleaned
    ids: dict           # "spotify_artist" and the like, to an id in its own shape
    exact: bool         # its name, or another name of it, is what was asked for
    genre: bool


class Found(NamedTuple):
    items: list         # best first: those named exactly, then the rest, each in Wikidata's order
    genre: bool         # it is a kind of music, such as jazz: an app's own search fits that best


def wanted(what: str) -> str:
    """What to look for, without the words around it."""
    text = clean(str(what or ""), MAX_QUERY_CHARS).strip(ENDS)
    shorter = text
    for _ in range(3):      # "play some songs by Epica" is three of them
        shorter = LEADING.sub("", shorter)
    return TRAILING.sub("", shorter).strip(ENDS) or text


def _split(text: str) -> tuple[str, str]:
    """"Nothing Else Matters by Metallica" is a title and whose it is."""
    title, by, artist = (part.strip() for part in text.rpartition(" by "))
    return (title, artist) if by and title and artist else (text, "")


def _get(params: dict) -> dict:
    """The one way out, so a test or an evaluation has one thing to replace. The opener follows no
    redirect and no proxy, and the request carries nothing but the words."""
    url = API + "?" + urllib.parse.urlencode({**params, "format": "json"})
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with _opener.open(request, timeout=LOOKUP_S) as response:
            data = json.loads(response.read(MAX_BYTES))
    except (OSError, ValueError, http.client.HTTPException):
        raise LookupError(NO_LOOKUP) from None
    if not isinstance(data, dict) or "error" in data:
        raise LookupError(NO_LOOKUP)
    return data


def _search(text: str) -> list[dict]:
    found = _get({"action": "wbsearchentities", "search": text, "language": "en",
                  "uselang": "en", "type": "item", "limit": CANDIDATES}).get("search")
    return [hit for hit in found if isinstance(hit, dict) and re.fullmatch(r"Q\d+", str(
        hit.get("id")))] if isinstance(found, list) else []


def _values(claims: dict, prop: str) -> list:
    values = []
    for claim in claims.get(prop) or ():
        if not isinstance(claim, dict) or claim.get("rank") == "deprecated":
            continue
        snak = claim.get("mainsnak") if isinstance(claim.get("mainsnak"), dict) else {}
        value = snak.get("datavalue", {}).get("value") if isinstance(snak.get("datavalue"),
                                                                    dict) else None
        if value is not None:
            values.append(value)
    return values


def _ids(claims: dict) -> dict:
    ids = {}
    for prop, kind in IDS.items():
        for value in _values(claims, prop):
            if isinstance(value, str) and re.fullmatch(SHAPES[kind], value):
                ids[kind] = value
                break
    return ids


def _genre(claims: dict) -> bool:
    return any(isinstance(value, dict) and value.get("id") == GENRE
               for value in _values(claims, "P31"))


def _same(a: str, b: str) -> bool:
    return " ".join(a.casefold().split()) == " ".join(b.casefold().split())


def _item(hit: dict, entity: dict, text: str) -> Item:
    claims = entity.get("claims") if isinstance(entity.get("claims"), dict) else {}
    match = hit.get("match") if isinstance(hit.get("match"), dict) else {}
    label = str(hit.get("label") or "")
    about = str(hit.get("description") or "").split(";")[0]
    return Item(clean(label, MAX_LABEL_CHARS), clean(about, MAX_ABOUT_CHARS), _ids(claims),
                _same(label, text) or _same(str(match.get("text") or ""), text), _genre(claims))


def _items(text: str) -> list[Item]:
    hits = _search(text)
    if not hits:
        return []
    entities = _get({"action": "wbgetentities", "ids": "|".join(hit["id"] for hit in hits),
                     "props": "claims"}).get("entities")
    entities = entities if isinstance(entities, dict) else {}
    return [_item(hit, entities.get(hit["id"]) or {}, text) for hit in hits
            if isinstance(entities.get(hit["id"]), dict)]


def find(what: str) -> Found:
    """The items a request may mean, best first. Raises LookupError if Wikidata can't be asked."""
    text = wanted(what)
    title, artist = _split(text)
    items = _items(title) if artist else []
    if artist:      # "by Metallica" picks Metallica's, and is no use if nothing is
        items = [item for item in items if _mentions(item, artist)]
    if not items:
        items = _items(text)
    genre = any(item.exact and item.genre for item in items)
    return Found([item for item in items if item.exact] + [item for item in items
                                                           if not item.exact], genre)


def _mentions(item: Item, artist: str) -> bool:
    words = re.findall(r"\w+", artist.casefold())
    said = re.findall(r"\w+", f"{item.label} {item.about}".casefold())
    return bool(words) and all(word in said for word in words)


def said(item: Item) -> str:
    """How to name an item out loud: "Epica, Dutch musical group"."""
    return f"{item.label}, {item.about}" if item.about else item.label
