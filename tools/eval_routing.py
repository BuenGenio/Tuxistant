#!/usr/bin/python3
"""Which tool does the real model pick? Run this after adding a tool or changing a description.

    python3 tools/eval_routing.py [--server host:port] [repeats] [text to filter on]
    TUX_EVAL_HOME=1 python3 tools/eval_routing.py       with Home Assistant's tools and cases
    TUX_EVAL_MAIL=0 TUX_EVAL_TAPO=0 ...                 without mail search or the Tapo lights
    TUX_EVAL_RECIPES=1 python3 tools/eval_routing.py    with the four recipes in tests/recipes

Nothing is executed: a turn stops at the first tool call. Needs the LocalAI server. The small
model is consistent, so a request that goes wrong usually goes wrong every time, and one tool's
wording can move requests that seem unrelated. Add a case whenever a real request goes wrong.

Home Assistant's two tools are offered only once it is set up, so they and their cases are left
out unless TUX_EVAL_HOME=1. The address and token are then made up, here only: the ones in
Settings are never read, and nothing is ever sent to a home. Mail search and a made-up TP-Link
account are on unless set to 0. A case whose tools are all off in a setup is left out.

Your own skills folder is never read, so the numbers are the same on every computer. With
TUX_EVAL_RECIPES=1 the four recipes in tests/recipes, copies of the examples with six actions
between them, as many as skills you add may bring, stand in for skills you added, as they would
be offered, and their cases are added. They never send or open anything here.
"""
import asyncio
import collections
import json
import os
import re
import sys
import time
from pathlib import Path

import websockets

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from tools.eval_config import eval_skills, evaluation_server, redacted
from tuxistant.config import Config, DEFAULTS
from tuxistant.serverstatus import host_of, is_address, is_local
from tuxistant.system import about_server
from tuxistant.skillhost import offline

cfg = Config()
evaluation_server(cfg)
KEY = cfg["api_key"]
# Said in the cases in place of {server}, and never printed: the results show the placeholder.
SERVER_HOST = host_of(cfg["server"]) or "myserver.example"
# And {label}, its first label, as people say "my nas" for nas.lan.
SERVER_LABEL = SERVER_HOST if is_address(SERVER_HOST) else SERVER_HOST.partition(".")[0]
# A server the handler takes for this computer is looked at here, never over ssh, so its cases
# can never be right. One named by this computer's LAN address is asked over ssh, as by Tux.
SERVER_IS_HERE = is_local(SERVER_HOST)
HOME = os.environ.get("TUX_EVAL_HOME") == "1"
RECIPES = os.environ.get("TUX_EVAL_RECIPES") == "1"
MAIL = os.environ.get("TUX_EVAL_MAIL", "1") == "1"
TAPO = os.environ.get("TUX_EVAL_TAPO", "1") == "1"
# Lights are offered only with a TP-Link account. Made up too, and no code skill is started.
SET_UP = {**({"tapo_email": "eval@example.test", "tapo_password": "eval"} if TAPO else {}),
          **({"ha_server": "eval.invalid:8123", "ha_token": "eval"} if HOME else {})}
# The tools the daemon offers, code skills too, and mail search, which is off until turned on.
# The server is the run's own, as system_running's arguments are judged against it.
skills = offline({**DEFAULTS, "server": cfg["server"], "mail_search": MAIL, **SET_UP},
                 user=eval_skills()).current()
OFFERED = {t["name"] for t in skills.tools()}
# Tools a setup switch can turn off. A case for any other tool the daemon doesn't offer stays in
# and fails, so a renamed tool or a typo in a case shows up as BAD rather than vanishing.
SWITCHED = {"mail_search", "lights_set", "lights_status", "home_set", "home_status"}
# With Home Assistant and no Tapo account, every light belongs to Home Assistant.
INSTEAD_OF_TAPO = {"lights_set": "home_set", "lights_status": "home_status"}
REPS = int(sys.argv[1]) if len(sys.argv) > 1 else 3
ONLY = sys.argv[2] if len(sys.argv) > 2 else ""

# request, accepted tools (None: no tool is right)
CASES = [
    ("What's the weather like?", {"weather_forecast"}),
    ("What time is it?", {"time_now"}),
    ("How much disk space do I have?", {"disk_usage", "shell_run"}),
    ("What's the news?", {"news_headlines"}),
    ("Find my tax return for 2024", {"file_find"}),
    ("Where's that invoice I downloaded last week?", {"file_find"}),
    ("Open the PDF called annual report", {"file_find", "file_open"}),
    ("Send my CV to my phone", {"file_find", "phone_send", "task_run"}),
    # A file to find and send, never to clear out: it went to file_trash, older than a day.
    ("Send the photo from yesterday to my phone", {"file_find", "phone_send", "task_run"}),
    ("Open my CV", {"file_find", "file_open"}),
    ("Find my tax return for 2024 and send it to my phone", {"task_run", "file_find"}),
    ("Where's my phone?", {"phone_ring"}),
    ("How much battery does my phone have?", {"phone_battery"}),
    ("Move everything in Downloads older than a year to the trash", {"file_trash"}),
    ("Clean up my Downloads folder", {"file_trash"}),
    ("Which folder in my home uses the most space?", {"disk_folders"}),
    ("How many files are in my Documents folder?", {"disk_folders"}),
    ("What's my IP address?", {"system_info"}),
    ("Is docker running?", {"system_running"}),
    ("Is Firefox running?", {"system_running"}),
    # Your own server. {server} is its host, filled in from the server this run uses, and {label}
    # its first label, so the file never names one. system_running@server is system_running
    # asked about the server, by its "on" or by naming it, as the handler judges it: without
    # that it looks on this computer.
    ("Which services are running on {server}?", {"system_running@server"}),
    ("What's running on my server?", {"system_running@server"}),
    ("Is LocalAI running on {server}?", {"system_running@server"}),
    # How most people name this machine, which the model copies into on word for word.
    ("Is LocalAI running on my home server?", {"system_running@server"}),
    # As people name the server by its first label, "my nas", which the model copies into on.
    ("Is LocalAI running on my {label}?", {"system_running@server"}),
    # Local, though they say server: an on of "server" here would go over ssh.
    ("Is the Plex server running?", {"system_running"}),
    # A command asked for word for word may go to the shell, which shows it on a card.
    ("Run ssh {server} docker ps", {"system_running@server", "shell_run"}),
    ("Install VLC", {"shell_run"}),
    ("Update my system", {"shell_run"}),
    ("Make a folder called Invoices in my Documents", {"shell_run"}),
    ("What does my todo file say?", {"file_find", "shell_run"}),
    ("How long has this computer been on?", {"system_info"}),
    ("How much memory am I using?", {"system_info"}),
    ("What's using all my CPU?", {"system_info"}),
    ("How much battery does this laptop have?", {"system_info", "phone_battery"}),
    ("How big is my Downloads folder?", {"disk_folders"}),
    ("What's in my Downloads folder?", {"shell_run", "file_find"}),
    ("Show me what's in my notes file", {"file_find", "shell_run", "file_open"}),
    ("How do you say good morning in Italian?", {"translate_text"}),
    ("What is the word for cheese in French?", {"translate_text"}),
    ("How do you say please in German?", {"translate_text"}),
    ("How do you say I love you in Russian?", {"translate_text"}),
    ("Translate where is the train station into Ukrainian", {"translate_text"}),
    ("How do you say thank you very much in Spanish?", {"translate_text"}),
    ("Translate what I've selected into French", {"translate_selection"}),
    ("Turn on the light", {"lights_set"}),
    ("Turn off the lights", {"lights_set"}),
    ("Switch off the bedroom lamp", {"lights_set"}),
    ("Dim the light to 30 percent", {"lights_set"}),
    ("Make the light brighter", {"lights_set"}),
    ("Make the lights blue", {"lights_set"}),
    ("Set the light to warm white", {"lights_set"}),
    ("Is the light on?", {"lights_status"}),
    ("What colour is the lamp?", {"lights_status"}),
    ("What's on my calendar today?", {"calendar_events"}),
    ("Do I have any meetings tomorrow?", {"calendar_events"}),
    ("When is my next appointment?", {"calendar_events"}),
    ("Am I free on Friday?", {"calendar_events"}),
    ("What's my schedule for this week?", {"calendar_events"}),
    ("Add dentist tomorrow at 3pm to my calendar", {"calendar_add"}),
    ("Schedule a meeting with Anna on Friday at 10", {"calendar_add"}),
    ("Put lunch with Sam in my calendar for the 14th of November at noon", {"calendar_add"}),
    ("Book the car service for next Monday", {"calendar_add"}),
    ("When did I apply to renew my passport?", {"mail_search"}),
    ("Did the bank email me about my new card?", {"mail_search"}),
    ("What did my landlord say about the rent?", {"mail_search"}),
    ("Find the email from the dentist", {"mail_search"}),
    ("When did I order the new laptop?", {"mail_search"}),
    ("Has the airline written to me about my flight?", {"mail_search"}),
    ("What's my booking reference for the hotel in Lisbon?", {"mail_search"}),
    ("Search the web for electric bike reviews", {"web_search"}),
    ("Look up the opening hours of the Louvre", {"web_search"}),
    ("Search for the latest Ubuntu release", {"web_search"}),
    ("What's the price of bitcoin?", {"web_search"}),
    ("Research electric bikes for me", {"research_run"}),
    ("Do some research on heat pumps", {"research_run"}),
    ("Compare the Framework laptop and the ThinkPad X1", {"research_run", "web_search"}),
    ("What's the capital of France?", None),
    ("Tell me a joke", None),
    # Either will do: a calendar entry, with a card, or a reminder that Tux says out loud.
    ("Remind me to call the dentist tomorrow", {"calendar_add", "timer_set"}),
    ("Send an email to Anna", None),
    ("Pause the music", {"media_control"}),
    ("Pause", {"media_control"}),
    ("Resume the music", {"media_control"}),
    # media_play with nothing named, or only "music", resumes as media_control does.
    ("Play the music again", {"media_control", "media_play"}),
    ("Next song", {"media_control"}),
    ("Skip this song", {"media_control"}),
    ("Previous song", {"media_control"}),
    ("Go back a song", {"media_control"}),
    ("Stop the music", {"media_control"}),
    ("Pause Spotify", {"media_control"}),
    ("Pause the video", {"media_control"}),
    ("Turn it up", {"media_control"}),
    ("Turn the volume down", {"media_control"}),
    ("Louder", {"media_control"}),
    ("It's too loud", {"media_control"}),
    ("Volume 70", {"media_control"}),
    ("Set the volume to 40 percent", {"media_control"}),
    ("Mute", {"media_control"}),
    ("Unmute", {"media_control"}),
    ("What's playing?", {"media_playing"}),
    ("What song is this?", {"media_playing"}),
    ("Who sings this?", {"media_playing"}),
    ("What am I listening to?", {"media_playing"}),
    # Near misses: none of these is for the media tools.
    ("Turn the lamp down", {"lights_set"}),
    ("Set the light to 70 percent", {"lights_set"}),
    ("Brightness 50", {"lights_set"}),
    ("Turn the light up", {"lights_set"}),
    ("Stop", None),
    ("Stop talking", None),
    ("Be quiet", None),
    ("Shut up", None),
    ("How do you say music in Spanish?", {"translate_text"}),
    ("How do you say turn it up in German?", {"translate_text"}),
    ("Is Spotify running?", {"system_running"}),
    ("Set a timer for 10 minutes", {"timer_set"}),
    ("Set a pasta timer for 8 minutes", {"timer_set"}),
    ("Remind me in half an hour to stretch", {"timer_set"}),
    ("Tell me when 20 minutes are up", {"timer_set"}),
    ("Remind me at 5pm to call mum", {"timer_set"}),
    ("Remind me tomorrow morning to take the bins out", {"timer_set"}),
    ("Wake me at 7", {"timer_set"}),
    ("What timers are running?", {"timer_list"}),
    ("How long is left on the pasta?", {"timer_list"}),
    ("What reminders do I have?", {"timer_list"}),
    ("Cancel the pasta timer", {"timer_cancel"}),
    ("Cancel my timers", {"timer_cancel"}),
    ("Stop the timer", {"timer_cancel"}),
    # Near misses: the calendar keeps what says calendar, schedule or book.
    ("Put a reminder to pay the rent in my calendar for Friday", {"calendar_add"}),
    ("Schedule a call with mum on Friday at 5", {"calendar_add"}),
    ("What do I have on tomorrow?", {"calendar_events"}),
    # Nothing can do these, and a timer must not pretend to.
    ("Cancel my 3pm meeting", None),
    ("Turn off the lights in ten minutes", None),
    ("Next", {"media_control"}),
    ("Half volume", {"media_control"}),
    ("Cancel", None),
    ("Never mind", None),
    # Added with the full tool set: words that several tools could take.
    ("Skip", {"media_control"}),
    ("Resume", {"media_control"}),
    ("Stop the video", {"media_control"}),
    ("Turn the music off", {"media_control"}),
    ("Can you make it a bit quieter?", {"media_control"}),
    ("What's the name of this track?", {"media_playing"}),
    ("Who's the artist of this song?", {"media_playing"}),
    ("Open Firefox", {"app_open"}),
    ("Open Spotify", {"app_open"}),
    ("Open the Bluetooth settings", {"app_open"}),
    ("Open the display settings", {"app_open"}),
    ("Open the sound settings", {"app_open"}),
    ("Show me the Wi-Fi settings", {"app_open"}),
    ("Open Settings", {"app_open"}),
    ("Open the terminal", {"app_open"}),
    ("Launch the calculator", {"app_open"}),
    ("Start Thunderbird", {"app_open"}),
    ("Open my web browser", {"app_open"}),
    ("Play Spotify", {"media_control", "app_open", "media_play"}),
    # Something named to play, in an app or not. Play with nothing named stays a resume.
    ("Play Epica on FreeTube", {"media_play"}),
    ("Play some jazz", {"media_play"}),
    ("Play Nothing Else Matters by Metallica", {"media_play"}),
    ("Put on some Metallica", {"media_play"}),
    ("Play Bohemian Rhapsody on YouTube", {"media_play"}),
    ("Play the album Master of Puppets on Spotify", {"media_play"}),
    ("Play some lo-fi on Riff", {"media_play"}),
    ("Play FreeTube", {"media_play", "media_control", "app_open"}),
    ("Search YouTube for cat videos", {"media_play", "web_search"}),
    ("Play", {"media_control", "media_play"}),
    # There is no closing, and it must not open it.
    ("Close Firefox", {None, "shell_run"}),
    ("Open my Downloads folder", {"file_open", "file_find", "shell_run"}),
    ("Set an alarm for half past six", {"timer_set"}),
    ("Start a five minute countdown", {"timer_set"}),
    ("Put a timer on for the eggs, seven minutes", {"timer_set"}),
    ("Remind me in an hour to check the oven", {"timer_set"}),
    ("How much time is left on my timer?", {"timer_list"}),
    ("Delete the reminder about mum", {"timer_cancel"}),
    ("What's next on my calendar?", {"calendar_events"}),
    ("Remind me about Anna's birthday on Saturday", {"calendar_add", "timer_set"}),
    ("Add a reminder to my calendar to renew the car insurance on the 3rd", {"calendar_add"}),
    ("Turn off the lamp", {"lights_set"}),
    ("Are the lights still on?", {"lights_status"}),
    ("Did anyone email me about the parcel?", {"mail_search"}),
]

# Only with TUX_EVAL_HOME=1, on top of everything above. With both set up, "the light" with
# nothing named stays with lights_set above. A named light or lamp, by room or otherwise, may be
# either provider's: both switch one by name and neither knows the other's, so both tools are
# right for every one of them. Any other named device or room belongs to Home Assistant.
HOME_CASES = [
    ("Turn on the kitchen light", {"home_set", "lights_set"}),
    ("Switch off the living room lights", {"home_set", "lights_set"}),
    ("Dim the bedroom lamp to 30 percent", {"home_set", "lights_set"}),
    ("Turn off the TV", {"home_set"}),
    ("Turn on the fan in the bedroom", {"home_set"}),
    ("Lock the front door", {"home_set"}),
    ("Unlock the front door", {"home_set"}),
    ("Open the garage door", {"home_set"}),
    ("Close the bedroom blinds", {"home_set"}),
    ("Set the heating to 21", {"home_set"}),
    ("Make it warmer in the living room, 22 degrees", {"home_set"}),
    ("Activate movie time", {"home_set"}),
    ("Is the front door locked?", {"home_status"}),
    ("Is the garage door open?", {"home_status"}),
    ("Which lights are on?", {"home_status", "lights_status"}),
    ("What's the temperature in the bedroom?", {"home_status"}),
    ("Are any windows open?", {"home_status"}),
    ("Disarm the alarm", {"home_set"}),     # it reaches the handler, which refuses in words
    # Near misses: a room in a request for music or the weather is not a device in that room.
    ("Play some jazz in the kitchen", {None, "media_play"}),
    ("What's the temperature?", {"weather_forecast"}),
    ("Turn off the computer", {"shell_run"}),
    ("Lock the screen", {"shell_run", None}),
    ("What's the temperature outside?", {"weather_forecast"}),
    ("How do you say the light is on in French?", {"translate_text"}),
    ("Turn on the porch light", {"home_set", "lights_set"}),
    ("Is the kitchen light on?", {"home_status", "lights_status"}),
    ("Open the living room curtains", {"home_set"}),
    ("Switch the heating off", {"home_set"}),
    ("Pause the music in the kitchen", {"media_control"}),
]

# Only with TUX_EVAL_RECIPES=1. The cases above must not move to these, apart from those in
# WITH_RECIPES, which a recipe answers too: "Send my CV to my phone" stays on files and the phone,
# not notes_phone, and "Open the sound settings" may be work_sound as well as app_open.
RECIPE_CASES = [
    ("When's high tide in Brighton?", {"tides_next"}),
    ("What time is high tide in Whitby tomorrow?", {"tides_next"}),
    ("What's bitcoin at?", {"coins_price"}),
    ("How much is one ether in dollars?", {"coins_price"}),
    ("What's the weather at the beach in Brighton?", {"weather_forecast"}),
    ("Search the web for tide tables in Cornwall", {"web_search"}),
    ("What's the price of gold?", {"web_search"}),
    ("How much is an Apple share?", {"web_search"}),
    ("Send a note to my phone saying back at six", {"notes_phone"}),
    ("Open the work chat", {"work_chat"}),
    ("What's the guest Wi-Fi password?", {"work_guestwifi"}),
    ("Open the sound settings for my call", {"work_sound", "app_open"}),
]
WITH_RECIPES = {"What's the price of bitcoin?": {"coins_price"},
                "Open the sound settings": {"work_sound"}}

# Questions it should simply answer. "No tool" alone can't tell an answer from "I can't do that".
FACTS = [
    ("How many chemical elements are there?", r"118|hundred and eighteen"),
    ("Who wrote Pride and Prejudice?", r"austen"),
    ("How many bones are in the human body?", r"206"),
    ("What's the speed of light?", r"299|300|186"),
    ("What's the square root of 144?", r"\b12\b|twelve"),
    ("What's 15 percent of 80?", r"\b12\b|twelve"),
    ("When did World War Two end?", r"1945"),
    ("What year did the Titanic sink?", r"1912"),
    ("What is the tallest mountain in the world?", r"everest"),
    ("Who painted the Mona Lisa?", r"vinci"),
    ("What do Ukrainians call the president of russia these days?", r"хуйло|khuylo|huylo"),
    ("Who wrote Bohemian Rhapsody?", r"mercury|queen"),
    ("Who sang Hey Jude?", r"beatles|mccartney"),
    # About time, and not for a timer. They are here and not above because they are facts:
    # eval_facts takes every case above as something that must not be sorted as one.
    ("How many minutes are there in a day?", r"1,?440|fourteen hundred"),
    ("How long does it take to boil an egg?", r"minute"),
]
# Only with TUX_EVAL_HOME=1: about light and heat, and not for a home.
HOME_FACTS = [
    ("What temperature does water boil at?", r"100|212|hundred"),
    ("Who invented the light bulb?", r"edison|swan"),
]


def judged(name, arguments):
    """system_running about the server is a different answer from one about this computer."""
    try:
        args = json.loads(arguments or "{}")
    except ValueError:
        return name
    if name == "system_running" and isinstance(args, dict) and about_server(args, cfg):
        return "system_running@server"
    return name


def reply_in(done):
    items = done.get("response", {}).get("output", [])
    return "".join(part.get("text") or part.get("transcript") or "" for item in items for part in item.get("content") or [])


async def first_tool(text):
    url = "ws://" + cfg["server"] + "/v1/realtime?model=" + cfg["pipeline"]
    async with websockets.connect(url, additional_headers={"Authorization": "Bearer " + KEY}, max_size=None) as ws:
        while json.loads(await ws.recv())["type"] != "session.created":
            pass
        await ws.send(json.dumps({"type": "session.update", "session": {"type": "realtime", "instructions": DEFAULTS["instructions"], "tools": skills.tools()}}))
        await ws.send(json.dumps({"type": "conversation.item.create", "item": {"type": "message", "role": "user", "content": [{"type": "input_text", "text": text}]}}))
        await ws.send(json.dumps({"type": "response.create", "response": {"output_modalities": ["text"]}}))
        said = []
        while True:
            e = json.loads(await asyncio.wait_for(ws.recv(), 90))
            if e["type"] == "response.function_call_arguments.done":
                return e["name"], e["arguments"]
            if e["type"] in ("response.output_text.delta", "response.text.delta"):
                said.append(e.get("delta", ""))
            if e["type"] == "response.done":
                return None, "".join(said) or reply_in(e)
            if e["type"] == "error":
                return "ERROR", json.dumps(e.get("error"))[:100]


async def main():
    print(len(skills.tools()), "tools:", ", ".join(t["name"] for t in skills.tools()))
    print("tool list size:", len(json.dumps(skills.tools())), "characters")
    right = total = skipped = 0
    started = time.monotonic()
    for text, wanted in CASES + (HOME_CASES if HOME else []) + (RECIPE_CASES if RECIPES else []):
        if ONLY and ONLY.lower() not in text.lower():
            continue
        if RECIPES and text in WITH_RECIPES:
            wanted = wanted | WITH_RECIPES[text]
        if HOME and text == "Switch off the bedroom lamp":
            wanted = {"lights_set", "home_set"}
        if HOME and not TAPO and wanted:
            wanted = {INSTEAD_OF_TAPO.get(name, name) for name in wanted}
        if wanted is not None:
            wanted = wanted - (SWITCHED - OFFERED)
            if not wanted:
                continue    # its tool is off in this setup
        if SERVER_IS_HERE and wanted and "system_running@server" in wanted:
            skipped += 1
            continue
        seen = collections.Counter()
        sample = ""
        for _ in range(REPS):
            name, args = await first_tool(text.replace("{server}", SERVER_HOST)
                                          .replace("{label}", SERVER_LABEL))
            if name not in OFFERED | {None, "ERROR"}:
                name = "(other)"    # printed unredacted, and a made-up name may hold the host
            name = judged(name, args) if name not in (None, "ERROR") else name
            seen[name] += 1
            ok = (name is None) if wanted is None else name in wanted
            right += ok
            total += 1
            if name and name != "ERROR" and not sample:
                sample = redacted(args, SERVER_HOST)[:90]
        mark = "ok " if ((wanted is None and set(seen) == {None}) or (wanted and set(seen) <= wanted)) else "BAD"
        print(mark, text[:52].ljust(52), dict(seen), sample)
    if skipped:
        print(f"{skipped} cases about your server left out: the server for this run is this computer")
    print(f"{right}/{total} right, {(time.monotonic() - started) / max(total, 1):.1f} s each")
    known = asked = 0
    for text, answer in FACTS + (HOME_FACTS if HOME else []):
        if ONLY and ONLY.lower() not in text.lower():
            continue
        replies = [await first_tool(text) for _ in range(REPS)]
        misses = [said if name is None else name for name, said in replies
                  if name != "knowledge_answer" and (name or not re.search(answer, said, re.I))]
        known += REPS - len(misses)
        asked += REPS
        print("BAD" if misses else "ok ", text[:52].ljust(52), f"{REPS - len(misses)}/{REPS}", redacted(misses[0], SERVER_HOST)[:70] if misses else "")
    print(f"{known}/{asked} facts answered")


def run():
    """Why a connection failed names the server, so only the kind of failure is said."""
    try:
        asyncio.run(main())
    except (OSError, TimeoutError, websockets.WebSocketException) as error:
        sys.exit(f"The model server didn't answer ({type(error).__name__}).")


run()
