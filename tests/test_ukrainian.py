"""Ukrainian text made sayable: the voice skips digits and Latin words, so none may be left.

    python3 -m unittest tests.test_ukrainian
"""
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tuxistant import ukrainian  # noqa: E402
from tuxistant.ukrainian import cardinal, ordinal, spoken  # noqa: E402

SKIPPED = re.compile(r"[0-9A-Za-z]")     # what the Ukrainian voice leaves out without a sound


class Numbers(unittest.TestCase):
    def test_cardinals(self):
        said = {0: "нуль", 1: "один", 11: "одинадцять", 21: "двадцять один", 40: "сорок",
                90: "дев'яносто", 115: "сто п'ятнадцять", 200: "двісті", 1000: "тисяча",
                1001: "тисяча один", 2000: "дві тисячі", 2026: "дві тисячі двадцять шість",
                5000: "п'ять тисяч", 21000: "двадцять одна тисяча", 1000000: "мільйон",
                2500000: "два мільйони п'ятсот тисяч", 1001000: "мільйон одна тисяча"}
        for number, words in said.items():
            with self.subTest(number=number):
                self.assertEqual(cardinal(number), words)

    def test_one_and_two_agree_with_what_they_count(self):
        self.assertEqual(cardinal(1, "f"), "одна")
        self.assertEqual(cardinal(2, "f"), "дві")
        self.assertEqual(cardinal(22, "f"), "двадцять дві")
        self.assertEqual(cardinal(1, "n"), "одне")
        self.assertEqual(cardinal(12, "f"), "дванадцять")

    def test_ordinals_in_the_forms_speech_needs(self):
        said = {(1, "loc_f"): "першій", (3, "loc_f"): "третій", (11, "loc_f"): "одинадцятій",
                (21, "loc_f"): "двадцять першій", (31, "nom_n"): "тридцять перше",
                (3, "nom_n"): "третє", (3, "gen_m"): "третього", (31, "gen_m"): "тридцять першого",
                (2026, "gen_m"): "дві тисячі двадцять шостого", (2000, "gen_m"): "двотисячного",
                (2026, "loc_m"): "дві тисячі двадцять шостому", (1900, "nom_m"): "тисяча дев'ятисотий",
                (40, "nom_m"): "сороковий", (120, "nom_m"): "сто двадцятий",
                (2010, "gen_m"): "дві тисячі десятого"}
        for (number, form), words in said.items():
            with self.subTest(number=number, form=form):
                self.assertEqual(ordinal(number, form), words)

    def test_a_number_too_long_to_name_is_read_digit_by_digit(self):
        self.assertEqual(cardinal(10 ** 12 + 5).split()[:2], ["один", "нуль"])


class Sentences(unittest.TestCase):
    def said(self, written: str, expected: str):
        self.assertEqual(spoken(written), expected)

    def test_a_count_takes_the_gender_and_case_of_its_noun(self):
        self.said("У тижні 7 днів.", "У тижні сім днів.")
        self.said("Таймер на 1 хвилину і 2 години.", "Таймер на одну хвилину і дві години.")
        self.said("Маю 1 повідомлення і 3 листи.", "Маю одне повідомлення і три листи.")
        self.said("Це 21 гривня.", "Це двадцять одна гривня.")
        self.said("Заплати 21 гривню.", "Заплати двадцять одну гривню.")

    def test_times(self):
        self.said("Зустріч о 10:30.", "Зустріч о десятій тридцять.")
        self.said("Зустріч о 11:00.", "Зустріч об одинадцятій.")
        self.said("О 1:00 ночі.", "О першій ночі.")
        self.said("Зараз 10:05.", "Зараз десята нуль п'ять.")
        self.said("Кінець о 21:05.", "Кінець о двадцять першій нуль п'ять.")
        self.said("Початок о 10 годині.", "Початок о десятій годині.")

    def test_a_date_names_the_day_or_says_when(self):
        self.said("Сьогодні 31 грудня 2026 року.",
                  "Сьогодні тридцять перше грудня дві тисячі двадцять шостого року.")
        self.said("Зустріч 5 січня.", "Зустріч п'ятого січня.")
        self.said("Дата: 01.02.2027.", "Дата: першого лютого дві тисячі двадцять сьомого року.")
        self.said("Народився у 1991 році.", "Народився у тисяча дев'ятсот дев'яносто першому році.")
        self.said("Це 2-й день.", "Це другий день.")
        self.said("Місця: 1-ше, 2-ге та 3-тє.", "Місця: перше, друге та третє.")

    def test_units_and_money(self):
        self.said("Зараз 6°.", "Зараз шість градусів.")
        self.said("Температура -3°C, вологість 50%.",
                  "Температура мінус три градуси, вологість п'ятдесят відсотків.")
        self.said("Посилка важить 2,5 кг і коштує 120 грн.",
                  "Посилка важить два кома п'ять кілограма і коштує сто двадцять гривень.")
        self.said("Швидкість 90 км/год, відстань 1 200 км.",
                  "Швидкість дев'яносто кілометрів на годину, відстань тисяча двісті кілометрів.")
        self.said("Це коштує £5.", "Це коштує п'ять фунтів.")
        self.said("Диск на 1 ГБ.", "Диск на один гігабайт.")

    def test_a_unit_is_not_found_inside_a_word(self):
        self.said("Через 5 місяців.", "Через п'ять місяців.")
        self.said("Ще 3 години.", "Ще три години.")

    def test_a_phone_number_is_read_digit_by_digit(self):
        self.said("Набери 0800 123 456.",
                  "Набери нуль вісім нуль нуль один два три чотири п'ять шість.")

    def test_latin_words_are_spelt_in_cyrillic(self):
        self.said("Tux поставив timer у Home Assistant.", "Такс поставив таймер у хоум асистент.")
        self.said("Встав USB диск.", "Встав ю-ес-бі диск.")
        self.assertNotRegex(spoken("Відкрий Thunderbird і Blender, будь ласка."), SKIPPED)

    def test_apostrophes_of_every_kind_become_one(self):
        self.said("п’ять і дев`ять", "п'ять і дев'ять")

    def test_nothing_the_voice_would_skip_is_left(self):
        written = ["Рейс BA1304 о 06:45 з Aberdeen, вихід 12B, квиток £89.99.",
                   "Пароль Wi-Fi: 4 слова, 2 цифри, усього 18 знаків (v2.1).",
                   "31.12.2026 о 23:59 — 100% готовність, 3D-друк за 2 год 15 хв.",
                   "Перше місце: 1-ше, 2-ге та 3-тє; код +44 7700 900123."]
        for sentence in written:
            with self.subTest(sentence=sentence):
                self.assertNotRegex(spoken(sentence), SKIPPED)

    def test_plain_ukrainian_is_left_alone(self):
        plain = "Доброго ранку! Їжак їсть їжу, а ґава сидить на ґанку."
        self.said(plain, plain)


class Voices(unittest.TestCase):
    def test_both_ukrainian_voices_are_known_and_no_other(self):
        self.assertTrue(ukrainian.is_voice("voice-uk-lada-x-low"))
        self.assertTrue(ukrainian.is_voice("voice-uk_UA-ukrainian_tts-medium"))
        for other in ("tux-voice", "voice-ru_RU-irina-medium", "", None):
            self.assertFalse(ukrainian.is_voice(other))


if __name__ == "__main__":
    unittest.main()
