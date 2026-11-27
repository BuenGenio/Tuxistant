"""When a question about mail says the mail came, read from the question's own words.

"What did my landlord say last week?" asks about mail that came last week. A range only says which
mails are read first: the search is the one made with no range, every word of the question and all,
and of the mails it gives those from then go ahead of the rest, which follow in the order they had
(see mail._then_first). So a range read wrong has the wrong days' mail read first, and hides none.

Only a question with one of these plain phrases in it is read, each into a range of whole days in
the local time zone: today, yesterday, the day before yesterday, this or last week, month or year,
"in" a month, with its year or not, or "in" a year, "on" a weekday, a date, a number of days or
weeks "ago" (that day, or that week), and "since", "before" or "after" one of those but the last.
In English, and in Russian and Ukrainian, the languages whose small words mail.MAIL_FILLER knows. A
month or a date said without a year is the last one that has begun: in November, "in December" is
last December. A weekday is the last one before today, so today's own name could be either and
isn't read. A week starts on Monday.

Anything else is no range, and the mails are read in the order the search gave them, as they were
before any of this. So the phrase has to stand on its own (_alone): no other word for a time
anywhere in the question ("on Friday last week", "the Week 12 report", "What did May send on
Monday?"), nothing but spaces round its words ("Monday-Tuesday", "March 1-5", "Monday.com", "May 5,
2025"), but for the question's own last stop, and none of the words next to it that would make it
one end of a range, a guess, a day counted from it, what a thing is for or days ruled out ("two or
three days ago", "until Friday", "about a week ago", "since 3 days ago", "the bill for last month",
"apart from yesterday", "с 1 до 5 мая"). Those are lists of words, so a word they don't hold gets
through: "after Monday at 5pm" is read from Tuesday, "last week but one" as last week.

The same words can say when something happens rather than when the mail about it came: "When is
my flight in December?", "Will the parcel come on Monday?", "What have I booked on Friday?". So
none counts in a question that looks ahead, talks of a plan or a booking, or is in the present
perfect, and those that could look either way, today, this week, month or year, a month, a year,
a weekday, a date, and before or after one, count only in a question about the past, or straight
after a word for mail: "Did the bank write on Monday?", "emails from today". Yesterday, last week,
month or year, days or weeks ago, and since look back whatever the question.
"""
import re
from datetime import date, datetime, timedelta
from typing import NamedTuple

WORD = re.compile(r"[^\W_]+(?:'[^\W_]+)*")
APOSTROPHES = str.maketrans("’‘ʼ`", "''''")     # one for one, so places stay put
DAY = timedelta(days=1)
EARLIEST_YEAR = 1990


def _numbered(words: str, first: int = 0) -> dict[str, int]:
    return {word: number for number, word in enumerate(words.split(), first)}


# Each language's names, in the forms its questions use them in.
MONTHS = _numbered("january february march april may june july august september october november "
                   "december", 1)
WEEKDAYS = _numbered("monday tuesday wednesday thursday friday saturday sunday")
MONTHS_IN = {   # в мае, у травні
    **_numbered("январе феврале марте апреле мае июне июле августе сентябре октябре ноябре "
                "декабре", 1),
    **_numbered("січні лютому березні квітні травні червні липні серпні вересні жовтні "
                "листопаді грудні", 1)}
MONTHS_OF = {   # с мая, 5 мая, з травня, 5 травня
    **_numbered("января февраля марта апреля мая июня июля августа сентября октября ноября "
                "декабря", 1),
    **_numbered("січня лютого березня квітня травня червня липня серпня вересня жовтня "
                "листопада грудня", 1)}
WEEKDAYS_ON = {     # в понедельник, у понеділок
    **_numbered("понедельник вторник среду четверг пятницу субботу воскресенье"),
    **_numbered("понеділок вівторок середу четвер п'ятницю суботу неділю")}
WEEKDAYS_OF = {     # с понедельника, з понеділка
    **_numbered("понедельника вторника среды четверга пятницы субботы воскресенья"),
    **_numbered("понеділка вівторка середи четверга п'ятниці суботи неділі")}
NUMBERS = {"a": 1, "an": 1, **_numbered("one two three four five six seven eight nine ten eleven "
                                         "twelve", 1),
           "один": 1, "одну": 1, "два": 2, "две": 2, "три": 3, "четыре": 4, "пять": 5, "шесть": 6,
           "семь": 7, "дві": 2, "чотири": 4, "п'ять": 5, "шість": 6, "сім": 7}
# "<number> <unit> ago", and the unit alone for one: "неделю назад", "тиждень тому".
AGO = {"ago": "en", "назад": "ru", "тому": "uk"}
UNITS = {"en": {"day": "day", "days": "day", "week": "week", "weeks": "week"},
         "ru": {"день": "day", "дня": "day", "дней": "day", "неделю": "week", "недели": "week",
                "недель": "week"},
         "uk": {"день": "day", "дні": "day", "днів": "day", "тиждень": "week", "тижні": "week",
                "тижнів": "week"}}
ONE_UNIT = frozenset(("day", "week", "день", "неделю", "тиждень"))
# Fixed phrases: (looks back only, unit, how many back). Not "за прошлый месяц", which is as
# often what a bill is for as when a mail came.
FIXED = {}
for _phrases, _fixed in (
        ("today|earlier today|this morning|this afternoon|this evening|сегодня|сьогодні",
         (False, "day", 0)),
        ("yesterday|вчера|вчора|учора", (True, "day", 1)),
        ("the day before yesterday|позавчера|позавчора", (True, "day", 2)),
        ("this week|earlier this week|на этой неделе|цього тижня|на цьому тижні",
         (False, "week", 0)),
        ("last week|на прошлой неделе|минулого тижня|на минулому тижні", (True, "week", 1)),
        ("this month|earlier this month|в этом месяце|цього місяця|у цьому місяці"
         "|в цьому місяці", (False, "month", 0)),
        ("last month|в прошлом месяце|минулого місяця|у минулому місяці|в минулому місяці",
         (True, "month", 1)),
        ("this year|earlier this year|в этом году|цього року|у цьому році|в цьому році",
         (False, "year", 0)),
        ("last year|в прошлом году|минулого року|торік|у минулому році|в минулому році",
         (True, "year", 1))):
    for _phrase in _phrases.split("|"):
        FIXED[tuple(_phrase.split())] = _fixed
LONGEST = max(map(len, FIXED))
# A month's year said after it, as a year or as one of these: "in May last year", "в мае
# прошлого года", "у травні минулого року".
YEAR_SAID = {("last", "year"): 1, ("this", "year"): 0, ("прошлого", "года"): 1,
             ("этого", "года"): 0, ("минулого", "року"): 1, ("цього", "року"): 0}
YEAR_WORDS = frozenset("года году год г року році рік р".split())
IN = frozenset(("in", "в", "во", "у"))
ON = frozenset(("on", "в", "во", "у"))
SINCE = frozenset(("since", "с", "со", "з", "із", "зі"))
BEFORE = frozenset(("before", "до"))
AFTER = frozenset(("after", "после", "після"))
# Every word for a time, in any form. One anywhere but in the phrase read leaves the question with
# no range: "on Friday last week", "Monday and Tuesday", "the Week 12 report", "What did May send?".
TIME_WORDS = frozenset((*MONTHS, *WEEKDAYS, *AGO, *"""
    jan feb mar apr jun jul aug sep sept oct nov dec mon tue tues wed thu thur thurs fri sat sun
    mondays tuesdays wednesdays thursdays fridays saturdays sundays today yesterday tomorrow
    tonight morning mornings afternoon afternoons evening evenings night nights day days week weeks
    weekend weekends fortnight fortnights month months year years
    сегодня вчера позавчера завтра послезавтра утром утра днём днем вечером вечера ночью ночи
    выходные выходных день дня дню дне дни дней дням днями днях год года году годом годе годы годов
    годам годами годах лет сьогодні вчора учора позавчора післязавтра вранці зранку ранку вдень
    ввечері увечері вечора вночі вихідні вихідних дні днів рік року році роком роки років рокам
    роками роках""".split()))
# The Russian and Ukrainian months, weekdays, weeks and months in every case: "в мае или июне",
# "к понедельнику", "между понедельником и средой", "о прошлой неделе".
TIME_STEMS = re.compile(
    r"(?:январ|феврал|март|апрел|ма[йяюе]|июн|июл|август|сентябр|октябр|ноябр|декабр|понедельник"
    r"|вторник|сред[аыуеой]|четверг|пятниц|суббот|воскресень|недел|месяц|сутк|суток|січн|січен"
    r"|лют|берез|квіт|травн|травен|червн|червен|липн|липен|серпн|серпен|вересн|вересен|жовтн"
    r"|жовтен|листопад|грудн|груден|понеділ|вівтор|серед[аиуіо]|четвер|п'ятниц|субот|неділ|тижн"
    r"|тиждень|місяц)\w*")
# A year or a day of a month, said as a number: "the 2024 report", "on Monday the 2nd".
DATED = re.compile(r"(?:19|20)\d\d|\d{1,2}(?:st|nd|rd|th)")
# Words that make a range of the phrase next to them, or a guess: "until Friday", "Monday and
# Tuesday", "two or three days ago", "с 5 по 10 мая", "about a week ago".
JOINING = frozenset("to until till til through thru and or nor between versus vs plus или либо и "
                    "между по або чи і й та між від от".split())
HEDGES = frozenset("about around round roughly approximately approx circa almost nearly maybe "
                   "perhaps probably like some примерно приблизно около почти где то майже десь "
                   "близько біля".split())
# Just before the phrase, these rule its days out, so their mail is the mail not asked for:
# "anything but last week", "except yesterday", "кроме вчера", "за исключением вчера", "окрім
# учора", "не рахуючи учора". So does "from" after one of APART: "apart from yesterday".
EXCLUDING = frozenset("except excluding besides but counting кроме помимо исключением считая крім "
                      "окрім винятком рахуючи".split())
APART = frozenset(("apart", "aside"))
# Just before the phrase, these also count from the day it names ("since 3 days ago", "after a
# week ago"), or make it what a thing is for or about ("the bill for last month", "договор от 5
# мая", "What did Acme say about yesterday?").
NOT_BEFORE = JOINING | HEDGES | SINCE | BEFORE | AFTER | EXCLUDING | frozenset(
    "the for of by than not least most over under within as за про о об не чем ніж чим более менее "
    "больше меньше свыше минимум максимум понад більше менше щонайменше щонайбільше "
    "мінімум".split())
# Just after it, these make it one end of a range, another day or a guess: "from last week on",
# "Monday before last", "on Monday the 2nd", "3 days ago give or take", "in May time".
NOT_AFTER = JOINING | SINCE | BEFORE | AFTER | frozenset(
    "on onward onwards earlier the of give roughly approximately approx maybe perhaps probably ish "
    "thereabouts time примерно приблизно".split())
# Numbers said as words that NUMBERS doesn't count with, as in a year: "in May twenty twenty".
SPOKEN = frozenset("thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty thirty "
                   "hundred thousand двадцать тридцать тысяча тысячи двадцять тридцять тисяча "
                   "тисячі".split())
# Anywhere in the question, these tie a time to something else, which the phrase may be the day
# of: "What did Acme send since we spoke on Monday?", "Что прислал банк перед поездкой в среду?".
CONNECTIVES = frozenset("since before after until till til between through thru prior latest "
                        "earliest после після перед до пока поки доки между між пор відколи "
                        "відтоді момента моменту раньше ранее позже позднее раніше пізніше".split())
# A question that looks ahead or at a plan: a date in it may well be when something happens, not
# when the mail about it came. "'d" counts as "would": "Did Acme say they'd come on Friday?". "Will"
# written with a capital in the middle of a question is someone: "What did Will send?".
AHEAD = re.compile(r"will|won't|wont|would|wouldn't|shall|gonna|going|tomorrow|upcoming|coming"
                   r"|next|soon|later|\w+'ll|\w+'d|plans?|planned|planning|schedul\w*|book|booked"
                   r"|booking|bookings|reserv\w*|appointments?|due|expect\w*|deadlines?"
                   r"|будет|будут|буду|будешь|будем|будете|завтра|послезавтра|следующ\w*|скоро"
                   r"|предстоящ\w*|ближайш\w*|через|буде|будуть|будемо|будеш|післязавтра"
                   r"|наступн\w*|незабаром|найближч\w*|план\w*|заплан\w*|брон\w*|заброн\w*"
                   r"|назнач\w*|признач\w*")
# A question about the past. An English word in -ed counts only where it is a past verb (see
# _past_here).
PAST = re.compile(
    r"did|didn't|was|wasn't|were|weren't|had|hadn't|got|sent|received|came|wrote|said|told"
    r"|asked|paid|bought|went|gave|made|left|spoke|heard|forgot|brought|took|saw|met|rang"
    r"|been|written|gotten|given|taken|spoken|seen|forgotten"
    r"|[a-z]{2,}[^\We]ed"
    r"|был[аои]?|приш(?:ёл|ел|л[аои])|(?:при|на|от|по|под|вы|пере)?(?:слал|сылал|писал|правил|лучил"
    r"|лучал|ветил|твердил|звонил|сказал)[аои]?|сказал[аои]?"
    r"|був|бул[аои]|прийш(?:ов|л[аои])|(?:при|на|від|о|по|ви|пере|с)?(?:слав|слал[аои]|діслав"
    r"|діслал[аои]|писав|писал[аои]|правив|правил[аои]|тримав|тримал[аои]|повів|повіл[аои]|казав"
    r"|казал[аои]|дзвонив|дзвонил[аои])")
# With a past verb after one of these, or after "'ve" or "'s", the question is in the present
# perfect, which may well be about a day to come: "Have I scheduled anything on Saturday?",
# "What've I got on Friday?", "What's the school said about the trip on Friday?".
HAVE = frozenset(("have", "has", "haven't", "hasn't"))
# A question built on one of these is about now, so a word in -ed after it is no past verb:
# "Is it booked for Friday?", "Why is my flight delayed on Friday?", "When does Ahmed land?".
PRESENT = frozenset("is are am be being isn't aren't do does don't doesn't".split())
# Before a word in -ed, these make it say what a thing is, not what happened: "my scheduled
# delivery", "the delayed train".
DETERMINERS = frozenset("the a an my your our their his her its this these those any some no "
                        "every each".split())
NOT_VERBS = frozenset("hundred hatred kindred sacred naked wicked wretched rugged crooked beloved "
                      "united limited".split())
# A word for mail just before a phrase ties the phrase to the mail: "emails from today".
MAIL = frozenset("mail mails email emails message messages inbox письмо письма писем письме "
                 "письмах почта почте почту почты сообщение сообщения сообщений лист листа листи "
                 "листів листі листах пошта пошті пошту пошти повідомлення".split())


class Within(NamedTuple):
    start: datetime | None  # the first moment, in local time; None: from the first mail
    end: datetime | None    # the first moment past it; None: on to now

    def holds(self, date_us: float) -> bool:
        """Whether a mail dated this came within it, in microseconds since 1970 as Thunderbird's
        index and goamail keep a date. A mail with no date, 0, came in none."""
        return (date_us > 0 and (self.start is None or date_us >= self.start.timestamp() * 1e6)
                and (self.end is None or date_us < self.end.timestamp() * 1e6))


class Ambiguous(Exception):
    """A phrase that could be read two ways, so the question has no range."""


class Span(NamedTuple):
    first: int              # its first word
    past: int               # the word after its last
    start: date | None
    end: date | None
    back: bool              # it looks back whatever the question


class Words:
    """The question's words, in small letters, with where each one is."""

    def __init__(self, text: str):
        found = list(WORD.finditer(text))
        self.text = [match[0].lower() for match in found]
        self.places = [match.span() for match in found]
        # Will, written so in the middle of a question, is someone: "What did Will send?"
        self.named = [place > 0 and match[0][:1].isupper() for place, match in enumerate(found)]

    def __len__(self):
        return len(self.text)

    def at(self, place: int) -> str:
        return self.text[place] if 0 <= place < len(self.text) else ""


def read(question: str, now: datetime) -> Within | None:
    """When the mail came, as the question says it, or None where it says nothing that is read
    here, or it could mean more than one thing."""
    text = question.translate(APOSTROPHES)
    words, today = Words(text), now.date()
    try:
        spans = _spans(words, today)
    except Ambiguous:
        return None
    if len(spans) != 1 or not _alone(text, words, spans[0]) or _ahead(words) or _perfect(words):
        return None
    span = spans[0]
    if not (span.back or _tied(words, span) or _past(words)) or (span.start and span.start > today):
        return None
    return Within(_moment(span.start), _moment(span.end))


def _moment(day: date | None) -> datetime | None:
    return day and datetime(day.year, day.month, day.day)


def _spans(words: Words, today: date) -> list[Span]:
    spans, place = [], 0
    while place < len(words):
        span = _span(words, place, today)
        if span:
            spans.append(span)
        place = span.past if span else place + 1
    return spans


def _alone(text: str, words: Words, span: Span) -> bool:
    """Whether the phrase stands on its own: no other word for a time or tying one to something
    else in the question, nothing but spaces before it and between its words, nothing after it
    but a space or the question's last stop, and none of the words next to it that would make it
    part of something else."""
    inside = range(span.first, span.past)
    if any(_timely(word) or word in CONNECTIVES
           for place, word in enumerate(words.text) if place not in inside):
        return False
    first, last = words.places[span.first][0], words.places[span.past - 1][1]
    gaps = [text[words.places[place][1]:words.places[place + 1][0]] for place in inside[:-1]]
    if text[first - 1:first].strip() or not all(gap.isspace() for gap in gaps) \
            or not re.fullmatch(r"(?:\s.*)?|[?!.]+\s*", text[last:], re.S):
        return False
    before, after = words.at(span.first - 1), words.at(span.past)
    return not (before in NOT_BEFORE or after in NOT_AFTER or _number(before) or _number(after)
                or (before == "from" and words.at(span.first - 2) in APART)
                or (after and words.named[span.past]))


def _timely(word: str) -> bool:
    return word.removesuffix("'s") in TIME_WORDS or bool(TIME_STEMS.fullmatch(word)
                                                         or DATED.fullmatch(word))


def _number(word: str) -> bool:
    return (word in NUMBERS and word not in ("a", "an")) or word in SPOKEN \
        or bool(re.fullmatch(r"\d+(?:st|nd|rd|th)?", word))


def _ahead(words: Words) -> bool:
    return any(AHEAD.fullmatch(word) and not (named and word == "will")
               for word, named in zip(words.text, words.named))


def _perfect(words: Words) -> bool:
    """Whether "have", "has", "'ve" or "'s" comes before a past verb: "What have I booked on
    Friday?", "What's the school said about the trip on Friday?". The "'s" of a word for a time is
    whose it is: "yesterday's email"."""
    last = max((place for place, word in enumerate(words.text) if PAST.fullmatch(word)),
               default=0)
    return any(word in HAVE or word.endswith("'ve") or (word.endswith("'s") and not _timely(word))
               for word in words.text[:last])


def _span(words: Words, place: int, today: date) -> Span | None:
    """The phrase that starts at this word, if one does."""
    fixed = _fixed(words, place, today)
    if fixed:
        return fixed
    word = words.at(place)
    if word in SINCE | BEFORE | AFTER:
        point = _point(words, place + 1, today, "of" if word not in ("since", "before", "after")
                       else "en")
        if point:
            start, end, past = point
            if word in SINCE:
                return Span(place, past, start, None, True)
            if word in BEFORE:
                return Span(place, past, None, start, False)
            return Span(place, past, end, None, False)
    if word in IN:
        found = _month(words, place + 1, today, "en" if word == "in" else "in") \
            or _year(words, place + 1, today, word != "in")
        if found:
            return Span(place, found[2], found[0], found[1], False)
    if word in ON:
        found = _weekday(words, place + 1, today, WEEKDAYS if word == "on" else WEEKDAYS_ON) \
            or (word == "on" and _date(words, place + 1, today, MONTHS))
        if found:
            return Span(place, found[2], found[0], found[1], False)
    found = _ago(words, place, today) or _date(words, place, today, MONTHS_OF)
    if found:
        return Span(place, found[2], found[0], found[1], found[3] if len(found) > 3 else False)
    return None


def _fixed(words: Words, place: int, today: date) -> Span | None:
    """Today, yesterday, this or last week, and the rest of FIXED, the longest first. Said as
    whose it is, "today's" or "last week's", it counts only before a word for mail: "yesterday's
    meeting" is no mail of yesterday's."""
    for length in range(LONGEST, 0, -1):
        said = words.text[place:place + length]
        if len(said) < length:
            continue
        last = said[-1].removesuffix("'s")
        if tuple([*said[:-1], last]) not in FIXED:
            continue
        if last != said[-1] and words.at(place + length) not in MAIL:
            return None
        back, unit, count = FIXED[tuple([*said[:-1], last])]
        start, end = _unit(today, unit, count)
        return Span(place, place + length, start, end, back or last != said[-1])
    return None


def _unit(today: date, unit: str, count: int) -> tuple[date, date]:
    """(first day, the day after the last) of the day, week, month or year count back."""
    if unit == "day":
        return today - count * DAY, today - (count - 1) * DAY
    if unit == "week":
        monday = today - today.weekday() * DAY - 7 * count * DAY
        return monday, monday + 7 * DAY
    if unit == "month":
        month = today.year * 12 + today.month - 1 - count
        return date(month // 12, month % 12 + 1, 1), _month_after(month // 12, month % 12 + 1)
    return date(today.year - count, 1, 1), date(today.year - count + 1, 1, 1)


def _month_after(year: int, month: int) -> date:
    return date(year + month // 12, month % 12 + 1, 1)


def _point(words: Words, place: int, today: date, case: str):
    """(first day, the day after the last, the word after it) of a day, a week, a month or a year
    named here, after since, before or after: in English, or in Russian or Ukrainian, where those
    take the genitive."""
    fixed = _fixed(words, place, today) if case == "en" else _named_of(words, place, today)
    if fixed and words.at(fixed.past - 1).endswith("'s"):
        return None     # "before last week's email" is before the day it came, not that week
    if fixed:
        return fixed.start, fixed.end, fixed.past
    if case == "en":
        return (_weekday(words, place, today, WEEKDAYS) or _date(words, place, today, MONTHS)
                or _month(words, place, today, "en") or _year(words, place, today, False))
    return (_weekday(words, place, today, WEEKDAYS_OF) or _date(words, place, today, MONTHS_OF)
            or _month(words, place, today, "of") or _year(words, place, today, True))


def _named_of(words: Words, place: int, today: date) -> Span | None:
    """Last or this week, month or year in the genitive: "с прошлой недели", "з минулого місяця"."""
    for phrase, (unit, count) in (
            (("прошлой", "недели"), ("week", 1)), (("этой", "недели"), ("week", 0)),
            (("прошлого", "месяца"), ("month", 1)), (("этого", "месяца"), ("month", 0)),
            (("прошлого", "года"), ("year", 1)), (("этого", "года"), ("year", 0)),
            (("минулого", "тижня"), ("week", 1)), (("цього", "тижня"), ("week", 0)),
            (("минулого", "місяця"), ("month", 1)), (("цього", "місяця"), ("month", 0)),
            (("минулого", "року"), ("year", 1)), (("цього", "року"), ("year", 0))):
        if tuple(words.text[place:place + 2]) == phrase:
            return Span(place, place + 2, *_unit(today, unit, count), True)
    return None


def _weekday(words: Words, place: int, today: date, names: dict):
    """The last such weekday before today. Today's own name could be today or a week ago."""
    word = words.at(place)
    if word not in names:
        return None
    back = (today.weekday() - names[word]) % 7
    if not back:
        raise Ambiguous
    day = today - back * DAY
    return day, day + DAY, place + 1


def _day_number(word: str) -> int | None:
    found = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?", word)
    return int(found[1]) if found and 1 <= int(found[1]) <= 31 else None


def _date(words: Words, place: int, today: date, months: dict):
    """A day of a month, with or without its year: "5 May", "the 5th of May", "May 5th 2025",
    "5 мая", "5 травня 2025 року"."""
    at = place + (words.at(place) == "the")
    day = _day_number(words.at(at))
    if day:
        at += 1 + (words.at(at + 1) == "of")
        month = months.get(words.at(at))
        if not month:
            return None
        at += 1
    else:
        month = months.get(words.at(place)) if months is MONTHS else None
        day = month and _day_number(words.at(place + 1))
        if not day:
            return None
        at = place + 2
    year, at = _year_after(words, at, today)
    if year is None:
        year = today.year if (month, day) <= (today.month, today.day) else today.year - 1
    if year < EARLIEST_YEAR:
        return None
    try:
        found = date(year, month, day)
    except ValueError:
        raise Ambiguous from None   # the 31st of a month with 30
    if found > today:
        return None
    return found, found + DAY, at


def _year_after(words: Words, place: int, today: date) -> tuple[int | None, int]:
    """(the year said after a month or a date, or None, the word after it). Four digits there
    are its year whatever they are, so that a year to come, or one before any mail, makes a date
    that isn't read, not this year's or last."""
    for said, back in YEAR_SAID.items():
        if tuple(words.text[place:place + 2]) == said:
            return today.year - back, place + 2
    word = words.at(place)
    if re.fullmatch(r"\d{4}", word):
        return int(word), place + 1 + (words.at(place + 1) in YEAR_WORDS)
    return None, place


def _month(words: Words, place: int, today: date, case: str):
    """A month, the last one that has begun unless its year is said."""
    month = {"en": MONTHS, "in": MONTHS_IN, "of": MONTHS_OF}[case].get(words.at(place))
    if not month:
        return None
    year, past = _year_after(words, place + 1, today)
    if year is None:
        year = today.year if month <= today.month else today.year - 1
    if year < EARLIEST_YEAR or (year, month) > (today.year, today.month):
        return None
    return date(year, month, 1), _month_after(year, month), past


def _year(words: Words, place: int, today: date, worded: bool):
    """A year: "2025", or in Russian or Ukrainian "2025 года", "2025 році" as well."""
    word = words.at(place)
    if not re.fullmatch(r"\d{4}", word) or not EARLIEST_YEAR <= int(word) <= today.year:
        return None
    past = place + 1 + (worded and words.at(place + 1) in YEAR_WORDS)
    return date(int(word), 1, 1), date(int(word) + 1, 1, 1), past


def _ago(words: Words, place: int, today: date):
    """A day or the week (Monday to Sunday) so many back: "3 days ago", "a week ago", "неделю
    назад", "2 тижні тому"."""
    count = NUMBERS.get(words.at(place)) or (int(words.at(place)) if
                                             re.fullmatch(r"\d{1,4}", words.at(place)) else None)
    at = place + 1 if count is not None else place
    unit_word, language = words.at(at), AGO.get(words.at(at + 1))
    unit = UNITS.get(language, {}).get(unit_word)
    if not unit or (count is None and unit_word not in ONE_UNIT):
        return None
    count = 1 if count is None else count
    day = today - count * (7 if unit == "week" else 1) * DAY
    if unit == "week":
        start, end = _unit(day, "week", 0)
        return start, end, at + 2, True
    return day, day + DAY, at + 2, True


def _tied(words: Words, span: Span) -> bool:
    """Whether a word for mail stands just before the phrase, or with "from" between."""
    before = words.at(span.first - 1)
    return before in MAIL or (before == "from" and words.at(span.first - 2) in MAIL)


def _past(words: Words) -> bool:
    return any(PAST.fullmatch(word) and _past_here(words, place)
               for place, word in enumerate(words.text))


def _past_here(words: Words, place: int) -> bool:
    """Whether a word PAST matches says the past where it stands. One in -ed may be a name,
    "United", or say what a thing is, "the delayed train", "a hundred", and in a question about
    now it is that too: "Why is my flight delayed?"."""
    word = words.at(place)
    if not word.endswith("ed"):
        return True
    return not (word in NOT_VERBS or words.named[place] or words.at(place - 1) in DETERMINERS
                or any(said in PRESENT or said.endswith(("'s", "'re"))
                       for said in words.text[:place]))

