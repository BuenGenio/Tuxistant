"""Riff, a Spotify app for GNOME, Spotify Premium only.

Handed a Spotify address as it starts, or in the window already open, it opens that artist's,
album's or playlist's page and plays nothing: its MPRIS OpenUri says "Not implemented", and a
song's address it can't open at all (Riff 26.10, src/app/state/app_state.rs). It can't be given a
search either, so without an id from Wikidata there is nothing to hand it.

It gets https://open.spotify.com/ addresses, which it reads as well as spotify: ones, because
gio launch turns spotify:artist:x into spotify:///artist:x on the way (GLib issue 1886).
"""
from .base import Plan, first

NAME = "Riff"
SAID = ("riff",)
ALSO = ("spotify",)
DESKTOP_IDS = ("dev.diegovsky.Riff.desktop",)
BUS = ""


def plan(found, _text: str) -> Plan | None:
    item, kind = first(found, ("spotify_artist", "spotify_album"))
    if not item:
        return None
    return Plan(f"https://open.spotify.com/{kind.removeprefix('spotify_')}/{item.ids[kind]}",
                "launch", "page", item)
