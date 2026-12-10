"""Tests for text normalization service"""

import pytest

from api.src.services.text_processing.normalizer import (
    handle_date_ranges,
    handle_html_tags_and_content,
    handle_month_abbreviations,
    handle_number_abbreviations,
    handle_pronunciations,
    handle_scores,
    handle_slashes,
    handle_state_abbreviations,
    normalize_text,
)
from api.src.structures.schemas import NormalizationOptions


@pytest.mark.parametrize(
    "abbreviation,state",
    [
        ("Ala.", "Alabama"),
        ("Ariz.", "Arizona"),
        ("Ark.", "Arkansas"),
        ("Calif.", "California"),
        ("Colo.", "Colorado"),
        ("Conn.", "Connecticut"),
        ("Del.", "Delaware"),
        ("Fla.", "Florida"),
        ("Ga.", "Georgia"),
        ("Ill.", "Illinois"),
        ("Ind.", "Indiana"),
        ("Kan.", "Kansas"),
        ("Ky.", "Kentucky"),
        ("La.", "Louisiana"),
        ("Md.", "Maryland"),
        ("Mass.", "Massachusetts"),
        ("Mich.", "Michigan"),
        ("Minn.", "Minnesota"),
        ("Miss.", "Mississippi"),
        ("Mo.", "Missouri"),
        ("Mont.", "Montana"),
        ("Neb.", "Nebraska"),
        ("Nev.", "Nevada"),
        ("N.H.", "New Hampshire"),
        ("N.J.", "New Jersey"),
        ("N.M.", "New Mexico"),
        ("N.Y.", "New York"),
        ("N.C.", "North Carolina"),
        ("N.D.", "North Dakota"),
        ("Okla.", "Oklahoma"),
        ("Ore.", "Oregon"),
        ("Pa.", "Pennsylvania"),
        ("R.I.", "Rhode Island"),
        ("S.C.", "South Carolina"),
        ("S.D.", "South Dakota"),
        ("Tenn.", "Tennessee"),
        ("Vt.", "Vermont"),
        ("Va.", "Virginia"),
        ("Wash.", "Washington"),
        ("W.Va.", "West Virginia"),
        ("Wis.", "Wisconsin"),
        ("Wyo.", "Wyoming"),
    ],
)
def test_normalize_text_ap_state_abbreviations(abbreviation, state):
    assert (
        normalize_text(
            f"From Example City, {abbreviation} today", NormalizationOptions()
        )
        == f"From Example City, {state} today"
    )


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Va., W.Va.", "Virginia, West Virginia."),
        ('(N.Y.) and "Mass."', '(New York) and "Mass."'),
        ("R-N.C.", "Republican-North Carolina."),
        ("Ark.ansas xMass. Mass.media", "Ark.ansas xMass. Mass.media"),
        ("AL OR IN ME", "AL OR IN ME"),
        (
            "Alaska Hawaii Idaho Iowa Maine Ohio Texas Utah",
            "Alaska Hawaii Idaho Iowa Maine Ohio Texas Utah",
        ),
    ],
)
def test_ap_state_abbreviation_boundaries(text, expected):
    assert handle_state_abbreviations(text) == expected


@pytest.mark.parametrize(
    "abbreviation",
    [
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
    ],
)
def test_ambiguous_states_require_context(abbreviation):
    text = f"In {abbreviation} today"
    assert handle_state_abbreviations(text) == text
    assert normalize_text(text, NormalizationOptions()) == text


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Dover, Del.", "Dover, Delaware."),
        ("St. Louis, Mo., today", "St. Louis, Missouri, today"),
        ("LITTLE ROCK, Ark. — News", "LITTLE ROCK, Arkansas — News"),
        ("Wilkes-Barre, Pa.", "Wilkes-Barre, Pennsylvania."),
        ("D-Ind.", "Democrat-Indiana."),
        ("(R-Mass.)", "(Republican-Massachusetts.)"),
        ("I–Conn.", "Independent–Connecticut."),
        ("R — Pa.", "Republican — Pennsylvania."),
        ("Calif. and Tenn.", "California and Tennessee."),
        ("Del. Smith met Miss. Jones.", "Del. Smith met Miss. Jones."),
        ("They attended Mass.", "They attended Mass."),
        ("He felt Ill.", "He felt Ill."),
        ("Ask Pa.", "Ask Pa."),
        ("A 6 Mo. term", "A 6 Mo. term"),
        ("Ind. candidate", "Ind. candidate"),
        ("city, Mass.", "city, Mass."),
        ("Hello,\nMass.", "Hello,\nMass."),
        ("WORD-Ind.", "WORD-Ind."),
        ("D-Ind", "D-Ind"),
        ("D-ind.", "D-ind."),
        ("Dover, del.", "Dover, del."),
        ("Smith, MD or M.D.; LA", "Smith, MD or M.D.; LA"),
        (
            "Dover, Del.; Del. Smith; D-Ind.; Ind. candidate",
            "Dover, Delaware; Del. Smith; Democrat-Indiana; Ind. candidate",
        ),
    ],
)
def test_state_abbreviation_context(text, expected):
    assert handle_state_abbreviations(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("D-Ind. spoke.", "Democrat Indiana spoke."),
        ("Del. Smith attended Mass.", "Del. Smith attended Mass."),
        ("Dover, Del., today", "Dover, Delaware, today"),
    ],
)
def test_normalize_text_state_context(text, expected):
    assert normalize_text(text, NormalizationOptions()) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("D-Ind.", "Democrat-Indiana."),
        ("R-Mass.", "Republican-Massachusetts."),
        ("I-Conn.", "Independent-Connecticut."),
        ("D–Mo.", "Democrat–Missouri."),
        ("R—Pa.", "Republican—Pennsylvania."),
        ("D - N.Y.", "Democrat - New York."),
        ("D-California", "Democrat-California"),
        ("R-Texas", "Republican-Texas"),
        ("I-Maine", "Independent-Maine"),
        (
            "D-Ind. and R-Mass.",
            "Democrat-Indiana and Republican-Massachusetts.",
        ),
        ("D-Day and R-rated", "D-Day and R-rated"),
        ("WORD-Indiana", "WORD-Indiana"),
        ("D-Indianapolis", "D-Indianapolis"),
        ("d-Indiana", "d-Indiana"),
    ],
)
def test_political_affiliation_parties(text, expected):
    assert handle_state_abbreviations(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("R-Mass. spoke.", "Republican-Massachusetts spoke."),
        ("I-Conn. spoke.", "Independent-Connecticut spoke."),
        ("R—Pa. spoke.", "Republican—Pennsylvania spoke."),
    ],
)
def test_normalize_text_political_affiliation_parties(text, expected):
    assert normalize_text(text, NormalizationOptions()) == expected


def test_normalize_text_ap_states_with_other_abbreviations():
    assert normalize_text(
        "Dr. Jones visited Albany, N.Y., and Richmond, Va., in Jan.",
        NormalizationOptions(),
    ) == (
        "Doctor Jones visited Albany, New York, and Richmond, Virginia, "
        "in January"
    )


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Calif.", "California."),
        ("Calif., today", "California, today"),
        ("Calif.;- today", "California;- today"),
        ('"N.Y."', '"New York."'),
        ("Mass., today", "Mass., today"),
        ("California today", "California today"),
    ],
)
def test_expanded_state_punctuation(text, expected):
    assert handle_state_abbreviations(text) == expected


@pytest.mark.parametrize("enabled", [True, False])
def test_state_punctuation_with_pacing_option(enabled):
    options = NormalizationOptions(punctuation_pacing_normalization=enabled)
    assert normalize_text("Dover, Del., today", options) == (
        "Dover, Delaware, today"
    )


@pytest.mark.parametrize(
    "text,expected",
    [
        ("In Calif. Next report.", "In California. Next report."),
        ("He said “N.Y.” Two left.", "He said “New York.” Two left."),
        ("He said “N.Y.” and left.", "He said “New York” and left."),
        ("In N.Y.\nNext report.", "In New York.\nNext report."),
        ("In N.Y.. Next report.", "In New York. Next report."),
        ("In N.Y.? Yes.", "In New York? Yes."),
        ("In N.Y., Next Avenue.", "In New York, Next Avenue."),
    ],
)
def test_state_abbreviation_sentence_endings(text, expected):
    assert handle_state_abbreviations(text) == expected


def test_url_protocols():
    """Test URL protocol handling"""
    assert (
        normalize_text(
            "Check out https://example.com",
            normalization_options=NormalizationOptions(),
        )
        == "Check out https example dot com"
    )
    assert (
        normalize_text(
            "Visit http://site.com",
            normalization_options=NormalizationOptions(),
        )
        == "Visit http site dot com"
    )
    assert (
        normalize_text(
            "Go to https://test.org/path",
            normalization_options=NormalizationOptions(),
        )
        == "Go to https test dot org slash path"
    )


def test_url_www():
    """Test www prefix handling"""
    assert (
        normalize_text(
            "Go to www.example.com",
            normalization_options=NormalizationOptions(),
        )
        == "Go to www example dot com"
    )
    assert (
        normalize_text(
            "Visit www.test.org/docs",
            normalization_options=NormalizationOptions(),
        )
        == "Visit www test dot org slash docs"
    )
    assert (
        normalize_text(
            "Check www.site.com?q=test",
            normalization_options=NormalizationOptions(),
        )
        == "Check www site dot com question-mark q equals test"
    )


def test_url_localhost():
    """Test localhost URL handling"""
    assert (
        normalize_text(
            "Running on localhost:7860",
            normalization_options=NormalizationOptions(),
        )
        == "Running on localhost colon seventy-eight sixty"
    )
    assert (
        normalize_text(
            "Server at localhost:8080/api",
            normalization_options=NormalizationOptions(),
        )
        == "Server at localhost colon eighty eighty slash api"
    )
    assert (
        normalize_text(
            "Test localhost:3000/test?v=1",
            normalization_options=NormalizationOptions(),
        )
        == "Test localhost colon three thousand slash test question-mark v equals one"
    )


def test_url_ip_addresses():
    """Test IP address URL handling"""
    assert (
        normalize_text(
            "Access 0.0.0.0:9090/test",
            normalization_options=NormalizationOptions(),
        )
        == "Access zero dot zero dot zero dot zero colon ninety ninety slash test"
    )
    assert (
        normalize_text(
            "API at 192.168.1.1:8000",
            normalization_options=NormalizationOptions(),
        )
        == "[API](/ˌApˌiˈI/) at one hundred and ninety-two dot one hundred and sixty-eight dot one dot one colon eight thousand"
    )
    assert (
        normalize_text(
            "Server 127.0.0.1", normalization_options=NormalizationOptions()
        )
        == "Server one hundred and twenty-seven dot zero dot zero dot one"
    )


def test_url_raw_domains():
    """Test raw domain handling"""
    assert (
        normalize_text(
            "Visit google.com/search",
            normalization_options=NormalizationOptions(),
        )
        == "Visit google dot com slash search"
    )
    assert (
        normalize_text(
            "Go to example.com/path?q=test",
            normalization_options=NormalizationOptions(),
        )
        == "Go to example dot com slash path question-mark q equals test"
    )
    assert (
        normalize_text(
            "Check docs.test.com", normalization_options=NormalizationOptions()
        )
        == "Check docs dot test dot com"
    )


def test_url_email_addresses():
    """Test email address handling"""
    assert (
        normalize_text(
            "Email me at user@example.com",
            normalization_options=NormalizationOptions(),
        )
        == "Email me at user at example dot com"
    )
    assert (
        normalize_text(
            "Contact admin@test.org",
            normalization_options=NormalizationOptions(),
        )
        == "Contact admin at test dot org"
    )
    assert (
        normalize_text(
            "Send to test.user@site.com",
            normalization_options=NormalizationOptions(),
        )
        == "Send to test dot user at site dot com"
    )


def test_money():
    """Test that money text is normalized correctly"""
    assert (
        normalize_text(
            "He lost $5.3 thousand.",
            normalization_options=NormalizationOptions(),
        )
        == "He lost five point three thousand dollars."
    )

    assert (
        normalize_text(
            "He went gambling and lost about $25.05k.",
            normalization_options=NormalizationOptions(),
        )
        == "He went gambling and lost about twenty-five point zero five thousand dollars."
    )

    assert (
        normalize_text(
            "To put it weirdly -$6.9 million",
            normalization_options=NormalizationOptions(),
        )
        == "To put it weirdly minus six point nine million dollars"
    )

    assert (
        normalize_text(
            "It costs $50.3.", normalization_options=NormalizationOptions()
        )
        == "It costs fifty dollars and thirty cents."
    )

    assert (
        normalize_text(
            "The plant cost $200,000.8.",
            normalization_options=NormalizationOptions(),
        )
        == "The plant cost two hundred thousand dollars and eighty cents."
    )

    assert (
        normalize_text(
            "Your shopping spree cost $674.03!",
            normalization_options=NormalizationOptions(),
        )
        == "Your shopping spree cost six hundred and seventy-four dollars and three cents!"
    )

    assert (
        normalize_text(
            "€30.2 is in euros", normalization_options=NormalizationOptions()
        )
        == "thirty euros and twenty cents is in euros"
    )


def test_time():
    """Test time normalization"""

    assert (
        normalize_text(
            "Your flight leaves at 10:35 pm",
            normalization_options=NormalizationOptions(),
        )
        == "Your flight leaves at ten thirty-five pm"
    )

    assert (
        normalize_text(
            "He departed for london around 5:03 am.",
            normalization_options=NormalizationOptions(),
        )
        == "He departed for london around five oh three am."
    )

    assert (
        normalize_text(
            "Only the 13:42 and 15:12 slots are available.",
            normalization_options=NormalizationOptions(),
        )
        == "Only the thirteen forty-two and fifteen twelve slots are available."
    )

    assert (
        normalize_text(
            "It is currently 1:00 pm",
            normalization_options=NormalizationOptions(),
        )
        == "It is currently one pm"
    )

    assert (
        normalize_text(
            "It is currently 3:00",
            normalization_options=NormalizationOptions(),
        )
        == "It is currently three o'clock"
    )

    assert (
        normalize_text(
            "12:00 am is midnight",
            normalization_options=NormalizationOptions(),
        )
        == "twelve am is midnight"
    )


def test_handle_pronunciations_replaces_known_entry():
    text = "We went to Scituate."

    result = handle_pronunciations(text)

    assert result == "We went to [Scituate](/'sɪtʃ u ət/)\n."


def test_handle_pronunciations_prefers_custom_dictionary_over_default():
    text = "Fenway is famous."

    result = handle_pronunciations(text, {"Fenway": "/custom/"})

    assert result == "[Fenway](/custom/)\n is famous."


def test_handle_pronunciations_leaves_unknown_text_unchanged():
    text = "This place is not in the dictionary."

    result = handle_pronunciations(text)

    assert result == text


def test_handle_pronunciations_handles_empty_ipa_value():
    text = "Boston is here."

    result = handle_pronunciations(text, {"Boston": ""})

    assert result == "Boston is here."


def test_handle_html_tags_and_content_removes_tags_only():
    text = "<p>Hello <strong>world</strong></p>"

    result = handle_html_tags_and_content(text)

    assert result == "Hello world"


def test_handle_html_tags_and_content_preserves_plain_text():
    text = "Plain text with no markup."

    result = handle_html_tags_and_content(text)

    assert result == text


def test_html_tags_with_multiline_and_quoted_attributes():
    text = '<a\n href="https://example.com?a=1>0">Read</a>'
    assert handle_html_tags_and_content(text) == "Read"
    assert normalize_text(text, NormalizationOptions()) == "Read"


@pytest.mark.parametrize("enabled", [True, False])
def test_normalize_text_preserves_commas(enabled):
    options = NormalizationOptions(punctuation_pacing_normalization=enabled)
    text = 'Breakfast, music, and games. "Come early," she said.'
    assert normalize_text(text, options) == text


@pytest.mark.parametrize(
    "text,expected",
    [
        ("James A. Smith signed.", "James [A](/ˈA/) Smith signed."),
        (
            "James A. B. Smith signed.",
            "James [A](/ˈA/) [B](/bˈi/) Smith signed.",
        ),
        (
            "John A.B. Smith signed.",
            "John [A](/ˈA/) [B](/bˈi/) Smith signed.",
        ),
        (
            "John A. B.C. Smith signed.",
            "John [A](/ˈA/) [B](/bˈi/) [C](/sˈi/) Smith signed.",
        ),
        ("The U.S. Capitol opened.", "The U-S Capitol opened."),
        ("María J. O’Neill spoke.", "María [J](/ʤˈA/) O'Neill spoke."),
        (
            "The answer is A. Smith disagreed.",
            "The answer is A. Smith disagreed.",
        ),
        (
            "She chose Option A. Smith disagreed.",
            "She chose Option A. Smith disagreed.",
        ),
    ],
)
def test_normalize_text_middle_initials(text, expected):
    assert normalize_text(text, NormalizationOptions()) == expected


def test_handle_slashes_replaces_all_slashes():
    text = "One/two/three/four"

    result = handle_slashes(text)

    assert result == "One / two / three / four"


def test_handle_month_abbreviations_expands_all_supported_months():
    text = "Jan. 1, Feb. 2, Mar. 3, Apr. 4, May. 5, Jun. 6, Jul. 7, Aug. 8, Sep. 9, Oct. 10, Nov. 11, Dec. 12"

    result = handle_month_abbreviations(text)

    assert result == (
        "January 1, February 2, March 3, April 4, May 5, June 6, July 7, "
        "August 8, September 9, October 10, November 11, December 12"
    )


def test_handle_month_abbreviations_leaves_non_supported_text_unchanged():
    text = "Jan 1 and Sept. 2 should stay mostly the same."

    result = handle_month_abbreviations(text)

    assert result == text


def test_handle_date_ranges_replaces_date_ranges_with_to():
    text = "The event is scheduled for Jan. 23-25, 2025."

    result = handle_date_ranges(text)

    assert result == "The event is scheduled for January 23 to 25, 2025."

    text = "The event is scheduled for June 23-25, 2025."

    result = handle_date_ranges(text)

    assert result == "The event is scheduled for June 23 to 25, 2025."


def test_handle_scores_replaces_scores_with_words():
    text = "The final score was 3-2 in favor of the home team."

    result = handle_scores(text)

    assert (
        result == "The final score was three - two in favor of the home team."
    )


def test_handle_number_abbreviations_replaces_no_with_number():
    text = "The winner is No. 1 in the competition."
    result = handle_number_abbreviations(text)
    assert result == "The winner is Number one in the competition."


def test_number():
    """Test number normalization"""

    assert (
        normalize_text(
            "I bought 1035 cans of soda",
            normalization_options=NormalizationOptions(),
        )
        == "I bought one thousand and thirty-five cans of soda"
    )

    assert (
        normalize_text(
            "The bus has a maximum capacity of 62 people",
            normalization_options=NormalizationOptions(),
        )
        == "The bus has a maximum capacity of sixty-two people"
    )

    assert (
        normalize_text(
            "There are 1300 products left in stock",
            normalization_options=NormalizationOptions(),
        )
        == "There are one thousand three hundred products left in stock"
    )

    assert (
        normalize_text(
            "The population is 7,890,000 people.",
            normalization_options=NormalizationOptions(),
        )
        == "The population is seven million eight hundred and ninety thousand people."
    )

    assert (
        normalize_text(
            "He looked around but only found 1.6k of the 10k bricks",
            normalization_options=NormalizationOptions(),
        )
        == "He looked around but only found one point six thousand of the ten thousand bricks"
    )

    assert (
        normalize_text(
            "The book has 342 pages.",
            normalization_options=NormalizationOptions(),
        )
        == "The book has three hundred and forty-two pages."
    )

    assert (
        normalize_text(
            "He made -50 sales today.",
            normalization_options=NormalizationOptions(),
        )
        == "He made minus fifty sales today."
    )

    assert (
        normalize_text(
            "56.789 to the power of 1.35 million",
            normalization_options=NormalizationOptions(),
        )
        == "fifty-six point seven eight nine to the power of one point three five million"
    )


def test_non_url_text():
    """Test that non-URL text is unaffected"""
    assert (
        normalize_text(
            "This is not.a.url text",
            normalization_options=NormalizationOptions(),
        )
        == "This is not-a-url text"
    )
    assert (
        normalize_text(
            "Hello, how are you today?",
            normalization_options=NormalizationOptions(),
        )
        == "Hello, how are you today?"
    )
    assert (
        normalize_text(
            "It costs $50.", normalization_options=NormalizationOptions()
        )
        == "It costs fifty dollars."
    )


def test_remaining_symbol():
    """Test that remaining symbols are replaced"""
    assert (
        normalize_text(
            "I love buying products @ good store here & @ other store",
            normalization_options=NormalizationOptions(),
        )
        == "I love buying products at good store here and at other store"
    )


from api.src.services.text_processing.normalizer import handle_acronyms


@pytest.mark.parametrize(
    "text,expected",
    [
        ("FBI agents", "[FBI](/ˌɛfbˌiˈI/) agents"),
        ("The NBA finals", "The [NBA](/ˌɛnbˌiˈA/) finals"),
        ("NASA launched", "NASA launched"),
    ],
)
def test_handle_acronyms_spells_with_phonemes(text, expected):
    assert handle_acronyms(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("The APIs", "The [APIs](/ˌApˌiˈIz/)"),
        ("CEOs met", "[CEOs](/sˌiˌiˈOz/) met"),
        ("CD'S", "[CD'S](/sˌidˈiz/)"),
        ("the IRS's ruling", "the [IRS's](/ˌIˌɑɹˈɛsᵻz/) ruling"),
        ("NASA's launch", "NASA's launch"),
    ],
)
def test_handle_acronyms_plurals_and_possessives(text, expected):
    assert handle_acronyms(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("World War II ended", "World War two ended"),
        ("Super Bowl LVIII", "Super Bowl fifty-eight"),
        ("Henry VIII married", "Henry the eighth married"),
        ("Pope John Paul II", "Pope John Paul the second"),
        ("an IV drip", "an [IV](/ˌIvˈi/) drip"),
        ("The IV bag", "The [IV](/ˌIvˈi/) bag"),
        ("the CD player", "the [CD](/sˌidˈi/) player"),
    ],
)
def test_handle_acronyms_roman_numerals(text, expected):
    assert handle_acronyms(text) == expected


def test_normalize_text_acronym_plural():
    result = normalize_text("The APIs and FBI agents", NormalizationOptions())
    assert "[APIs](/ˌApˌiˈIz/)" in result
    assert "[FBI](/ˌɛfbˌiˈI/)" in result


@pytest.mark.parametrize(
    "text,expected",
    [
        ("NVIDIA's stock", "[NVIDIA's](/ɛnvˈɪdiəz/)\n stock"),
        ("Nvidia’s chips", "[Nvidia’s](/ɛnvˈɪdiəz/)\n chips"),
        ("Lenox's mayor", "[Lenox's](/'lɛnɪksᵻz/)\n mayor"),
        ("Natick's schools", "[Natick's](/'neɪtɪks/)\n schools"),
        ("the Celtics' coach", "the [Celtics'](/s'ɛltɪks/)\n coach"),
        ("visit 'Lenox' soon", "visit '[Lenox](/'lɛnɪks/)\n' soon"),
        ("NVIDIA chips", "[NVIDIA](/ɛnvˈɪdiə/)\n chips"),
    ],
)
def test_handle_pronunciations_keeps_possessive_attached(text, expected):
    assert handle_pronunciations(text) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Gen Z’s habits", "Gen [Z'S](/zˈiz/) habits"),
        ("Gen Y’ers say", "Gen [Y'ers](/wˈIəɹz/) say"),
        ("Gen Xers vote", "Gen [Xers](/ˈɛksəɹz/) vote"),
        ("Gen X'ers vote", "Gen [X'ers](/ˈɛksəɹz/) vote"),
        ("straight A's", "straight [A's](/ˈAz/)"),
        ("Gen Z is here", "Gen Z is here"),
        ("Hers was red", "Hers was red"),
        ("I'm sure", "I'm sure"),
    ],
)
def test_normalize_text_single_letter_suffixes(text, expected):
    assert normalize_text(text, NormalizationOptions()) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("built in 1605", "built in sixteen oh five"),
        ("passed in 2013", "passed in two thousand thirteen"),
        ("by 1900", "by nineteen hundred"),
        ("in 1984", "in nineteen eighty-four"),
        ("in 2025", "in twenty twenty-five"),
    ],
)
def test_years(text, expected):
    assert normalize_text(text, NormalizationOptions()) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        (
            "It costs $2,600 a month.",
            "It costs two thousand six hundred dollars a month.",
        ),
        (
            "It costs $1,250,000.",
            "It costs one million two hundred and fifty thousand dollars.",
        ),
    ],
)
def test_large_numbers_have_no_pause(text, expected):
    assert normalize_text(text, NormalizationOptions()) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        (
            "Tune in to Kiss 108 tonight.",
            "Tune in to Kiss one oh eight tonight.",
        ),
        ("Listen to Magic 106.7.", "Listen to Magic one oh six point seven."),
        ("Try 101.7 FM.", "Try one oh one point seven [FM](/ˌɛfˈɛm/)."),
        ("Try 98.5 FM.", "Try ninety-eight point five [FM](/ˌɛfˈɛm/)."),
        ("Room 108 is free.", "Room one hundred and eight is free."),
    ],
)
def test_radio_stations(text, expected):
    assert normalize_text(text, NormalizationOptions()) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        (
            "Call (617) 798-0874 now.",
            "Call six one seven, seven nine eight, oh eight seven four now.",
        ),
        (
            "Call 617-798-0874.",
            "Call six one seven, seven nine eight, oh eight seven four.",
        ),
        (
            "Call +1 617 798 0874.",
            "Call one, six one seven, seven nine eight, oh eight seven four.",
        ),
    ],
)
def test_phone_numbers(text, expected):
    assert normalize_text(text, NormalizationOptions()) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("The vote is on November 5.", "The vote is on November fifth."),
        ("DECEMBER 4", "December fourth"),
        ("FRIDAY DECEMBER 4", "Friday December fourth"),
        ("DECEMBER 4-6", "December fourth to sixth"),
        ("On 4 DECEMBER we met.", "On the fourth of December we met."),
        (
            "Nov. 1 and March 22, 2025",
            "November first and March twenty-second, twenty twenty-five",
        ),
        ("Jan. 23-25", "January twenty-third to twenty-fifth"),
        ("the 5th of November", "the fifth of November"),
        ("On 3 May we met.", "On the third of May we met."),
        ("In May 2025 it rained.", "In May twenty twenty-five it rained."),
        ("May 5:30 pm", "May five thirty pm"),
        ("March 3 to 40 people", "March third to forty people"),
    ],
)
def test_date_ordinals(text, expected):
    assert normalize_text(text, NormalizationOptions()) == expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("a.m.", "[AM](/ˌAˈɛm/)."),
        ("p.m.", "[PM](/pˌiˈɛm/)."),
        ("At 9:00 a.m. today", "At nine [AM](/ˌAˈɛm/) today"),
        ("At 5:30 p.m. today", "At five thirty [PM](/pˌiˈɛm/) today"),
        ("At 9a.m. today", "At nine [AM](/ˌAˈɛm/) today"),
        ("At 5:30P.M. today", "At five thirty [PM](/pˌiˈɛm/) today"),
        ("At 9 A.M.", "At nine [AM](/ˌAˈɛm/)."),
        ("At 5 p.m. We leave.", "At five [PM](/pˌiˈɛm/). We leave."),
        ("At 5 p.m., go.", "At five [PM](/pˌiˈɛm/), go."),
        ('At "5 p.m."', 'At "five [PM](/pˌiˈɛm/)."'),
        (
            "At 9:00:05 a.m. today",
            "At nine and five seconds [AM](/ˌAˈɛm/) today",
        ),
        ("I am ready", "I am ready"),
    ],
)
def test_dotted_time_abbreviations(text, expected):
    assert normalize_text(text, NormalizationOptions()) == expected


def test_date_ordinals_can_be_disabled():
    options = NormalizationOptions(date_ordinal_normalization=False)
    assert normalize_text("November 5", options) == "November five"
    assert normalize_text("DECEMBER 4", options) == "December four"


@pytest.mark.parametrize(
    "text,expected",
    [
        (
            "a distinctive-yet-easily remembered logo",
            "a distinctive yet easily remembered logo",
        ),
        ("high self-esteem", "high self esteem"),
        ("re-enter the room", "re-enter the room"),
        ("a co-op and an x-ray", "a co-op and an x-ray"),
        ("a well-known follow-up", "a well-known follow-up"),
        ("state-of-the-art", "state-of-the-art"),
        ("28 people", "twenty-eight people"),
    ],
)
def test_hyphenated_compounds(text, expected):
    assert normalize_text(text, NormalizationOptions()) == expected


def test_handle_pronunciations_tallied():
    assert (
        handle_pronunciations("Votes were tallied.")
        == "Votes were [tallied](/tælid/)\n."
    )
    assert (
        handle_pronunciations("Tallied votes") == "[Tallied](/tælid/)\n votes"
    )


@pytest.mark.parametrize(
    "text,expected",
    [
        ("U.S. District Attorney", "U-S District Attorney"),
        (
            "The U.K. government and U.S. officials met.",
            "The U-K government and U-S officials met.",
        ),
        ("She moved to the U.S.", "She moved to the U-S."),
        ("The U.S., Canada, and Mexico", "The U-S., Canada, and Mexico"),
    ],
)
def test_dotted_initialisms_do_not_pause_before_following_words(
    text, expected
):
    assert normalize_text(text, NormalizationOptions()) == expected
