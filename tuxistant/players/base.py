"""What a plugin returns. Apart from the plugins, so each can import it."""
from typing import NamedTuple
from urllib.parse import quote


class Plan(NamedTuple):
    uri: str
    how: str            # "launch": given to the app as it starts, or to the one running.
    #                     "mpris": OpenUri on its BUS, after starting it if it isn't running
    outcome: str        # "plays"; "opens", a video that starts by itself; "page", to press play
    #                     on; or "searches"
    item: object        # the catalogue.Item it is for, or None for a search


def encoded(text: str) -> str:
    """Words for an address, with nothing left that an address would read as its own."""
    return quote(" ".join(str(text).split()), safe="")


def first(found, kinds: tuple) -> tuple:
    """The best item with an id of one of these kinds, and the kind, or (None, None). A kind of
    music, such as jazz, has none worth guessing at: the item named Jazz is Queen's album."""
    if found.genre:
        return None, None
    for item in found.items:
        for kind in kinds:
            if kind in item.ids:
                return item, kind
    return None, None
