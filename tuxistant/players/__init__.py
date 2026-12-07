"""The apps that can be asked to play something by name, one plugin each.

A plugin only decides. Given what Wikidata found and the words asked for, it says which address
to hand its app and how, and does nothing itself: tuxistant/play.py starts the app or calls it, so
there is one way out to replace in a test or an evaluation. Each module has:

    NAME          what the app is called, out loud
    SAID          words that name it, as media._tokens() makes them, joined: "free tube" is freetube
    ALSO          words that name what it plays, for when the app itself isn't installed: a request
                  "on Spotify" can go to Riff, and "on YouTube" to FreeTube
    DESKTOP_IDS   its desktop files, as the system, Flatpak and Snap install it
    BUS           its own MPRIS name, if it opens an address over MPRIS, else ""
    plan(found, text)   a Plan, or None if it can't do anything with this

The address is always built here from an id in its service's own shape, or from the words with
every character that means something in an address encoded, never taken from Wikidata or the
model as it came.
"""
from . import freetube, riff, spotify
from .base import Plan  # noqa: F401  (what a plugin's plan() returns)

# The order a request that names no app tries them in, after one that is already open: music
# apps first, as "play Epica" means the band's songs before their videos.
PLUGINS = (spotify, riff, freetube)
