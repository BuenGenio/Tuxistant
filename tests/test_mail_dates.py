"""When a question about mail says the mail came: what is read, the range it becomes, and what is
left alone so that no mail is read first for its date.

Every reading is made against a clock of the test's own, never the real one, so nothing here
depends on the day it runs. The searches that use the range, on both paths, are in test_mail.py
and test_goamail.py.
"""
import sys
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tuxistant import mail_dates  # noqa: E402

WEDNESDAY = datetime(2026, 3, 11, 10, 0)    # Wednesday 11 March 2026, in the morning
MONDAY = datetime(2026, 1, 5, 9, 0)         # Monday 5 January 2026, the first week of a year
SUNDAY = datetime(2026, 3, 8, 22, 0)        # Sunday 8 March 2026, late
FRIDAY = datetime(2026, 3, 13, 10, 0)       # Friday 13 March 2026

# Questions where a phrase that is read on its own is part of something more, or stands next to
# something that changes it. Each has no range, and its mails are read in the order 0.9.0 read
# them, as a range read wrong would have the wrong days' mail read first. A question is read on
# Wednesday unless it comes as (the question, its own clock). Each guard of mail_dates has one here
# that it alone leaves alone, or one of the tests below.
NEAR_MISSES = (
    # a dash, a slash, a comma, a dot, a colon or a bracket touching a word of the phrase
    "What did Acme send on March 1-5?", "Что прислал банк 1-5 марта?",
    "What did Acme send on Monday-Tuesday?", "What did Acme send on Monday/Tuesday?",
    "What did Acme send on Monday, Tuesday?", "What did Acme send on Monday&Tuesday?",
    "What did Acme send in January-February?", "Что прислал банк в январе-феврале?",
    "What did the bank send on May 5, 2025?", "Yesterday, what did Acme send?",
    "What did Acme send (yesterday)?", "Did Acme write last week: on Thursday?",
    "Что прислал банк 5-го мая?", "What did I order on Monday.com?",
    "What did I order from Monday.com last week?",
    "What did I get from may.example on Friday.io in March?",
    "Did Acme write on Monday. What was it about?", "Did Acme write ~3 days ago?",
    "Did Acme write #yesterday?",
    # another word for a time anywhere in the question
    "What did Acme send on Friday last week?", "Did Acme write on Monday last week?",
    "What did Acme send on Monday 9 March?", "Did Acme write on Tuesday 9 March?",
    "Did Acme write on Monday the 2nd?", "Did Acme write on Monday morning?",
    "Did Acme write a week on Monday?", "Did Acme write on Monday & Tuesday?",
    "Did Acme write this month or maybe last week?", "Did Acme email me yesterday or today?",
    "Did Acme write after 1 March and before 5 March?", "Did Acme write the day after Monday?",
    "Did Acme write two days before 5 March?", "Did Acme send the Week 12 report last week?",
    "What did Acme say about the Week 12 report on Monday?",
    "What did Acme say about the 2024 accounts last week?",
    "What did Acme send on Monday about yesterday's meeting?",
    "What did May send on Monday?", "Did Acme write to May last week?",
    "What did June say in March?", "What did Acme say in June Lee's email?",
    "Что прислал банк в понедельник 9 марта?", "Банк писал в понедельник и вторник?",
    "Что писал банк в четверг на прошлой неделе?", "Банк писал в мае или июне?",
    "Банк писал в прошлом месяце о прошлом годе?", "Що надіслав банк учора про середу?",
    "What did Acme send in May twenty twenty four?",
    "What did Acme send last week about the 5th?", "Що надіслав банк у травні торік?",
    # a joining word, or a number, next to it: one end of a range
    "Did Acme email me two or three days ago?", "Did Acme email me 2 3 days ago?",
    "Did Acme email me two three days ago?", "Что прислал банк два три дня назад?",
    "Did Acme write until last week?", "Did Acme write between May and June?",
    "Did Acme write from Monday to Friday?", "Did Acme write until Friday?",
    "Any emails from last week on?", "Did Acme write on Monday before last?",
    "What did Acme send yesterday to now?", "Банк писал с 5 по 10 мая?",
    "Что прислал банк с 1 до 5 мая?", "Что прислал банк с 5 мая до 10 мая?",
    "Что прислал банк между 1 и 5 марта?", "Банк писал с понедельника до вторника?",
    "Що надіслав банк з понеділка до вівторка?",
    "Что банк писал с понедельника про карту до вторника?",
    ("Что прислал банк с понедельника до среды?", FRIDAY),
    ("Що надіслав банк з понеділка до середи?", FRIDAY),
    # a guess
    "Did Acme write about 3 days ago?", "What did Acme send since about 3 days ago?",
    "Did Acme write roughly a week ago?", "Did Acme write approximately 2 weeks ago?",
    "Did Acme write around yesterday?", "Банк писал примерно неделю назад?",
    "Що надіслав банк приблизно тиждень тому?", "Did Acme email me 3 days ago give or take?",
    "Did Acme write in May time?", "Did Acme email me at least 3 days ago?",
    "Did Acme email me over a week ago?", "Did Acme write as recently as yesterday?",
    "Что прислал банк где-то в мае?", "Что прислал банк более 3 дней назад?",
    "Що надіслав банк понад тиждень тому?", "Що надіслав банк щонайменше 3 дні тому?",
    "Что прислал банк около 5 мая?", "Did Acme write nearly a week ago?",
    # a day counted from the one it names: that day, or since it
    "What did Acme send since 3 days ago?", "Did Acme write since 2 weeks ago?",
    "Any emails from Acme since two weeks ago?", "Did Acme write after 3 days ago?",
    "Did Acme write before a week ago?", "Банк писал после 3 дней назад?",
    "Did Acme write before last week's email?", "Did Acme write in the last week?",
    # what a thing is for or about, not when the mail came
    "What did Acme send for last month?", "Did Acme reply to yesterday's email?",
    "What did Acme say about yesterday?", "Did Acme write earlier than last week?",
    "Did Acme write not on Monday?", "Что писал банк про вчера?",
    "Что прислал банк раньше чем на прошлой неделе?", "Что прислал банк не позже чем вчера?",
    "Did Acme write yesterday at the latest?", "Какой договор банк прислал от 5 мая?",
    "Банк прислал выписку за 5 мая?", "Did Acme send yesterday's minutes?",
    # a word anywhere that ties the phrase to something else, whose day it may be
    "What did Acme send since we spoke on Monday?", "What did Acme send after I paid on Monday?",
    "What did Acme send until I left on Friday?", "Что прислал банк перед поездкой в понедельник?",
    "Що надіслав банк після оплати у понеділок?",
    "What did Acme send before I left on Monday?", "Что прислал банк до поездки в понедельник?",
    "Что прислал банк раньше 5 мая?",
    # the present perfect, which may be about a day to come
    "Have I scheduled anything on Saturday?", "What have I booked on Friday?",
    "Has the hotel confirmed my room on Friday?", "What have I got on Friday?",
    "Have I got anything on Saturday?", "What've I got on Friday?", "What've we got on Friday?",
    "Has the parcel shipped today?", "Has the bank written today?",
    "Has the council written since May?", "What has Acme sent this week?",
    "What has Acme sent since 3 days ago?", "What's been arranged on Friday?",
    "What's Acme got on Friday?", "What's the school said about the trip on Friday?",
    "Who's written to me on Monday?", "What's the bank written on Monday?",
    # a question that looks ahead or at a plan
    "Will my parcel come on Monday?", "What did the dentist say about my appointment in December?",
    "Is my booking on Friday?", "What did Acme say was due on Monday?",
    "What did the hotel say about my Booking on Friday?",
    "What did Acme say was going to happen on Monday?", "Was anything planned on Saturday?",
    "Что банк назначил в понедельник?", "Did Acme say the parcel will come on Monday?",
    "Did Acme say the parcel would come on Monday?", "Did Acme say they'd come on Friday?",
    "What did Acme say was scheduled on Friday?", "Which hotel did I say was booked on Friday?",
    "Что банк писал о том, что запланировано в понедельник?", "Что отель писал о брони в пятницу?",
    # a word the phrases don't hold inside it
    "Did Acme write on last Monday?", "Did Acme write in early May?",
    "Did Acme email me 3 business days ago?", "Did Acme write a few days ago?",
    # a day that could be two, or none, or a year before mail
    "Did Acme write on Wednesday?", "Did Acme write on the 31st of February?",
    "Did Acme write last week, on 31 February?",
    "What did the bank say about the account I opened in 1985?")


def days(start, end) -> tuple:
    """A range as dates: (first day, the day after the last), None for an open end."""
    return start and date(*start), end and date(*end)


class Reading(unittest.TestCase):
    def read(self, question, now=WEDNESDAY):
        within = mail_dates.read(question, now)
        return within and (within.start and within.start.date(), within.end and within.end.date())

    def test_today_yesterday_and_the_weeks_months_and_years(self):
        for question, (start, end) in (
                ("Did Acme email me today?", days((2026, 3, 11), (2026, 3, 12))),
                ("Did Acme email me this morning?", days((2026, 3, 11), (2026, 3, 12))),
                ("What did Acme send yesterday?", days((2026, 3, 10), (2026, 3, 11))),
                ("What did Acme send the day before yesterday?", days((2026, 3, 9), (2026, 3, 10))),
                ("Did Acme write this week?", days((2026, 3, 9), (2026, 3, 16))),
                ("What did my landlord say about the rent last week?",
                 days((2026, 3, 2), (2026, 3, 9))),
                ("Did Acme write earlier this month?", days((2026, 3, 1), (2026, 4, 1))),
                ("What did Acme send last month?", days((2026, 2, 1), (2026, 3, 1))),
                ("Did Acme write this year?", days((2026, 1, 1), (2027, 1, 1))),
                ("What did Acme send last year?", days((2025, 1, 1), (2026, 1, 1)))):
            self.assertEqual(self.read(question), (start, end), question)

    def test_a_month_a_year_a_weekday_and_a_date(self):
        """A month or a date with no year is the last one that has begun. A weekday is the last
        one before today."""
        for question, (start, end) in (
                ("How much was my gas bill in May?", days((2025, 5, 1), (2025, 6, 1))),
                ("What did Acme send in March?", days((2026, 3, 1), (2026, 4, 1))),
                ("What did Acme send in February?", days((2026, 2, 1), (2026, 3, 1))),
                ("What did the dentist say in December?", days((2025, 12, 1), (2026, 1, 1))),
                ("What did Acme send in May 2024?", days((2024, 5, 1), (2024, 6, 1))),
                ("What did Acme send in May last year?", days((2025, 5, 1), (2025, 6, 1))),
                ("What did Acme send in 2024?", days((2024, 1, 1), (2025, 1, 1))),
                ("What did the bank send on Monday?", days((2026, 3, 9), (2026, 3, 10))),
                ("What did the bank send on Tuesday?", days((2026, 3, 10), (2026, 3, 11))),
                ("What did the bank send on Thursday?", days((2026, 3, 5), (2026, 3, 6))),
                ("What did the bank send on 5 March?", days((2026, 3, 5), (2026, 3, 6))),
                ("What did the bank send on March 5th?", days((2026, 3, 5), (2026, 3, 6))),
                ("What did the bank send on the 5th of March?", days((2026, 3, 5), (2026, 3, 6))),
                ("What did the bank send on 12 March?", days((2025, 3, 12), (2025, 3, 13))),
                ("What did the bank send on May 5th 2025?", days((2025, 5, 5), (2025, 5, 6))),
                ("What did the bank send on the 5th of May 2025?",
                 days((2025, 5, 5), (2025, 5, 6)))):
            self.assertEqual(self.read(question), (start, end), question)

    def test_so_long_ago_since_before_and_after(self):
        for question, (start, end) in (
                ("Did Acme email me 3 days ago?", days((2026, 3, 8), (2026, 3, 9))),
                ("Did Acme email me a day ago?", days((2026, 3, 10), (2026, 3, 11))),
                ("Did Acme email me a week ago?", days((2026, 3, 2), (2026, 3, 9))),
                ("Did Acme email me two weeks ago?", days((2026, 2, 23), (2026, 3, 2))),
                ("Did the council write since May?", days((2025, 5, 1), None)),
                ("Any emails from the council since Monday?", days((2026, 3, 9), None)),
                ("What came from the council since 5 March?", days((2026, 3, 5), None)),
                ("Did the council write since last week?", days((2026, 3, 2), None)),
                ("Did the council write since yesterday?", days((2026, 3, 10), None)),
                ("Did the council write since 2025?", days((2025, 1, 1), None)),
                ("Did the council write before 5 March?", days(None, (2026, 3, 5))),
                ("Did the council write after 5 March?", days((2026, 3, 6), None)),
                ("Did the council write before May?", days(None, (2025, 5, 1))),
                ("Did the council write before last week?", days(None, (2026, 3, 2))),
                ("Did the council write after Monday?", days((2026, 3, 10), None))):
            self.assertEqual(self.read(question), (start, end), question)

    def test_russian_and_ukrainian(self):
        for question, (start, end) in (
                ("Что писал банк вчера?", days((2026, 3, 10), (2026, 3, 11))),
                ("Что прислал банк сегодня?", days((2026, 3, 11), (2026, 3, 12))),
                ("Что писал банк на прошлой неделе?", days((2026, 3, 2), (2026, 3, 9))),
                ("Что писал банк в прошлом месяце?", days((2026, 2, 1), (2026, 3, 1))),
                ("Что прислал банк в мае?", days((2025, 5, 1), (2025, 6, 1))),
                ("Что прислал банк в понедельник?", days((2026, 3, 9), (2026, 3, 10))),
                ("Что прислал банк во вторник?", days((2026, 3, 10), (2026, 3, 11))),
                ("Что прислал банк 5 марта?", days((2026, 3, 5), (2026, 3, 6))),
                ("Что прислал банк 3 дня назад?", days((2026, 3, 8), (2026, 3, 9))),
                ("Что прислал банк неделю назад?", days((2026, 3, 2), (2026, 3, 9))),
                ("Банк писал с мая?", days((2025, 5, 1), None)),
                ("Банк писал с прошлой недели?", days((2026, 3, 2), None)),
                ("Банк писал после понедельника?", days((2026, 3, 10), None)),
                ("Что прислал банк в мае прошлого года?", days((2025, 5, 1), (2025, 6, 1))),
                ("Что прислал банк 5 марта 2025 года?", days((2025, 3, 5), (2025, 3, 6))),
                ("Что прислал банк в 2025 году?", days((2025, 1, 1), (2026, 1, 1))),
                ("Что писал банк позавчера?", days((2026, 3, 9), (2026, 3, 10))),
                ("Что писал банк на этой неделе?", days((2026, 3, 9), (2026, 3, 16))),
                ("Что писал банк в прошлом году?", days((2025, 1, 1), (2026, 1, 1))),
                ("Що надіслав банк учора?", days((2026, 3, 10), (2026, 3, 11))),
                ("Що надіслав банк минулого тижня?", days((2026, 3, 2), (2026, 3, 9))),
                ("Що надіслав банк у травні?", days((2025, 5, 1), (2025, 6, 1))),
                ("Що надіслав банк у понеділок?", days((2026, 3, 9), (2026, 3, 10))),
                ("Що надіслав банк у п’ятницю?", days((2026, 3, 6), (2026, 3, 7))),
                ("Що надіслав банк 5 березня?", days((2026, 3, 5), (2026, 3, 6))),
                ("Що надіслав банк 3 дні тому?", days((2026, 3, 8), (2026, 3, 9))),
                ("Що надіслав банк тиждень тому?", days((2026, 3, 2), (2026, 3, 9))),
                ("Що надіслав банк позавчора?", days((2026, 3, 9), (2026, 3, 10))),
                ("Що надіслав банк цього місяця?", days((2026, 3, 1), (2026, 4, 1))),
                ("Що надіслав банк торік?", days((2025, 1, 1), (2026, 1, 1))),
                ("Банк писав з травня?", days((2025, 5, 1), None)),
                ("Банк писав з минулого місяця?", days((2026, 2, 1), None)),
                ("Банк писав після понеділка?", days((2026, 3, 10), None)),
                ("Банк писав до 5 травня?", days(None, (2025, 5, 5))),
                ("Що надіслав банк у травні 2025 року?", days((2025, 5, 1), (2025, 6, 1))),
                ("Що надіслав банк у 2025 році?", days((2025, 1, 1), (2026, 1, 1)))):
            self.assertEqual(self.read(question), (start, end), question)

    def test_a_question_that_looks_ahead_is_left_alone(self):
        """There a date is when something happens, not when the mail about it came."""
        for question in ("Will my parcel come on Monday?", "When is my flight in December?",
                         "Is the delivery on Friday?", "Is it scheduled on Friday?",
                         "What's on next week?", "I'll be away on Monday, did Acme write?",
                         "When is my appointment this week?", "What did they say about "
                         "yesterday's meeting?", "Что будет в понедельник?",
                         "Коли буде лист у понеділок?", "Find the booking for flights to Lisbon "
                         "in 2026"):
            self.assertIsNone(self.read(question), question)

    def test_a_word_in_ed_that_is_no_past_verb_there_leaves_the_question_alone(self):
        """A name, a word after "the" or "my", one never a verb, or one in a question built on
        "is" or "does" says nothing of the past."""
        for question in ("When is my United flight on Friday?", "When does Ahmed arrive on Friday?",
                         "When does Mohammed land on Saturday?",
                         "What time is the delayed train on Friday?",
                         "When's my scheduled delivery on Friday?",
                         "What's the expected delivery on Monday?",
                         "What's the hundred pound charge on Monday?",
                         "Where is the Wicked show on Saturday?",
                         "When is the Limited edition sale on Saturday?",
                         "What does Acme Limited want in March?",
                         "Why is my flight delayed on Friday?",
                         "when does mohammed land on saturday?", "Any delayed trains on Friday?",
                         "Where're we booked on Friday?", "What's booked on Friday?",
                         "Show hundred pound charges on Monday", "Any news from Ahmed on Friday?"):
            self.assertIsNone(self.read(question), question)
        for question, (start, end) in (
                ("Who emailed me on Monday?", days((2026, 3, 9), (2026, 3, 10))),
                ("Which shop charged me on Monday?", days((2026, 3, 9), (2026, 3, 10))),
                ("What got delivered on Monday?", days((2026, 3, 9), (2026, 3, 10))),
                ("Did the parcel ship today?", days((2026, 3, 11), (2026, 3, 12))),
                ("What did United say about my flight on Friday?",
                 days((2026, 3, 6), (2026, 3, 7)))):
            self.assertEqual(self.read(question), (start, end), question)

    def test_some_phrases_look_back_in_any_question(self):
        """So many days or weeks ago or yesterday can only say when the mail came."""
        for question, (start, end) in (
                ("What is the order number from 3 days ago?", days((2026, 3, 8), (2026, 3, 9))),
                ("What is the order number from 2 weeks ago?", days((2026, 2, 23), (2026, 3, 2))),
                ("What is the order number from a week ago?", days((2026, 3, 2), (2026, 3, 9))),
                ("Какой номер заказа неделю назад?", days((2026, 3, 2), (2026, 3, 9))),
                ("What is the order number from yesterday?", days((2026, 3, 10), (2026, 3, 11)))):
            self.assertEqual(self.read(question), (start, end), question)

    def test_a_question_in_the_present_perfect_is_left_alone(self):
        """"Have", "has", "'ve" or "'s" before a past verb, "'ve got" among them, may be about a
        day to come; "have" as having is not, nor "'s" as whose a time is."""
        for question in ("Have I scheduled anything on Saturday?", "What've I got on Friday?",
                         "What've we got on Friday?", "Has the hotel confirmed my room on Friday?",
                         "What's the school said about the trip on Friday?",
                         "What's Acme told me about the trip on Friday?"):
            self.assertIsNone(self.read(question), question)
        self.assertEqual(self.read("Do I have any emails today?"),
                         days((2026, 3, 11), (2026, 3, 12)))
        self.assertEqual(self.read("Read me yesterday's emails Acme sent"),
                         days((2026, 3, 10), (2026, 3, 11)))

    def test_a_question_not_about_the_past_needs_the_word_for_mail_right_there(self):
        """"Any emails from the school this week?" is about the school, which may have written of
        something happening this week; "any emails this week" is about the mail."""
        self.assertIsNone(self.read("Any emails from the school this week?"))
        for question in ("Any emails this week?", "Read me today's emails from Acme",
                         "Show me the email from today about the boiler",
                         "Was the delivery on Friday?", "Did the parcel ship today?",
                         "Did the bank write today?"):
            self.assertIsNotNone(self.read(question), question)

    def test_a_phrase_that_is_not_on_its_own_leaves_the_question_alone(self):
        """Anything next to or between the words of a phrase, or another time in the question,
        and the question is searched as it was (NEAR_MISSES)."""
        for question in NEAR_MISSES:
            question, now = question if isinstance(question, tuple) else (question, WEDNESDAY)
            with self.subTest(question):
                self.assertIsNone(self.read(question, now))
        monday = days((2026, 3, 9), (2026, 3, 10))
        for question, (start, end) in (("Банк писал до 5 мая?", days(None, (2025, 5, 5))),
                                       ("Банк писал с понедельника?", days((2026, 3, 9), None)),
                                       ("Did Acme write on Monday?", monday),
                                       ("Did Acme write on Monday!", monday),
                                       ("Hi Tux, did Acme write on Monday?", monday),
                                       ("Did Acme or the bank write on Monday?", monday)):
            self.assertEqual(self.read(question), (start, end), question)

    def test_days_ruled_out_leave_the_question_alone(self):
        """"Apart from yesterday" asks for any mail but yesterday's, so yesterday's isn't read
        first. Each word that rules days out has a question here, and with it taken out, the
        same question is read."""
        questions = (
            ("What did Acme send apart from yesterday?", "What did Acme send yesterday?"),
            ("What did Acme send aside from last week?", "What did Acme send last week?"),
            ("Did Acme write anything but last week?", "Did Acme write anything last week?"),
            ("Did Acme write anything except yesterday?", "Did Acme write anything yesterday?"),
            ("What did Acme send excluding last week?", "What did Acme send last week?"),
            ("What did Acme send besides yesterday?", "What did Acme send yesterday?"),
            ("Did Acme write, not counting yesterday?", "Did Acme write yesterday?"),
            ("Что прислал банк кроме вчера?", "Что прислал банк вчера?"),
            ("Что прислал банк помимо вчера?", "Что прислал банк вчера?"),
            ("Что прислал банк за исключением вчера?", "Что прислал банк вчера?"),
            ("Что прислал банк, не считая вчера?", "Что прислал банк вчера?"),
            ("Що надіслав банк крім учора?", "Що надіслав банк учора?"),
            ("Що надіслав банк окрім учора?", "Що надіслав банк учора?"),
            ("Що надіслав банк за винятком учора?", "Що надіслав банк учора?"),
            ("Що надіслав банк, не рахуючи учора?", "Що надіслав банк учора?"))
        said = {word for ruled_out, _ in questions for word in mail_dates.Words(ruled_out).text}
        self.assertLessEqual(mail_dates.EXCLUDING | mail_dates.APART, said)
        for ruled_out, plain in questions:
            with self.subTest(ruled_out):
                self.assertIsNone(self.read(ruled_out))
                self.assertIsNotNone(self.read(plain))
        # "from" alone ties the phrase to the mail: "emails from last week".
        self.assertEqual(self.read("Any emails from last week?"),
                         days((2026, 3, 2), (2026, 3, 9)))

    def test_a_date_to_come_is_no_date_a_mail_came(self):
        """A year still to come, or a date this year that hasn't come, is a date in the mail."""
        for question in ("Did Acme write about the trip in 2027?",
                         "What did Acme send on 5 December 2026?", "Did Acme write after today?",
                         "Did Acme write before 5 December 2026?",
                         "Did Acme write before December 2026?", "Did Acme write before 2027?",
                         "What did Acme say about my flight on 5 December 2027?",
                         "What did Acme send in December 2027?",
                         "Что банк писал про дату рождения 5 мая 1985 года?",
                         "What did Acme say about my birthday in May 1985?"):
            self.assertIsNone(self.read(question), question)

    def test_will_written_as_a_name_is_someone(self):
        self.assertEqual(self.read("What did Will send on Monday?"),
                         days((2026, 3, 9), (2026, 3, 10)))

    def test_the_turn_of_a_year(self):
        for question, (start, end) in (
                ("What did Acme send last week?", days((2025, 12, 29), (2026, 1, 5))),
                ("What did Acme send last month?", days((2025, 12, 1), (2026, 1, 1))),
                ("What did Acme send in December?", days((2025, 12, 1), (2026, 1, 1))),
                ("What did Acme send on Sunday?", days((2026, 1, 4), (2026, 1, 5))),
                ("Did Acme write this week?", days((2026, 1, 5), (2026, 1, 12)))):
            self.assertEqual(self.read(question, MONDAY), (start, end), question)
        self.assertIsNone(self.read("Did Acme write on Monday?", MONDAY))

    def test_a_week_starts_on_monday(self):
        self.assertEqual(self.read("Did Acme write this week?", SUNDAY),
                         days((2026, 3, 2), (2026, 3, 9)))
        self.assertEqual(self.read("Did Acme write last week?", SUNDAY),
                         days((2026, 2, 23), (2026, 3, 2)))

    def test_a_range_holds_from_its_first_moment_to_just_before_its_end(self):
        within = mail_dates.read("What did Acme send yesterday?", WEDNESDAY)
        start, end = (moment.timestamp() * 1e6 for moment in (within.start, within.end))
        self.assertEqual([within.holds(at) for at in (start - 1, start, end - 1, end)],
                         [False, True, True, False])
        self.assertEqual(within.start, datetime(2026, 3, 10))   # midnight, in local time
        before = mail_dates.read("Did the council write before 5 March?", WEDNESDAY)
        self.assertTrue(before.holds(1))
        self.assertFalse(before.holds(datetime(2026, 3, 5).timestamp() * 1e6))
        self.assertFalse(before.holds(0), "a mail with no date is from no time")

    def test_every_month_and_weekday_has_its_name_in_each_language(self):
        for names in (mail_dates.MONTHS, mail_dates.MONTHS_IN, mail_dates.MONTHS_OF):
            self.assertEqual(sorted(set(names.values())), list(range(1, 13)))
        for names in (mail_dates.WEEKDAYS, mail_dates.WEEKDAYS_ON, mail_dates.WEEKDAYS_OF):
            self.assertEqual(sorted(set(names.values())), list(range(7)))
        self.assertEqual(mail_dates.MONTHS_OF["мая"], mail_dates.MONTHS_IN["травні"])
        self.assertEqual(mail_dates.WEEKDAYS_OF["четверга"], mail_dates.WEEKDAYS["thursday"])
        for day in range(7):
            monday = WEDNESDAY.date() - timedelta(days=WEDNESDAY.weekday())
            self.assertEqual((monday + timedelta(days=day)).strftime("%A").lower(),
                             next(name for name, n in mail_dates.WEEKDAYS.items() if n == day))


if __name__ == "__main__":
    unittest.main()
