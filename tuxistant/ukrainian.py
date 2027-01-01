"""Ukrainian text made sayable.

The Ukrainian voice leaves out digits and Latin words without a sound: "зустріч о 10:30" is
spoken as "зустріч о", and "Tux поставив timer" as "поставив". spoken() writes numbers, times,
dates and units out as Ukrainian words and spells Latin words in Cyrillic, so that what is shown
on screen can stay as it was written. Nothing here asks a server or a model.
"""
import re

VOICE_PREFIX = "voice-uk"       # LocalAI's Piper voices for Ukrainian

ONES = ["нуль", "один", "два", "три", "чотири", "п'ять", "шість", "сім", "вісім", "дев'ять",
        "десять", "одинадцять", "дванадцять", "тринадцять", "чотирнадцять", "п'ятнадцять",
        "шістнадцять", "сімнадцять", "вісімнадцять", "дев'ятнадцять"]
TENS = ["", "", "двадцять", "тридцять", "сорок", "п'ятдесят", "шістдесят", "сімдесят",
        "вісімдесят", "дев'яносто"]
HUNDREDS = ["", "сто", "двісті", "триста", "чотириста", "п'ятсот", "шістсот", "сімсот",
            "вісімсот", "дев'ятсот"]
ONE = {"m": "один", "f": "одна", "n": "одне"}
TWO = {"m": "два", "f": "дві", "n": "два"}
# (group size, one, few, many, gender): "двадцять одна тисяча", "два мільйони".
GROUPS = [(10 ** 9, "мільярд", "мільярди", "мільярдів", "m"),
          (10 ** 6, "мільйон", "мільйони", "мільйонів", "m"),
          (10 ** 3, "тисяча", "тисячі", "тисяч", "f")]
LARGEST = 10 ** 12              # from here on a number is read digit by digit

# Ordinals: a stem for every part a number can end on, and the endings for the forms speech needs.
ORDINAL_STEMS = {
    1: "перш", 2: "друг", 3: "трет", 4: "четверт", 5: "п'ят", 6: "шост", 7: "сьом", 8: "восьм",
    9: "дев'ят", 10: "десят", 11: "одинадцят", 12: "дванадцят", 13: "тринадцят",
    14: "чотирнадцят", 15: "п'ятнадцят", 16: "шістнадцят", 17: "сімнадцят", 18: "вісімнадцят",
    19: "дев'ятнадцят", 20: "двадцят", 30: "тридцят", 40: "сороков", 50: "п'ятдесят",
    60: "шістдесят", 70: "сімдесят", 80: "вісімдесят", 90: "дев'яност", 100: "сот",
    200: "двохсот", 300: "трьохсот", 400: "чотирьохсот", 500: "п'ятисот", 600: "шестисот",
    700: "семисот", 800: "восьмисот", 900: "дев'ятисот", 1000: "тисячн", 2000: "двотисячн",
    3000: "тритисячн", 4000: "чотиритисячн", 5000: "п'ятитисячн", 6000: "шеститисячн",
    7000: "семитисячн", 8000: "восьмитисячн", 9000: "дев'ятитисячн",
}
# nom_m "десятий", nom_f "десята", nom_n "десяте", gen_m "десятого", loc_m "десятому",
# loc_f "десятій". "Третій" is the one soft stem.
ENDINGS = {"nom_m": "ий", "nom_f": "а", "nom_n": "е", "gen_m": "ого", "loc_m": "ому", "loc_f": "ій"}
SOFT_ENDINGS = {"nom_m": "ій", "nom_f": "я", "nom_n": "є", "gen_m": "ього", "loc_m": "ьому",
                "loc_f": "ій"}
SUFFIX_FORMS = {"й": "nom_m", "ий": "nom_m", "ій": "loc_f", "го": "gen_m", "ого": "gen_m",
                "а": "nom_f", "та": "nom_f", "ша": "nom_f", "я": "nom_f", "е": "nom_n",
                "те": "nom_n", "є": "nom_n", "ше": "nom_n", "ге": "nom_n", "тє": "nom_n",
                "му": "loc_m", "ому": "loc_m"}

MONTHS = ["січня", "лютого", "березня", "квітня", "травня", "червня", "липня", "серпня",
          "вересня", "жовтня", "листопада", "грудня"]
# A date after one of these names the day itself, "сьогодні тридцять перше"; otherwise it says
# when, "зустріч тридцять першого".
NAMING_A_DAY = ("сьогодні", "завтра", "післязавтра", "вчора", "позавчора", "нині", "зараз")

# What a number counts decides "один" or "одна": the start of the noun is enough to tell.
FEMININE = ("хвилин", "годин", "секунд", "гривн", "гривен", "тисяч", "копійк", "копійок",
            "сторін", "миль", "милі", "тонн", "діб", "доб", "ноч", "реч", "посил", "зустріч",
            "поді", "нотат", "пісн", "пісень", "книг", "книж", "задач", "помил", "спроб",
            "станц", "калор", "кімнат", "машин", "програм", "мов", "країн", "людин")
NEUTER = ("повідомлен", "завдан", "питан", "нагадуван", "фото", "відео", "слов", "місц",
          "міст", "вікн", "числ", "значен", "оновлен", "з'єднан", "яйц", "ліжк", "відправлен")

# Unit: one, few, many, after a fraction, gender. "один кілограм, два кілограми, п'ять
# кілограмів, два кома п'ять кілограма".
UNITS = {
    "км/год": ("кілометр на годину", "кілометри на годину", "кілометрів на годину",
               "кілометра на годину", "m"),
    "кг": ("кілограм", "кілограми", "кілограмів", "кілограма", "m"),
    "км": ("кілометр", "кілометри", "кілометрів", "кілометра", "m"),
    "см": ("сантиметр", "сантиметри", "сантиметрів", "сантиметра", "m"),
    "мм": ("міліметр", "міліметри", "міліметрів", "міліметра", "m"),
    "мл": ("мілілітр", "мілілітри", "мілілітрів", "мілілітра", "m"),
    "хв": ("хвилина", "хвилини", "хвилин", "хвилини", "f"),
    "сек": ("секунда", "секунди", "секунд", "секунди", "f"),
    "год": ("година", "години", "годин", "години", "f"),
    "грн": ("гривня", "гривні", "гривень", "гривні", "f"),
    "ГБ": ("гігабайт", "гігабайти", "гігабайтів", "гігабайта", "m"),
    "МБ": ("мегабайт", "мегабайти", "мегабайтів", "мегабайта", "m"),
    "ТБ": ("терабайт", "терабайти", "терабайтів", "терабайта", "m"),
    "г": ("грам", "грами", "грамів", "грама", "m"),
    "м": ("метр", "метри", "метрів", "метра", "m"),
    "л": ("літр", "літри", "літрів", "літра", "m"),
    "с": ("секунда", "секунди", "секунд", "секунди", "f"),
    "%": ("відсоток", "відсотки", "відсотків", "відсотка", "m"),
    "°": ("градус", "градуси", "градусів", "градуса", "m"),
    "₴": ("гривня", "гривні", "гривень", "гривні", "f"),
    "£": ("фунт", "фунти", "фунтів", "фунта", "m"),
    "$": ("долар", "долари", "доларів", "долара", "m"),
    "€": ("євро", "євро", "євро", "євро", "n"),
}
MONEY_FIRST = "£$€"              # written before the number: "£5"

# Names the owner's desktop says often, as a Ukrainian speaker says them. Anything else in Latin
# letters is spelt by ear, which is rough but is heard, where the voice alone gives silence.
NAMES = {
    "tux": "Такс", "tuxistant": "Таксистент", "home": "хоум", "assistant": "асистент",
    "wi-fi": "вай-фай", "wifi": "вай-фай", "bluetooth": "блютуз", "youtube": "ютуб",
    "netflix": "нетфлікс", "spotify": "спотіфай", "google": "гугл", "gmail": "джимейл",
    "email": "імейл", "e-mail": "імейл", "ok": "окей", "okay": "окей", "online": "онлайн",
    "offline": "офлайн", "linux": "лінукс", "gnome": "гном", "firefox": "файрфокс",
    "chrome": "хром", "android": "андроїд", "iphone": "айфон", "whatsapp": "вотсап",
    "telegram": "телеграм", "viber": "вайбер", "signal": "сигнал", "timer": "таймер",
    "london": "Лондон", "aberdeen": "Абердин", "edinburgh": "Единбург", "glasgow": "Глазго",
    "kyiv": "Київ", "ukraine": "Україна", "scotland": "Шотландія", "malyuk": "Малюк",
    "vega": "Вега", "immich": "імміч", "nextcloud": "некстклауд", "omniship": "омнішип",
}
LETTERS = {
    "a": "ей", "b": "бі", "c": "сі", "d": "ді", "e": "і", "f": "еф", "g": "джі", "h": "ейч",
    "i": "ай", "j": "джей", "k": "кей", "l": "ел", "m": "ем", "n": "ен", "o": "оу", "p": "пі",
    "q": "к'ю", "r": "ар", "s": "ес", "t": "ті", "u": "ю", "v": "ві", "w": "дабл-ю",
    "x": "екс", "y": "вай", "z": "зед",
}
# Longest first, so "sch" is tried before "s". English as a Ukrainian would write it down.
BY_EAR = [
    ("tion", "шн"), ("sch", "ш"), ("tch", "ч"), ("igh", "ай"), ("sh", "ш"), ("ch", "ч"),
    ("th", "т"), ("ph", "ф"), ("ck", "к"), ("qu", "кв"), ("oo", "у"), ("ee", "і"), ("ea", "і"),
    ("ou", "ау"), ("ow", "оу"), ("ai", "ей"), ("ay", "ей"), ("oy", "ой"), ("ya", "я"),
    ("yu", "ю"), ("ye", "є"), ("yi", "ї"), ("a", "а"), ("b", "б"), ("c", "к"), ("d", "д"),
    ("e", "е"), ("f", "ф"), ("g", "г"), ("h", "х"), ("i", "і"), ("j", "дж"), ("k", "к"),
    ("l", "л"), ("m", "м"), ("n", "н"), ("o", "о"), ("p", "п"), ("q", "к"), ("r", "р"),
    ("s", "с"), ("t", "т"), ("u", "у"), ("v", "в"), ("w", "в"), ("x", "кс"), ("y", "і"),
    ("z", "з"),
]
SIGNS = {"№": " номер ", "&": " і ", "+": " плюс ", "=": " дорівнює ", "@": " равлик "}
APOSTROPHES = str.maketrans({"’": "'", "ʼ": "'", "`": "'", "‘": "'"})
NUMBER = r"\d+(?:[ \u00a0]\d{3})*(?:[.,]\d+)?"     # 7, 1 000, 2,5


def is_voice(model: str | None) -> bool:
    """Whether this LocalAI model is one of the Ukrainian voices, which need spoken() first."""
    return bool(model) and model.startswith(VOICE_PREFIX)


def _plural(n: int) -> int:
    """0 for "один кілограм", 1 for "два кілограми", 2 for "п'ять кілограмів"."""
    if n % 10 == 1 and n % 100 != 11:
        return 0
    if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14):
        return 1
    return 2


def _hundreds(n: int, gender: str) -> list[str]:
    words = [HUNDREDS[n // 100]] if n >= 100 else []
    n %= 100
    if n >= 20:
        words.append(TENS[n // 10])
        n %= 10
    if n == 1:
        words.append(ONE[gender])
    elif n == 2:
        words.append(TWO[gender])
    elif n:
        words.append(ONES[n])
    return words


def cardinal(n: int, gender: str = "m") -> str:
    """ "двадцять одна" for 21 and "f"; "тисяча двісті" for 1200."""
    if n == 0:
        return ONES[0]
    if n >= LARGEST:
        return digits(str(n))
    words = []
    for size, one, few, many, group_gender in GROUPS:
        count, n = divmod(n, size)
        if count:
            if count != 1 or words:         # "тисяча", but "мільйон одна тисяча"
                words += _hundreds(count, group_gender)
            words.append((one, few, many)[_plural(count)])
    return " ".join(words + _hundreds(n, gender))


def digits(number: str) -> str:
    """A phone number or a code, read out one digit at a time."""
    return " ".join(ONES[int(d)] for d in number if d.isdigit())


def ordinal(n: int, form: str = "nom_m") -> str:
    """ "тридцять перше" for 31 and "nom_n"; "дві тисячі двадцять шостого" for 2026, "gen_m"."""
    if n <= 0 or n >= 10 ** 6:
        return cardinal(max(n, 0))
    # The last part that is not zero carries the ending; what stands before it stays a cardinal.
    if 0 < n % 100 < 20:
        tail = n % 100              # "одинадцятий"
    elif n % 10:
        tail = n % 10               # "двадцять перший"
    elif n % 100:
        tail = n % 100              # "двадцятий"
    elif n % 1000:
        tail = n % 1000             # "тисяча дев'ятисотий"
    else:
        tail = n                    # "двотисячний"
    stem = ORDINAL_STEMS.get(tail)
    if stem is None:
        return cardinal(n)
    endings = SOFT_ENDINGS if tail == 3 else ENDINGS
    head = n - tail
    return " ".join(filter(None, [cardinal(head) if head else "", stem + endings[form]]))


def _number(text: str) -> tuple[int, str]:
    """ "1 000" and "2,5" as the whole part and the digits after the comma."""
    whole, _, part = text.replace(" ", "").replace("\u00a0", "").replace(",", ".").partition(".")
    return int(whole), part


def _gender_of(word: str) -> str:
    word = word.lower()
    if word.startswith(FEMININE):
        return "f"
    return "n" if word.startswith(NEUTER) else "m"


def _amount(text: str, gender: str = "m") -> tuple[str, int | None]:
    """The words for a number, and the whole number that decides the form of what it counts:
    None after a fraction, which takes its own form ("два кома п'ять кілограма")."""
    whole, part = _number(text)
    if part:
        return f"{cardinal(whole)} кома {cardinal(int(part)) if len(part) < 3 else digits(part)}", None
    if len(text) > 1 and text[0] == "0" or whole >= LARGEST:
        return digits(text), whole
    return cardinal(whole, gender), whole


def _with_unit(number: str, unit: str, sign: str = "") -> str:
    one, few, many, after_fraction, gender = UNITS[unit]
    words, whole = _amount(number, gender)
    name = after_fraction if whole is None else (one, few, many)[_plural(whole)]
    minus = {"-": "мінус ", "−": "мінус ", "+": "плюс "}.get(sign, "")
    return f"{minus}{words} {name}"


def _o(said: str, written: str = "о") -> str:
    """ "о десятій", but "об одинадцятій" before a vowel."""
    o = "об" if said[0] in "аеиіоуєїюя" else "о"
    return o.capitalize() if written[:1].isupper() else o


def _time(match: re.Match) -> str:
    at, hour, minute = match["at"], int(match["hour"]), int(match["minute"])
    if hour > 23 or minute > 59:
        return f"{at or ''}{cardinal(hour)} {cardinal(minute)}"
    minutes = "нуль нуль" if not minute else \
        f"нуль {cardinal(minute, 'f')}" if minute < 10 else cardinal(minute, "f")
    if not hour:
        return f"{at or ''}нуль годин {minutes}"
    if at:                          # "о десятій тридцять", "об одинадцятій"
        said = ordinal(hour, "loc_f")
        return f"{_o(said, at)} {said} {minutes if minute else ''}".rstrip()
    return f"{ordinal(hour, 'nom_f')} {minutes}"


def _hour(match: re.Match) -> str:
    said = ordinal(int(match["hour"]), "loc_f")
    return f"{_o(said, match['at'])} {said} годині"


def _year(number: str, form: str) -> str:
    return ordinal(int(number), form)


def _date(match: re.Match) -> str:
    day, month, year = int(match["day"]), match["month"], match["year"]
    naming = match["lead"] and match["lead"].strip().lower() in NAMING_A_DAY
    said = f"{match['lead'] or ''}{ordinal(day, 'nom_n' if naming else 'gen_m')} {month}"
    return said + (f" {_year(year, 'gen_m')} року" if year else "")


def _numeric_date(match: re.Match) -> str:
    day, month, year = int(match[1]), int(match[2]), match[3]
    if not (1 <= day <= 31 and 1 <= month <= 12):
        return match[0]
    return f"{ordinal(day, 'gen_m')} {MONTHS[month - 1]} {_year(year, 'gen_m')} року"


def _latin(match: re.Match) -> str:
    word = match[0]
    known = NAMES.get(word.lower())
    if known:
        return known
    if word.isupper() and len(word) <= 5:           # USB, PDF: letter by letter
        return "-".join(LETTERS[c] for c in word.lower() if c in LETTERS)
    said, rest = "", word.lower()
    while rest:
        for latin, cyrillic in BY_EAR:
            if rest.startswith(latin):
                said, rest = said + cyrillic, rest[len(latin):]
                break
        else:
            said, rest = said + ("-" if rest[0] == "-" else ""), rest[1:]
    return said.capitalize() if word[0].isupper() else said


def _counted(match: re.Match) -> str:
    """A bare number takes its gender from the word it counts: "одна хвилина", "дві гривні".
    "На 1 хвилину" is "на одну хвилину": the noun's own ending shows the case."""
    noun = match["next"] or ""
    words, _ = _amount(match["number"], _gender_of(noun))
    if words.endswith("одна") and noun.endswith(("у", "ю")):
        words = words[:-1] + "у"
    return words + (match["gap"] or "")


UNIT_NAMES = "|".join(re.escape(u) for u in UNITS if u not in "%°₴£$€")
RULES = [
    # 31.12.2026
    (re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b"), _numeric_date),
    # о 10:30, 10:05
    (re.compile(r"(?P<at>\b[Оо]б?\s+)?\b(?P<hour>\d{1,2}):(?P<minute>\d{2})\b"), _time),
    # сьогодні 31 грудня 2026 року
    (re.compile(r"(?P<lead>\b[А-ЯІЇЄҐа-яіїєґ']+\s+)?\b(?P<day>\d{1,2})\s+(?P<month>" + "|".join(MONTHS)
                + r")\b(?:\s+(?P<year>\d{4})(?:\s+(?:року|р\.))?)?"), _date),
    # у 2026 році, 2026 року, 2026 рік
    (re.compile(r"\b(\d{4})\s+році\b"), lambda m: f"{_year(m[1], 'loc_m')} році"),
    (re.compile(r"\b(\d{4})\s+(?:року|р\.)"), lambda m: f"{_year(m[1], 'gen_m')} року"),
    (re.compile(r"\b(\d{4})\s+рік\b"), lambda m: f"{_year(m[1], 'nom_m')} рік"),
    # о 10 годині, 10-й, 5-го
    (re.compile(r"\b(?P<at>[Оо]б?)\s+(?P<hour>\d{1,2})(?:-?й)?\s+годині\b"), _hour),
    (re.compile(r"\b(\d{1,4})-(ого|ому|ий|ій|го|му|та|ша|ше|ге|тє|те|й|а|я|е|є)\b"),
     lambda m: ordinal(int(m[1]), SUFFIX_FORMS[m[2]])),
    # £5, -3°C, 50%, 2,5 кг, 120 грн
    (re.compile(r"([" + re.escape(MONEY_FIRST) + r"])\s?(" + NUMBER + ")"),
     lambda m: _with_unit(m[2], m[1])),
    (re.compile(r"(?<![\w.])([-−+])?(" + NUMBER + r")\s?(°)(?:\s?[CcСс](?!\w))?"),
     lambda m: _with_unit(m[2], m[3], m[1] or "")),
    (re.compile(r"(" + NUMBER + r")\s?([%₴€$£])"), lambda m: _with_unit(m[1], m[2])),
    (re.compile(r"(" + NUMBER + r")\s?(" + UNIT_NAMES + r")(?![\w/])"),
     lambda m: _with_unit(m[1], m[2])),
    # +44 7700 900123, 0800 123 456: one digit at a time
    (re.compile(r"(?:\+\d|\b0\d)[\d ()-]{7,}\d"), lambda m: digits(m[0])),
    # 20 хвилин, 1 повідомлення, 7
    (re.compile(r"(?P<number>" + NUMBER + r")(?P<gap>\s+)?(?P<next>[А-ЯІЇЄҐа-яіїєґ']+)?"),
     lambda m: _counted(m) + (m["next"] or "")),
    (re.compile(r"[A-Za-z][A-Za-z'-]*"), _latin),
]


def spoken(text: str) -> str:
    """The same sentence with nothing left that the Ukrainian voice would skip."""
    text = text.translate(APOSTROPHES)
    for pattern, said in RULES:
        text = pattern.sub(said, text)
    for sign, word in SIGNS.items():
        text = text.replace(sign, word)
    text = re.sub(r"[*_#~|<>\[\]{}\\^]", " ", text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()
