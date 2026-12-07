"""Spotify's own app, from Spotify, Flathub or the Snap Store. It is built for x86-64 only, so this
plugin has run against a stand-in on a private bus and never against Spotify itself.

Its MPRIS OpenUri takes a spotify: address and plays it, a song, an album or an artist's songs, and
a search address opens its own search. That is how it gets one even when it has to be started
first, as gio launch would turn spotify:artist:x into spotify:///artist:x (GLib issue 1886).
"""
from .base import Plan, encoded, first

NAME = "Spotify"
SAID = ("spotify",)
ALSO = ()
DESKTOP_IDS = ("spotify.desktop", "com.spotify.Client.desktop", "spotify_spotify.desktop")
BUS = "org.mpris.MediaPlayer2.spotify"


def plan(found, text: str) -> Plan:
    item, kind = first(found, ("spotify_track", "spotify_album", "spotify_artist"))
    if item:
        return Plan(f"spotify:{kind.removeprefix('spotify_')}:{item.ids[kind]}", "mpris", "plays",
                    item)
    return Plan(f"spotify:search:{encoded(text)}", "mpris", "searches", None)
