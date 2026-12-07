"""FreeTube, a YouTube app.

It takes a YouTube address as the last thing on its command line, as it starts or, handed on, in
the window already open. A video's address opens the video, which plays unless its "Autoplay
Videos" setting is off. A results address opens FreeTube's own search, which goes through
whatever FreeTube is set to use, its own requests to YouTube or an Invidious server: Tux never
asks YouTube anything.
"""
from .base import Plan, encoded, first

NAME = "FreeTube"
SAID = ("freetube",)
ALSO = ("youtube",)
DESKTOP_IDS = ("io.freetubeapp.FreeTube.desktop", "freetube.desktop",
               "freetube_freetube.desktop")
BUS = ""    # Electron's player is chromium.instance<pid>, and takes no address


def plan(found, text: str) -> Plan:
    item, _kind = first(found, ("youtube_video",))
    if item:
        return Plan(f"https://www.youtube.com/watch?v={item.ids['youtube_video']}", "launch",
                    "opens", item)
    return Plan(f"https://www.youtube.com/results?search_query={encoded(text)}", "launch",
                "searches", None)
