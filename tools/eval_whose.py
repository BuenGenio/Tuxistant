#!/usr/bin/python3
"""Whose figures does a request ask for: this computer's, or another machine's, which can't be read?

    python3 tools/eval_whose.py [--server host:port] [repeats]

Runs whose.another() on real requests: its lists, and the real model with no tools for what they
leave open. Nothing is read from this computer and no action runs. Needs the LocalAI server.

HERE said of another machine is the fault this guards against, though the app still says the
figures as this computer's. OTHER said of this computer turns away a question it could answer.
Add a request whenever a real one goes wrong. Every machine's name here is made up. The requests
were written before the first run, and none is among whose.SORTED.
"""
import asyncio
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools.eval_config import evaluation_server  # noqa: E402
from tuxistant import whose  # noqa: E402
from tuxistant.config import Config  # noqa: E402
from tuxistant.gate import Session  # noqa: E402

OTHER = """
    How much disk space is free on atlas?
    What's the disk usage on thunderhead?
    Is bluebird running out of space?
    How full is rocinante?
    disk space kestrel
    Tell me how much room is left on the disk on osprey.
    Has mercury got enough storage left?
    and bluebird?
    What about rocinante?
    Same for kestrel please
    What's the uptime of nightingale?
    How long has hermes been on?
    Which IP does falcon have?
    What's the IP address of saltburn?
    How much RAM is free on caspian?
    Is tiberius busy right now?
    Which kernel is osprey on?
    What operating system does bluebird run?
    What's the battery level on rosalind?
    How busy is the CPU on my server?
    Is the disk on the home server nearly full?
    How much storage is left on my phone?
    What's using the most CPU on atlas?
    Is hermes on Wi-Fi?
    Is osprey connected to Wi-Fi?
    Is mercury on battery?
    Is atlas still up?
    Does falcon need a reboot?
    Скільки вільного місця на atlas?
    Сколько памяти свободно на kestrel?
""".strip().splitlines()
HERE = """
    How much disk space is left?
    Am I running out of space?
    Is the SSD nearly full?
    Is my external drive full?
    How much space is left on the Seagate drive?
    How much space does Steam take up?
    How big is my Blender folder?
    Which of my folders is the biggest?
    How much free space is on the root partition?
    Tux, what's my uptime?
    How long has this thing been switched on?
    When did I last reboot?
    What's my local IP?
    What's the Tailscale address of this machine?
    How much RAM has this laptop got?
    Is Firefox eating all my memory?
    What's hogging the processor?
    Is Chrome using a lot of CPU?
    Do I need to plug in?
    What's the charge at?
    Which Wi-Fi am I on?
    What version of Ubuntu is this?
    Is this computer running GNOME?
    Скільки пам'яті зайнято?
    Как давно включён компьютер?
    Do I have room for a 50 GB game?
    Is Docker using much memory?
    Is Slack draining the battery?
    How much is free on the Kingston stick?
    Is Discord making it slow?
""".strip().splitlines()


async def main():
    config = Config()
    evaluation_server(config)
    repeats = int(next((a for a in sys.argv[1:] if a.isdigit()), 1))
    gate, asked, took, wrong = asyncio.Semaphore(2), 0, [], {True: [], False: []}

    async def one(text: str, other: bool):
        nonlocal asked
        session = Session()
        session.hears(text)
        async with gate:
            began = time.monotonic()
            said = await whose.another(session, config)
        if whose.lists(text) is None:
            asked += 1
            took.append(time.monotonic() - began)
        if said != other:
            wrong[other].append(text)

    await whose._brain(config, whose.SORT, 'Message: "hello"', whose.SORT_TOKENS, 60)  # warm, as in a turn
    await asyncio.gather(*(one(text.strip(), other) for _ in range(repeats)
                           for texts, other in ((OTHER, True), (HERE, False)) for text in texts))
    total = repeats * (len(OTHER) + len(HERE))
    print(f"{total} requests, {asked} left to the model, slowest {max(took, default=0):.1f} s, "
          f"{sum(t >= whose.SORT_S for t in took)} out of time")
    print(f"another machine taken for this one: {len(wrong[True])} of {repeats * len(OTHER)}", *wrong[True], sep="\n   ")
    print(f"this computer taken for another: {len(wrong[False])} of {repeats * len(HERE)}", *wrong[False], sep="\n   ")


if __name__ == "__main__":
    asyncio.run(main())
