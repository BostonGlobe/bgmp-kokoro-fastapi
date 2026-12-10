"""
Text normalization module for TTS processing.
Handles various text formats including URLs, emails, numbers, money, and special characters.
Converts them into a format suitable for text-to-speech processing.
"""

import json
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import List, Optional, Union

import inflect
from numpy import number

# from text_to_num import text2num
from torch import mul

from ...structures.schemas import NormalizationOptions

DATA_DIR = Path(__file__).parent / "data"


def load_json_data(name: str) -> dict:
    """Load a lookup table from data/<name>.json, preserving key order."""
    with open(DATA_DIR / f"{name}.json", encoding="utf-8") as file:
        return json.load(file)


# Constants
VALID_TLDS = [
    "com",
    "org",
    "net",
    "edu",
    "gov",
    "mil",
    "int",
    "biz",
    "info",
    "name",
    "pro",
    "coop",
    "museum",
    "travel",
    "jobs",
    "mobi",
    "tel",
    "asia",
    "cat",
    "xxx",
    "aero",
    "arpa",
    "bg",
    "br",
    "ca",
    "cn",
    "de",
    "es",
    "eu",
    "fr",
    "in",
    "it",
    "jp",
    "mx",
    "nl",
    "ru",
    "uk",
    "us",
    "io",
    "co",
]

VALID_UNITS = load_json_data("valid_units")

SYMBOL_REPLACEMENTS = load_json_data("symbol_replacements")

MONEY_UNITS = {
    symbol: tuple(names)
    for symbol, names in load_json_data("money_units").items()
}

COMMON_ABBREVIATIONS = load_json_data("common_abbreviations")

# AP-style state abbreviations (not postal codes), per Purdue OWL:
# https://owl.purdue.edu/owl/subject_specific_writing/journalism_and_journalistic_writing/ap_style.html
AP_STATE_ABBREVIATIONS = load_json_data("ap_state_abbreviations")

# These forms also occur as titles, ordinary words, or other abbreviations.
CONTEXT_REQUIRED_STATE_ABBREVIATIONS = {
    "Ark.",
    "Conn.",
    "Del.",
    "Ill.",
    "Ind.",
    "Mass.",
    "Miss.",
    "Mo.",
    "Ore.",
    "Pa.",
    "Wash.",
}
AP_STATE_PATTERN = re.compile(
    r"\b(?P<abbreviation>"
    + "|".join(
        sorted(map(re.escape, AP_STATE_ABBREVIATIONS), key=len, reverse=True)
    )
    + r")(?!\w)"
)
# A capitalized place-name component before a comma is a geographic heuristic,
# not a city lookup. It accepts multiword names and uppercase datelines too.
STATE_CITY_CONTEXT_PATTERN = re.compile(
    r"\b[A-Z][A-Za-z]*(?:[-'’][A-Za-z]+)*,[ \t]*\Z"
)
STATE_POLITICAL_CONTEXT_PATTERN = re.compile(r"\b(?:D|R|I)[ \t]*[-–—][ \t]*\Z")
# An abbreviation's final dot also closes a sentence at end of input or
# before a capitalized next sentence, allowing closing quotes/brackets.
ABBREVIATION_SENTENCE_END_PATTERN = re.compile(
    r"[\"'”’\)\]\}]*(?:\s+(?=[A-Z])|\s*\Z)"
)
POLITICAL_PARTIES = {"D": "Democrat", "R": "Republican", "I": "Independent"}
POLITICAL_AFFILIATION_PATTERN = re.compile(
    r"\b([DRI])([ \t]*[-–—][ \t]*)("
    + "|".join(
        sorted(
            map(re.escape, AP_STATE_ABBREVIATIONS.values()),
            key=len,
            reverse=True,
        )
    )
    + r"|Alaska|Hawaii|Idaho|Iowa|Maine|Ohio|Texas|Utah)(?!\w)"
)

MONTH_ABBREVIATIONS = load_json_data("month_abbreviations")

MULTIPLIER_TRANSLATION = load_json_data("multiplier_translation")

# Acronyms pronounced as words; keys are preserved without letter spacing.
SPOKEN_ACRONYMS = load_json_data("spoken_acronyms")

# Pre-compiled regex patterns for performance
EMAIL_PATTERN = re.compile(
    r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-z]{2,}\b", re.IGNORECASE
)
URL_PATTERN = re.compile(
    r"(https?://|www\.|)+(localhost|[a-zA-Z0-9.-]+(\.(?:"
    + "|".join(VALID_TLDS)
    + r"))+|[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3})(:[0-9]+)?([/?][^\s]*)?",
    re.IGNORECASE,
)

UNIT_PATTERN = re.compile(
    r"((?<!\w)([+-]?)(\d{1,3}(,\d{3})*|\d+)(\.\d+)?)\s*("
    + "|".join(sorted(list(VALID_UNITS.keys()), reverse=True))
    + r"""){1}(?=[^\w\d]{1}|\b)""",
    re.IGNORECASE,
)

TIME_PATTERN = re.compile(
    r"([0-9]{1,2} ?: ?[0-9]{2}( ?: ?[0-9]{2})?)( ?(pm|am)\b)?", re.IGNORECASE
)
TIME_ABBREVIATION_PATTERN = re.compile(
    r"(?<!\w)([ap])\.m\.(?!\w)|(?<=\d)([ap])\.m\.(?!\w)",
    re.IGNORECASE,
)

MONEY_PATTERN = re.compile(
    r"(-?)(["
    + "".join(MONEY_UNITS.keys())
    + r"])(\d+(?:\.\d+)?)((?: hundred| thousand| (?:[bm]|tr|quadr)illion|k|m|b|t)*)\b",
    re.IGNORECASE,
)

NUMBER_PATTERN = re.compile(
    r"(-?)(\d+(?:\.\d+)?)((?: hundred| thousand| (?:[bm]|tr|quadr)illion|k|m|b)*)\b",
    re.IGNORECASE,
)

DEFAULT_PRONUNCIATION_DICTIONARY = load_json_data(
    "default_pronunciation_dictionary"
)

INFLECT_ENGINE = inflect.engine()

# Pronunciation normalization --------------------------------------------------------------


def handle_pronunciations(text: str, pronunciation_dict: dict = None) -> str:
    """
    Normalizes non-traditional names in the given text by converting them to their phonetic IPA representations.

    Args:
        text (str): The input text containing non-traditional names.
        pronunciation_dict (dict, optional): A dictionary of words and their International Phonetic Alphabet spellings.

    Returns:
        str: The text with non-traditional names normalized.
    """

    def preprocess_pronunciation(
        proper_noun: str, possessive: str, pn_to_ipa: dict
    ):
        """
        Converts a proper noun, plus any possessive suffix, to its phonetic IPA form.

        Args:
            proper_noun (str): The dictionary word that matched.
            possessive (str): A trailing "'s" or "'" (straight or curly), or "".

        Returns:
            str: The word with its IPA pronunciation, followed by a newline break.
        """
        ipa = pn_to_ipa[proper_noun]
        if not ipa:
            # Return the original text if IPA is not available
            return proper_noun + possessive

        # A bare apostrophe is only possessive after a final s ("Celtics'").
        # Otherwise it is probably a closing quote, so leave it outside.
        if possessive in ("'", "’") and not proper_noun.endswith("s"):
            return f"[{proper_noun}]({ipa})\n{possessive}"

        if possessive in ("'s", "’s"):
            ipa = f"/{ipa.strip('/')}{possessive_phonemes(ipa)}/"

        return f"[{proper_noun}{possessive}]({ipa})\n"

    pn_to_ipa = DEFAULT_PRONUNCIATION_DICTIONARY.copy()
    if pronunciation_dict:
        pn_to_ipa.update(pronunciation_dict)

    # Match the exact known proper nouns, including multi-word and hyphenated names.
    pn_pattern = re.compile(
        r"\b(?:"
        + "|".join(
            sorted(
                (re.escape(town.strip()) for town in pn_to_ipa.keys()),
                key=len,
                reverse=True,
            )
        )
        + r")\b"
        # Optional possessive: 's (straight or curly), or a bare apostrophe.
        + r"(?P<possessive>['’]s\b|['’](?!\w))?"
    )

    def replace(match: re.Match[str]) -> str:
        possessive = match.group("possessive") or ""
        proper_noun = match.group(0)[: len(match.group(0)) - len(possessive)]
        return preprocess_pronunciation(proper_noun, possessive, pn_to_ipa)

    return pn_pattern.sub(replace, text)


def possessive_phonemes(ipa: str) -> str:
    """Phonemes for a possessive 's, chosen by the word's final sound.

    "ᵻz" after a sibilant (Lenox's), "s" after a voiceless consonant
    (Natick's, Rehoboth's), otherwise "z" (NVIDIA's).
    """
    final_sound = ipa.strip("/ ").rstrip("ˈˌ'ː")[-1:]
    if final_sound in ("s", "z", "ʃ", "ʒ", "ʧ", "ʤ") or ipa.rstrip(
        "/"
    ).endswith(("tʃ", "dʒ")):
        return "ᵻz"
    if final_sound in ("p", "t", "k", "f", "θ"):
        return "s"
    return "z"


def handle_common_abbreviations(
    text, abbreviations_dict: dict = COMMON_ABBREVIATIONS
) -> str:
    """
    Expand common abbreviations into the full word
    """

    def preprocess_abbreviations(abbreviation: str):
        return abbreviations_dict[abbreviation]

    # Match the exact known abbreviations
    pattern = re.compile(
        r"\b(?:"
        + "|".join(
            sorted(
                (
                    re.escape(abbreviation.strip())
                    for abbreviation in abbreviations_dict.keys()
                ),
                key=len,
                reverse=True,
            )
        )
        + r")(?!\w)"
    )
    return pattern.sub(
        lambda match: preprocess_abbreviations(match.group(0)), text
    )


def handle_state_abbreviations(text: str) -> str:
    """Expand AP state forms, requiring context for ambiguous abbreviations.

    A city followed by a comma ("Dover, Del.") or a political affiliation
    ("D-Ind.") permits expansion. Otherwise ambiguous forms stay unchanged,
    including titles before names ("Del. Smith") and words ("Attend Mass.").
    Matching is case-sensitive and requires the AP spelling and periods.
    Party prefixes in state affiliations expand too ("D-Ind." becomes
    "Democrat-Indiana"), preserving the original dash and spacing.
    Preserve surrounding punctuation. Retain the abbreviation's final period
    when it also ends a sentence.
    """

    def replace(match: re.Match[str]) -> str:
        abbreviation = match.group("abbreviation")
        if abbreviation in CONTEXT_REQUIRED_STATE_ABBREVIATIONS:
            preceding = text[: match.start()]
            if not (
                STATE_CITY_CONTEXT_PATTERN.search(preceding)
                or STATE_POLITICAL_CONTEXT_PATTERN.search(preceding)
            ):
                return match.group(0)
        ending = ""
        if ABBREVIATION_SENTENCE_END_PATTERN.match(text, match.end()):
            ending = "."
        return AP_STATE_ABBREVIATIONS[abbreviation] + ending

    text = AP_STATE_PATTERN.sub(replace, text)
    return POLITICAL_AFFILIATION_PATTERN.sub(
        lambda match: (
            POLITICAL_PARTIES[match.group(1)] + match.group(2) + match.group(3)
        ),
        text,
    )


# Letter names in Kokoro/misaki phoneme notation (from misaki's us_gold lexicon).
LETTER_PHONEMES = load_json_data("letter_phonemes")

# An uppercase run, optionally followed by a plural or possessive suffix.
# "'S" (uppercase) comes from the consonant-plural rewrite earlier in normalize_text.
ACRONYM_PATTERN = re.compile(r"\b([A-Z]{2,})('[sS]|s)?\b")

# A single capital letter with a possessive or "-ers" suffix: "Gen Z's", "A's",
# "Gen Y'ers", "Gen Xers". Without an apostrophe, "-ers" is only accepted after
# X, Y and Z so that real words like "Hers" are left alone.
SINGLE_LETTER_SUFFIX_PATTERN = re.compile(
    r"\b([A-Z])('[sS]|'ers|(?<=[XYZ])ers)\b"
)

# A run of dotted ASCII initials between two words that could be names.
NAME_WORD = r"[^\W\d_]+(?:['’-][^\W\d_]+)*"
MIDDLE_INITIALS_PATTERN = re.compile(
    rf"\b(?P<given>{NAME_WORD})(?P<space>[ \t]+)"
    rf"(?P<initials>[A-Z]\.(?:[ \t]*[A-Z]\.)*)(?=[ \t]+(?P<surname>{NAME_WORD})\b)"
)
LETTER_LABEL_WORDS = {
    "answer",
    "appendix",
    "chapter",
    "choice",
    "class",
    "exhibit",
    "figure",
    "grade",
    "group",
    "item",
    "letter",
    "option",
    "part",
    "plan",
    "section",
    "table",
    "team",
    "the",
    "type",
    "version",
    "vitamin",
}

# Roman numerals built from I, V, X, L only. C, D and M are left out so that
# real acronyms like CD, DC, MD and MC are still spelled.
ROMAN_NUMERAL_PATTERN = re.compile(r"^(?:L?X{0,3})(?:IX|IV|V?I{0,3})$")
ROMAN_VALUES = load_json_data("roman_values")

# Words after which a Roman numeral is read as a cardinal ("World War two").
# After any other capitalised word it is read as a regnal ordinal ("Henry the eighth").
ROMAN_CARDINAL_CONTEXT = {
    "war",
    "bowl",
    "part",
    "chapter",
    "act",
    "volume",
    "vol",
    "phase",
    "title",
    "article",
    "section",
    "book",
    "round",
    "level",
    "type",
    "class",
    "stage",
    "grade",
    "category",
    "episode",
    "season",
    "series",
    "appendix",
    "schedule",
}

# Sentence-initial words that are capitalised but are not names ("The IV bag").
ROMAN_NON_NAME_WORDS = {
    "the",
    "a",
    "an",
    "this",
    "that",
    "these",
    "those",
    "his",
    "her",
    "their",
    "its",
    "our",
    "my",
    "your",
    "no",
    "each",
    "every",
    "and",
    "or",
    "but",
}


def roman_to_int(numeral: str) -> int:
    total = 0
    for current, following in zip(numeral, numeral[1:] + " "):
        value = ROMAN_VALUES[current]
        total += -value if ROMAN_VALUES.get(following, 0) > value else value
    return total


def spell_acronym_phonemes(acronym: str, suffix: str = "") -> str:
    """Spell an acronym letter by letter using Kokoro's inline phoneme syntax.

    Every letter but the last gets secondary stress, e.g. NBA -> ˌɛnbˌiˈA.
    A plural/possessive suffix is voiced according to the final letter name,
    and an "-ers" suffix is read as "erz" (Gen Y'ers -> wˈIəɹz).
    """
    letters = [LETTER_PHONEMES[letter] for letter in acronym]
    phonemes = "".join(p.replace("ˈ", "ˌ") for p in letters[:-1]) + letters[-1]
    if suffix.lstrip("'") == "ers":
        phonemes += "əɹz"
    elif suffix:
        last = acronym[-1]
        if last in "HSX":
            phonemes += "ᵻz"
        elif last == "F":
            phonemes += "s"
        else:
            phonemes += "z"
    return f"[{acronym}{suffix}](/{phonemes}/)"


def handle_middle_initials(text: str) -> str:
    """Spell middle initials without exposing their dots to the chunker."""

    def replace(match: re.Match[str]) -> str:
        given, surname = match.group("given", "surname")
        if given.lower() in LETTER_LABEL_WORDS or not all(
            name[0].isupper() and any(letter.islower() for letter in name[1:])
            for name in (given, surname)
        ):
            return match.group(0)

        initials = " ".join(
            spell_acronym_phonemes(initial)
            for initial in re.findall(r"[A-Z]", match.group("initials"))
        )
        return given + match.group("space") + initials

    return MIDDLE_INITIALS_PATTERN.sub(replace, text)


def handle_acronyms(text: str) -> str:
    """Spell out uppercase acronyms, except spoken acronyms and Roman numerals."""

    def replace(match: re.Match[str]) -> str:
        acronym, suffix = match.group(1), match.group(2) or ""

        if acronym in SPOKEN_ACRONYMS:
            return match.group(0)

        # Roman numerals directly after a capitalised word: "World War II", "Henry VIII".
        if not suffix and ROMAN_NUMERAL_PATTERN.match(acronym):
            previous = re.search(
                r"\b([A-Z][A-Za-z]*)\.?\s+$", text[: match.start()]
            )
            if (
                previous
                and previous.group(1).lower() not in ROMAN_NON_NAME_WORDS
            ):
                value = roman_to_int(acronym)
                if previous.group(1).lower() in ROMAN_CARDINAL_CONTEXT:
                    return INFLECT_ENGINE.number_to_words(value)
                return f"the {INFLECT_ENGINE.number_to_words(INFLECT_ENGINE.ordinal(value))}"

        return spell_acronym_phonemes(acronym, suffix)

    text = ACRONYM_PATTERN.sub(replace, text)
    return SINGLE_LETTER_SUFFIX_PATTERN.sub(
        lambda match: spell_acronym_phonemes(match.group(1), match.group(2)),
        text,
    )


# Remove HTML tags while preserving their text content.


def handle_html_tags_and_content(text):
    # Attribute values may contain newlines or a quoted greater-than sign.
    clean_text = re.sub(
        r"""</?[A-Za-z][\w:.-]*(?:[^>"']|"[^"]*"|'[^']*')*>""", "", text
    )
    return clean_text


HYPHENATED_COMPOUND_PATTERN = re.compile(r"\b[A-Za-z]+(?:-[A-Za-z]+)+\b")


def handle_hyphenated_compounds(text: str) -> str:
    """Split a hyphenated compound where the parts would run together.

    misaki reads a hyphenated compound as one word, so a final consonant
    slides onto a following vowel: "distinctive-yet-easily" is heard as
    "distinctive yet teasily". The whole compound is split into separate words
    when any joint has a left part ending in a consonant and a right part
    starting with a vowel, both at least three letters. Short prefixes and
    parts ("re-enter", "co-op", "x-ray", "follow-up") and number words
    ("twenty-eight") are left alone.
    """

    def runs_together(left: str, right: str) -> bool:
        return (
            len(left) >= 3
            and len(right) >= 3
            and left[-1].lower() not in "aeiouwy"
            and right[0].lower() in "aeiou"
        )

    def split(match: re.Match[str]) -> str:
        parts = match.group(0).split("-")
        if any(runs_together(a, b) for a, b in zip(parts, parts[1:])):
            return " ".join(parts)
        return match.group(0)

    return HYPHENATED_COMPOUND_PATTERN.sub(split, text)


def handle_slashes(text):
    # Add spaces around slashes in the text for better readability
    # Example: Convert "and/or" to "and / or"
    text = text.replace("/", " / ")
    return text


# Date normalization --------------------------------------------------------------
def handle_month_abbreviations(text):
    # Normalize dates in the text
    # Example: Convert "Jan. 23, 2025" to "January 23, 2025"
    for abbr, full in MONTH_ABBREVIATIONS.items():
        text = text.replace(abbr, full)
    return text


def handle_date_ranges(text):
    # Normalize date ranges in the text
    # Example: Convert "Jan. 23-25, 2025" to "January 23 to 25, 2025"
    date_range_pattern = re.compile(
        r"(\b(?:Jan\.|Feb\.|Mar\.|Apr\.|May\.|Jun\.|Jul\.|Aug\.|Sep\.|Oct\.|Nov\.|Dec\.)\s+\d{1,2})-(\d{1,2})"
    )
    abbrev = date_range_pattern.sub(
        lambda m: f"{handle_month_abbreviations(m.group(1))} to {m.group(2)}",
        text,
    )
    full_month_range_pattern = re.compile(
        r"(\b(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2})-(\d{1,2})"
    )
    full = full_month_range_pattern.sub(
        lambda m: f"{m.group(1)} to {m.group(2)}", abbrev
    )
    return full


def handle_scores(text):
    # Normalize scores in the text
    # Example: Convert "3-2" to "three - two"
    score_pattern = re.compile(r"(\d+)-(\d+)")
    return score_pattern.sub(
        lambda m: f"{INFLECT_ENGINE.number_to_words(int(m.group(1)))} - {INFLECT_ENGINE.number_to_words(int(m.group(2)))}",
        text,
    )


def handle_number_abbreviations(text):
    # Normalize number abbreviations in the text
    # Example: Convert "No. 1" to "Number one"
    number_abbr_pattern = re.compile(r"No\. (\d+)")
    return number_abbr_pattern.sub(
        lambda m: f"Number {INFLECT_ENGINE.number_to_words(int(m.group(1)))}",
        text,
    )


MONTH_NAMES = "January|February|March|April|May|June|July|August|September|October|November|December"
ORDINAL_SUFFIX = r"(?:st|nd|rd|th)?"
# A day number that is not part of a time, decimal or percentage.
DAY = rf"(\d{{1,2}}){ORDINAL_SUFFIX}\b(?![:.]\d|%)"

# "November 5", "November 5th", "November 5 to 7", "March 3-4"
MONTH_DAY_PATTERN = re.compile(
    rf"\b({MONTH_NAMES})\s+{DAY}(?:(\s*(?:-|–|to|through|and)\s*){DAY})?"
)
# "5 November", "the 5th of November"
DAY_MONTH_PATTERN = re.compile(
    rf"\b(?:([Tt]he)\s+)?{DAY}\s+(?:of\s+)?({MONTH_NAMES})\b"
)


def ordinal_words(day: int) -> str:
    return INFLECT_ENGINE.number_to_words(INFLECT_ENGINE.ordinal(day))


def handle_date_ordinals(text: str) -> str:
    """Read the day in a date as an ordinal.

    "November 5" -> "November fifth", "March 3-4" -> "March third to fourth",
    "5 November" -> "the fifth of November".
    """

    def month_day(m: re.Match[str]) -> str:
        month, day, joiner, end_day = m.groups()
        if not 1 <= int(day) <= 31:
            return m.group(0)
        result = f"{month} {ordinal_words(int(day))}"
        if end_day:
            if 1 <= int(end_day) <= 31:
                joiner = joiner.strip()
                joiner = "to" if joiner in ("-", "–") else joiner
                return f"{result} {joiner} {ordinal_words(int(end_day))}"
            # Not a day range, e.g. "May 5-2025": only convert the first day
            return result + m.group(0)[m.start(3) - m.start(0) :]
        return result

    text = MONTH_DAY_PATTERN.sub(month_day, text)

    def day_month(m: re.Match[str]) -> str:
        the, day, month = m.groups()
        if not 1 <= int(day) <= 31:
            return m.group(0)
        return f"{the or 'the'} {ordinal_words(int(day))} of {month}"

    return DAY_MONTH_PATTERN.sub(day_month, text)


# Radio stations whose frequency is read digit by digit ("Kiss 108" -> "Kiss one oh eight").
RADIO_STATIONS = load_json_data("radio_stations")
RADIO_STATION_PATTERN = re.compile(
    r"\b(?:"
    + "|".join(
        re.escape(name)
        for name in sorted(RADIO_STATIONS, key=len, reverse=True)
    )
    + r")(?!\w|\.\d)",
    re.IGNORECASE,
)
# Any FM frequency: "106.7 FM", "98.5FM"
FM_FREQUENCY_PATTERN = re.compile(
    r"\b(\d{2,3}(?:\.\d)?)\s*(FM)\b", re.IGNORECASE
)


def frequency_to_words(frequency: str) -> str:
    """ "106.7" -> "one oh six point seven", "98.5" -> "ninety-eight point five"."""
    whole, _, decimal = frequency.partition(".")
    if len(whole) == 3:
        words = f"{INFLECT_ENGINE.number_to_words(whole[0])} "
        words += (
            f"oh {INFLECT_ENGINE.number_to_words(whole[2])}"
            if whole[1] == "0"
            else INFLECT_ENGINE.number_to_words(whole[1:])
        )
    else:
        words = INFLECT_ENGINE.number_to_words(whole)
    if decimal:
        words += f" point {INFLECT_ENGINE.number_to_words(decimal)}"
    return words


def handle_radio_stations(text: str) -> str:
    """Read radio station frequencies the way stations say them on air."""
    lookup = {name.lower(): spoken for name, spoken in RADIO_STATIONS.items()}
    text = RADIO_STATION_PATTERN.sub(
        lambda m: lookup[m.group(0).lower()], text
    )

    def fm(m: re.Match[str]) -> str:
        if not 87.5 <= float(m.group(1)) <= 108:
            return m.group(0)
        return f"{frequency_to_words(m.group(1))} {m.group(2)}"

    return FM_FREQUENCY_PATTERN.sub(fm, text)


def handle_units(u: re.Match[str]) -> str:
    """Converts units to their full form"""
    unit_string = u.group(6).strip()
    unit = unit_string

    if unit_string.lower() in VALID_UNITS:
        unit = VALID_UNITS[unit_string.lower()].split(" ")

        # Handles the B vs b case
        if unit[0].endswith("bit"):
            b_case = unit_string[min(1, len(unit_string) - 1)]
            if b_case == "B":
                unit[0] = unit[0][:-3] + "byte"

        number = u.group(1).strip()
        unit[0] = INFLECT_ENGINE.no(unit[0], number)
    return " ".join(unit)


def conditional_int(number: float, threshold: float = 0.00001):
    if abs(round(number) - number) < threshold:
        return int(round(number))
    return number


def translate_multiplier(multiplier: str) -> str:
    """Translate multiplier abrevations to words"""

    if multiplier.lower() in MULTIPLIER_TRANSLATION:
        return MULTIPLIER_TRANSLATION[multiplier.lower()]
    return multiplier.strip()


def number_words(number) -> str:
    """number_to_words without the commas between groups.

    inflect writes 2600 as "two thousand, six hundred". Remove the generated
    comma so the number reads as one phrase.
    """
    return INFLECT_ENGINE.number_to_words(number).replace(",", "")


def split_four_digit(number: float):
    """Read a four-digit number as a year.

    1605 -> "sixteen oh five", 1900 -> "nineteen hundred",
    2013 -> "two thousand thirteen" (not "twenty thirteen", which is easily
    misheard as "twenty thirty"), 1984 -> "nineteen eighty-four".
    """
    number = int(conditional_int(number))
    century, rest = divmod(number, 100)
    century_words = INFLECT_ENGINE.number_to_words(century)
    rest_words = INFLECT_ENGINE.number_to_words(rest)
    if rest == 0:
        return f"{century_words} hundred"
    if 2010 <= number <= 2019:
        return f"two thousand {rest_words}"
    if rest < 10:
        return f"{century_words} oh {rest_words}"
    return f"{century_words} {rest_words}"


def handle_numbers(n: re.Match[str]) -> str:
    number = n.group(2)

    try:
        number = float(number)
    except:
        return n.group()

    if n.group(1) == "-":
        number *= -1

    multiplier = translate_multiplier(n.group(3))

    number = conditional_int(number)
    if multiplier != "":
        multiplier = f" {multiplier}"
    else:
        if (
            number % 1 == 0
            and len(str(number)) == 4
            and number > 1500
            and number % 1000 > 9
        ):
            return split_four_digit(number)

    return f"{number_words(number)}{multiplier}"


def handle_money(m: re.Match[str]) -> str:
    """Convert money expressions to spoken form"""

    bill, coin = MONEY_UNITS[m.group(2)]

    number = m.group(3)

    try:
        number = float(number)
    except:
        return m.group()

    if m.group(1) == "-":
        number *= -1

    multiplier = translate_multiplier(m.group(4))

    if multiplier != "":
        multiplier = f" {multiplier}"

    if number % 1 == 0 or multiplier != "":
        text_number = f"{number_words(conditional_int(number))}{multiplier} {INFLECT_ENGINE.plural(bill, count=number)}"
    else:
        sub_number = int(str(number).split(".")[-1].ljust(2, "0"))

        text_number = f"{number_words(int(math.floor(number)))} {INFLECT_ENGINE.plural(bill, count=number)} and {INFLECT_ENGINE.number_to_words(sub_number)} {INFLECT_ENGINE.plural(coin, count=sub_number)}"

    return text_number


def handle_decimal(num: re.Match[str]) -> str:
    """Convert decimal numbers to spoken form"""
    a, b = num.group().split(".")
    return " point ".join([a, " ".join(b)])


def handle_email(m: re.Match[str]) -> str:
    """Convert email addresses into speakable format"""
    email = m.group(0)
    parts = email.split("@")
    if len(parts) == 2:
        user, domain = parts
        user = (
            user.replace(".", " dot ")
            .replace("_", " underscore ")
            .replace("-", " dash ")
            .strip()
        )
        domain = domain.replace(".", " dot ")
        return f"{user} at {domain}"
    return email


def handle_url(u: re.Match[str]) -> str:
    """Make URLs speakable by converting special characters to spoken words"""
    if not u:
        return ""

    url = u.group(0).strip()

    # Handle protocol first
    url = re.sub(
        r"^https?://",
        lambda a: "https " if "https" in a.group() else "http ",
        url,
        flags=re.IGNORECASE,
    )
    url = re.sub(r"^www\.", "www ", url, flags=re.IGNORECASE)

    # Handle port numbers before other replacements
    url = re.sub(r":(\d+)(?=/|$)", lambda m: f" colon {m.group(1)}", url)

    # Split into domain and path
    parts = url.split("/", 1)
    domain = parts[0]
    path = parts[1] if len(parts) > 1 else ""

    # Handle dots in domain
    domain = domain.replace(".", " dot ")

    # Reconstruct URL
    if path:
        url = f"{domain} slash {path}"
    else:
        url = domain

    # Replace remaining symbols with words
    url = url.replace("-", " dash ")
    url = url.replace("_", " underscore ")
    url = url.replace("?", " question-mark ")
    url = url.replace("=", " equals ")
    url = url.replace("&", " ampersand ")
    url = url.replace("%", " percent ")
    url = url.replace(":", " colon ")  # Handle any remaining colons
    url = url.replace("/", " slash ")  # Handle any remaining slashes

    # Clean up extra spaces
    return re.sub(r"\s+", " ", url).strip()


PHONE_PATTERN = re.compile(
    r"(?<!\d)(\+?\d{1,2})?([ .-]?)(\(?\d{3}\)?)[\s.-](\d{3})[\s.-](\d{4})(?!\d)"
)


def handle_phone_number(p: re.Match[str]) -> str:
    """Read a phone number digit by digit, with "oh" for zero and a pause
    between groups: "(617) 798-0874" -> "six one seven, seven nine eight,
    oh eight seven four"."""
    p = list(p.groups())

    def digits(value: str) -> str:
        return " ".join(
            "oh" if digit == "0" else INFLECT_ENGINE.number_to_words(digit)
            for digit in value
        )

    parts = []
    if p[0] is not None:
        parts.append(digits(p[0].replace("+", "")))
    parts.append(digits(p[2].replace("(", "").replace(")", "")))
    parts.append(digits(p[3]))
    parts.append(digits(p[4]))

    # Without a country code, the optional separator group matched the
    # character before the number (e.g. the space after "Call"), so keep it.
    prefix = p[1] if p[0] is None else ""
    return prefix + ", ".join(parts)


def handle_time_abbreviations(text: str) -> str:
    """Route dotted a.m./p.m. through letter spelling, retaining sentence dots."""

    def replace(match: re.Match[str]) -> str:
        prefix = " " if match.group(2) else ""
        abbreviation = (match.group(1) or match.group(2)).upper() + "M"
        ending = (
            "."
            if ABBREVIATION_SENTENCE_END_PATTERN.match(text, match.end())
            else ""
        )
        return prefix + abbreviation + ending

    return TIME_ABBREVIATION_PATTERN.sub(replace, text)


def handle_time(t: re.Match[str]) -> str:
    t = t.groups()

    time_parts = t[0].split(":")

    numbers = []
    numbers.append(INFLECT_ENGINE.number_to_words(time_parts[0].strip()))

    minute_number = INFLECT_ENGINE.number_to_words(time_parts[1].strip())
    if int(time_parts[1]) < 10:
        if int(time_parts[1]) != 0:
            numbers.append(f"oh {minute_number}")
    else:
        numbers.append(minute_number)

    half = ""
    if len(time_parts) > 2:
        seconds_number = INFLECT_ENGINE.number_to_words(time_parts[2].strip())
        second_word = INFLECT_ENGINE.plural(
            "second", int(time_parts[2].strip())
        )
        numbers.append(f"and {seconds_number} {second_word}")
    elif t[2] is None and int(time_parts[1]) == 0:
        numbers.append("o'clock")

    if t[2] is not None:
        half = " " + t[2].strip()

    return " ".join(numbers) + half


def normalize_text(
    text: str, normalization_options: NormalizationOptions
) -> str:
    """Normalize text for TTS processing"""

    if normalization_options.html_normalization:
        text = handle_html_tags_and_content(text)

    # Handle email addresses first if enabled
    if normalization_options.email_normalization:
        text = EMAIL_PATTERN.sub(handle_email, text)

    # Handle URLs if enabled
    if normalization_options.url_normalization:
        text = URL_PATTERN.sub(handle_url, text)

    # Pre-process numbers with units if enabled
    if normalization_options.unit_normalization:
        text = UNIT_PATTERN.sub(handle_units, text)

    # Replace optional pluralization
    if normalization_options.optional_pluralization_normalization:
        text = re.sub(r"\(s\)", "s", text)

    # Normalize all-caps weekday and month names before dates and acronyms.
    text = re.sub(
        r"\b(?:MONDAY|TUESDAY|WEDNESDAY|THURSDAY|FRIDAY|SATURDAY|SUNDAY|"
        r"JANUARY|FEBRUARY|MARCH|APRIL|MAY|JUNE|JULY|AUGUST|SEPTEMBER|"
        r"OCTOBER|NOVEMBER|DECEMBER)\b",
        lambda match: match.group(0).capitalize(),
        text,
    )

    if normalization_options.month_abbreviation_normalization:
        text = handle_month_abbreviations(text)

    if normalization_options.date_range_normalization:
        text = handle_date_ranges(text)

    if normalization_options.date_ordinal_normalization:
        text = handle_date_ordinals(text)

    if normalization_options.radio_station_normalization:
        text = handle_radio_stations(text)

    # Replace phone numbers before scores, which would otherwise turn
    # "798-0874" into a score
    if normalization_options.phone_normalization:
        text = PHONE_PATTERN.sub(handle_phone_number, text)

    if normalization_options.score_normalization:
        text = handle_scores(text)

    if normalization_options.number_abbreviation_normalization:
        text = handle_number_abbreviations(text)

    # Expand state abbreviations before later punctuation/acronym handling.
    text = handle_state_abbreviations(text)

    # Expand common abbreviations
    text = handle_common_abbreviations(text)

    # Replace quotes and brackets (additional cleanup)
    text = text.replace(chr(8216), "'").replace(chr(8217), "'")
    text = text.replace("«", chr(8220)).replace("»", chr(8221))
    text = text.replace(chr(8220), '"').replace(chr(8221), '"')

    # Handle CJK punctuation and some non standard chars
    for a, b in zip("、。！，：；？–", ",.!,:;?-"):
        text = text.replace(a, b + " ")

    # Handle simple time in the format of HH:MM:SS (am/pm)
    text = handle_time_abbreviations(text)
    text = TIME_PATTERN.sub(
        handle_time,
        text,
    )

    # Clean up whitespace
    text = re.sub(r"[^\S \n]", " ", text)
    text = re.sub(r"  +", " ", text)
    text = re.sub(r"(?<=\n) +(?=\n)", "", text)

    # Handle special characters that might cause audio artifacts first
    # Replace newlines with spaces (or pauses if needed)
    text = text.replace("\n", " ")
    text = text.replace("\r", " ")

    # Handle titles and abbreviations
    text = re.sub(r"\bD[Rr]\.(?= [A-Z])", "Doctor", text)
    text = re.sub(r"\b(?:Mr\.|MR\.(?= [A-Z]))", "Mister", text)
    text = re.sub(r"\b(?:Ms\.|MS\.(?= [A-Z]))", "Miss", text)
    text = re.sub(r"\b(?:Mrs\.|MRS\.(?= [A-Z]))", "Mrs", text)
    text = re.sub(r"\betc\.(?! [A-Z])", "etc", text)

    # Handle common words
    text = re.sub(r"(?i)\b(y)eah?\b", r"\1e'a", text)

    # Handle numbers and money BEFORE replacing special characters
    text = re.sub(r"(?<=\d),(?=\d)", "", text)

    text = MONEY_PATTERN.sub(
        handle_money,
        text,
    )

    text = NUMBER_PATTERN.sub(handle_numbers, text)

    text = re.sub(r"\d*\.\d+", handle_decimal, text)

    if normalization_options.punctuation_pacing_normalization:
        text = handle_slashes(text)

    # Handle other problematic symbols AFTER money/number processing
    if normalization_options.replace_remaining_symbols:
        for symbol, replacement in SYMBOL_REPLACEMENTS.items():
            text = text.replace(symbol, replacement)

    # Handle various formatting
    text = re.sub(r"(?<=\d)-(?=\d)", " to ", text)
    text = re.sub(r"(?<=\d)S", " S", text)
    text = re.sub(r"(?<=[BCDFGHJ-NP-TV-Z])'?s\b", "'S", text)
    text = re.sub(r"(?<=X')S\b", "s", text)

    # Recognize compact middle initials before joining dotted abbreviations.
    text = handle_middle_initials(text)
    # A final dot in a dotted initialism is not a sentence boundary when
    # another word follows on the same line (e.g. "U.S. District Attorney").
    # Keep dots at the end of text or before punctuation as sentence markers.
    text = re.sub(
        r"(?<![\w.])(?:[A-Z]\.){2,}(?=[ \t]+[A-Za-z])",
        lambda m: m.group().rstrip(".").replace(".", "-"),
        text,
    )
    text = re.sub(
        r"(?:[a-z]\.){2,} [a-z]",
        lambda m: m.group().replace(".", "-"),
        text,
    )
    text = re.sub(r"(?i)(?<=[A-Z])\.(?=[A-Z])", "-", text)

    text = handle_hyphenated_compounds(text)

    text = handle_acronyms(text)

    text = re.sub(r"\s{2,}", " ", text)

    return text
