import pytest

from api.src.services.text_processing import text_processor
from api.src.services.text_processing.normalizer import normalize_text
from api.src.services.text_processing.text_processor import (
    get_sentence_info,
    process_text_chunk,
    smart_split,
)
from api.src.structures.schemas import NormalizationOptions


@pytest.mark.parametrize(
    "text,expected",
    [
        ('He said "Hello." Then left.', ['He said "Hello."', "Then left."]),
        (
            "He asked “Ready?” She nodded.",
            ["He asked “Ready?”", "She nodded."],
        ),
        ("First (done!) Next.", ["First (done!)", "Next."]),
        ('A "pause;-" Next.', ['A "pause;-"', "Next."]),
        ('A "pause;-." Next.', ['A "pause;-."', "Next."]),
        ("A “pause;-.” Next.", ["A “pause;-.”", "Next."]),
        ("First;- second.", ["First;-", "second."]),
        ("Value 1.5 is fine.", ["Value 1.5 is fine."]),
    ],
)
def test_sentence_boundaries_with_quotes_and_pauses(
    monkeypatch, text, expected
):
    monkeypatch.setattr(text_processor, "process_text_chunk", lambda text: [1])
    assert get_sentence_info(text) == [(part, [1], 1) for part in expected]


def test_state_expansion_retains_quoted_sentence_boundary(monkeypatch):
    text = (
        "Independent candidate Jordan Lane appeared in the roster as “I-Conn.” "
        "Two older records used different punctuation: “D–Mo.” and “R—Pa.”"
    )
    monkeypatch.setattr(text_processor, "process_text_chunk", lambda text: [1])
    normalized = normalize_text(text, NormalizationOptions())
    sentences = [part for part, _, _ in get_sentence_info(normalized)]
    assert sentences == [
        "Independent candidate Jordan Lane appeared in the roster as "
        '"Independent-Connecticut."',
        "Two older records used different punctuation:",
        '"Democrat- Missouri" and "Republican—Pennsylvania."',
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "name,normalized",
    [
        ("James A. Smith", "James [A](/ˈA/) Smith"),
        ("John A.B. Smith", "John [A](/ˈA/) [B](/bˈi/) Smith"),
    ],
)
async def test_smart_split_keeps_middle_initial_with_name_at_chunk_limit(
    monkeypatch,
    name,
    normalized,
):
    monkeypatch.setattr(text_processor.settings, "target_min_tokens", 3)
    monkeypatch.setattr(text_processor.settings, "target_max_tokens", 5)
    monkeypatch.setattr(
        text_processor,
        "process_text_chunk",
        lambda text: [1] * len(text.split()),
    )
    text = f"One more report. {name} signed."

    chunks = [chunk async for chunk, _, _ in smart_split(text)]

    assert chunks == ["One more report.", f"{normalized} signed."]


def test_process_text_chunk_basic():
    """Test basic text chunk processing."""
    text = "Hello world"
    tokens = process_text_chunk(text)
    assert isinstance(tokens, list)
    assert len(tokens) > 0


def test_process_text_chunk_empty():
    """Test processing empty text."""
    text = ""
    tokens = process_text_chunk(text)
    assert isinstance(tokens, list)
    assert len(tokens) == 0


def test_process_text_chunk_phonemes():
    """Test processing with skip_phonemize."""
    phonemes = "h @ l @U"  # Example phoneme sequence
    tokens = process_text_chunk(phonemes, skip_phonemize=True)
    assert isinstance(tokens, list)
    assert len(tokens) > 0


def test_get_sentence_info():
    """Test sentence splitting and info extraction."""
    text = "This is sentence one. This is sentence two! What about three?"
    results = get_sentence_info(text)

    assert len(results) == 3
    for sentence, tokens, count in results:
        assert isinstance(sentence, str)
        assert isinstance(tokens, list)
        assert isinstance(count, int)
        assert count == len(tokens)
        assert count > 0


@pytest.mark.asyncio
async def test_smart_split_short_text():
    """Test smart splitting with text under max tokens."""
    text = "This is a short test sentence."
    chunks = []
    async for chunk_text, chunk_tokens, _ in smart_split(text):
        chunks.append((chunk_text, chunk_tokens))

    assert len(chunks) == 1
    assert isinstance(chunks[0][0], str)
    assert isinstance(chunks[0][1], list)


@pytest.mark.asyncio
async def test_smart_custom_phenomes():
    """Test smart splitting with text under max tokens."""
    text = "This is a short test sentence. [Kokoro](/kˈOkəɹO/) has a feature called custom phenomes. This is made possible by [Misaki](/misˈɑki/), the custom phenomizer that [Kokoro](/kˈOkəɹO/) version 1.0 uses"
    chunks = []
    async for chunk_text, chunk_tokens, pause_duration in smart_split(text):
        chunks.append((chunk_text, chunk_tokens, pause_duration))

    # Text and custom pronunciation links survive across chunk boundaries.
    assert chunks
    assert all(pause is None for _, _, pause in chunks)
    assert (
        "This is a short test sentence. [Kokoro](/kˈOkəɹO/) has a feature called custom phenomes. This is made possible by [Misaki](/misˈɑki/), the custom phenomizer that [Kokoro](/kˈOkəɹO/) version one uses"
        in " ".join(text for text, _, _ in chunks)
    )
    assert all(tokens for _, tokens, _ in chunks)


@pytest.mark.asyncio
async def test_smart_split_only_phenomes():
    """Test input that is entirely made of phenome annotations."""
    text = "[Kokoro](/kˈOkəɹO/) [Misaki 1.2](/misˈɑki/) [Test](/tɛst/)"
    chunks = []
    async for chunk_text, chunk_tokens, pause_duration in smart_split(
        text, max_tokens=10
    ):
        chunks.append((chunk_text, chunk_tokens, pause_duration))

    assert len(chunks) == 1
    assert (
        "[Kokoro](/kˈOkəɹO/) [Misaki 1.2](/misˈɑki/) [Test](/tɛst/)"
        in chunks[0][0]
    )


@pytest.mark.asyncio
async def test_smart_split_long_text():
    """Test smart splitting with longer text."""
    # Create text that should split into multiple chunks
    text = ". ".join(
        ["This is test sentence number " + str(i) for i in range(20)]
    )

    chunks = []
    async for chunk_text, chunk_tokens, _ in smart_split(text):
        chunks.append((chunk_text, chunk_tokens))

    assert len(chunks) > 1
    for chunk_text, chunk_tokens in chunks:
        assert isinstance(chunk_text, str)
        assert isinstance(chunk_tokens, list)
        assert len(chunk_tokens) > 0


@pytest.mark.asyncio
async def test_smart_split_with_punctuation():
    """Test smart splitting handles punctuation correctly."""
    text = "First sentence! Second sentence? Third sentence; Fourth sentence: Fifth sentence."

    chunks = []
    async for chunk_text, chunk_tokens, _ in smart_split(text):
        chunks.append(chunk_text)

    # Verify punctuation is preserved
    assert all(any(p in chunk for p in "!?;:.") for chunk in chunks)


def test_process_text_chunk_chinese_phonemes():
    """Test processing with Chinese pinyin phonemes."""
    pinyin = "nǐ hǎo lì"  # Example pinyin sequence with tones
    tokens = process_text_chunk(pinyin, skip_phonemize=True, language="z")
    assert isinstance(tokens, list)
    assert len(tokens) > 0


def test_get_sentence_info_chinese():
    """Test Chinese sentence splitting and info extraction."""
    text = "这是一个句子。这是第二个句子！第三个问题？"
    results = get_sentence_info(text, lang_code="z")

    assert len(results) == 3
    for sentence, tokens, count in results:
        assert isinstance(sentence, str)
        assert isinstance(tokens, list)
        assert isinstance(count, int)
        assert count == len(tokens)
        assert count > 0


@pytest.mark.asyncio
async def test_smart_split_chinese_short():
    """Test Chinese smart splitting with short text."""
    text = "这是一句话。"
    chunks = []
    async for chunk_text, chunk_tokens, _ in smart_split(text, lang_code="z"):
        chunks.append((chunk_text, chunk_tokens))

    assert len(chunks) == 1
    assert isinstance(chunks[0][0], str)
    assert isinstance(chunks[0][1], list)


@pytest.mark.asyncio
async def test_smart_split_chinese_long():
    """Test Chinese smart splitting with longer text."""
    text = "。".join([f"测试句子 {i}" for i in range(20)])

    chunks = []
    async for chunk_text, chunk_tokens, _ in smart_split(text, lang_code="z"):
        chunks.append((chunk_text, chunk_tokens))

    assert len(chunks) > 1
    for chunk_text, chunk_tokens in chunks:
        assert isinstance(chunk_text, str)
        assert isinstance(chunk_tokens, list)
        assert len(chunk_tokens) > 0


@pytest.mark.asyncio
async def test_smart_split_chinese_punctuation():
    """Test Chinese smart splitting with punctuation preservation."""
    text = "第一句！第二问？第三句；第四句：第五句。"

    chunks = []
    async for chunk_text, _, _ in smart_split(text, lang_code="z"):
        chunks.append(chunk_text)

    # Verify Chinese punctuation is preserved
    assert all(any(p in chunk for p in "！？；：。") for chunk in chunks)


@pytest.mark.asyncio
async def test_smart_split_with_pause():
    """Test smart splitting with pause tags."""
    text = "Hello world [pause:2.5s] How are you?"

    chunks = []
    async for chunk_text, chunk_tokens, pause_duration in smart_split(text):
        chunks.append((chunk_text, chunk_tokens, pause_duration))

    # Should have 3 chunks: text, pause, text
    assert len(chunks) == 3

    # First chunk: text
    assert chunks[0][2] is None  # No pause
    assert "Hello world" in chunks[0][0]
    assert len(chunks[0][1]) > 0

    # Second chunk: pause
    assert chunks[1][2] == 2.5  # 2.5 second pause
    assert chunks[1][0] == ""  # Empty text
    assert len(chunks[1][1]) == 0  # No tokens

    # Third chunk: text
    assert chunks[2][2] is None  # No pause
    assert "How are you?" in chunks[2][0]
    assert len(chunks[2][1]) > 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "text,expected",
    [
        (
            'She said "Go", then left.',
            ["She said", 0.3, '"Go",', 0.3, "then left."],
        ),
        (
            "He said, \"She told me 'don't go' yesterday.\" Then left.",
            [
                "He said,",
                0.3,
                '"She told me',
                0.3,
                "'don't go'",
                0.3,
                'yesterday."',
                0.3,
                "Then left.",
            ],
        ),
        ("“‘Go!’”", [0.3, "“‘Go!’”", 0.3]),
        ("“ ‘Go’ ”", [0.3, "“ ‘Go’ ”", 0.3]),
        ('“Go”"Stop"', [0.3, "“Go”", 0.3, '"Stop"', 0.3]),
        ('“Go,” "Stop"', [0.3, "“Go,”", 0.3, '"Stop"', 0.3]),
        (
            "The dogs' owner can’t speak. An unmatched “quote remains.",
            ["The dogs' owner can’t speak. An unmatched “quote remains."],
        ),
        (
            'She said [pause:0.4s]"[A\'s](/ˈAz/)".',
            ["She said", 0.4, 0.3, '"[A\'s](/ˈAz/)".', 0.3],
        ),
    ],
)
async def test_smart_split_with_quote_pauses(monkeypatch, text, expected):
    monkeypatch.setattr(text_processor, "process_text_chunk", lambda text: [1])

    chunks = [
        chunk if pause is None else pause
        async for chunk, _, pause in smart_split(
            text, normalization_options=NormalizationOptions(normalize=False)
        )
    ]

    assert chunks == expected


@pytest.mark.asyncio
async def test_smart_split_removes_html_before_quote_pauses(monkeypatch):
    monkeypatch.setattr(text_processor, "process_text_chunk", lambda text: [1])
    text = '<p class="article"\n data-label="a > b">Hello world.</p>'
    chunks = [(chunk, pause) async for chunk, _, pause in smart_split(text)]
    assert chunks == [("Hello world.", None)]


@pytest.mark.asyncio
async def test_smart_split_with_two_pause():
    """Test smart splitting with two pause tags."""
    text = "[pause:0.5s][pause:1.67s]0.5"

    chunks = []
    async for chunk_text, chunk_tokens, pause_duration in smart_split(text):
        chunks.append((chunk_text, chunk_tokens, pause_duration))

    # Should have 3 chunks: pause, pause, text
    assert len(chunks) == 3

    # First chunk: pause
    assert chunks[0][2] == 0.5  # 0.5 second pause
    assert chunks[0][0] == ""  # Empty text
    assert len(chunks[0][1]) == 0

    # Second chunk: pause
    assert chunks[1][2] == 1.67  # 1.67 second pause
    assert chunks[1][0] == ""  # Empty text
    assert len(chunks[1][1]) == 0  # No tokens

    # Third chunk: text
    assert chunks[2][2] is None  # No pause
    assert "zero point five" in chunks[2][0]
    assert len(chunks[2][1]) > 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "text,expected",
    [
        # An explicit pause marker must be separated from the link.
        (
            "straight A’s;- said that NVIDIA’s first chip.",
            "straight [A's](/ˈAz/) ;- said that [NVIDIA’s](/ɛnvˈɪdiəz/) first chip.",
        ),
        (
            "straight A’s, said that NVIDIA’s first chip.",
            "straight [A's](/ˈAz/), said that [NVIDIA’s](/ɛnvˈɪdiəz/) first chip.",
        ),
        # A single punctuation mark followed by a space stays attached
        (
            "He met the FBI. Then he left.",
            "He met the [FBI](/ˌɛfbˌiˈI/). Then he left.",
        ),
        # Sentence-final punctuation stays attached
        ("He met the FBI.", "He met the [FBI](/ˌɛfbˌiˈI/)."),
    ],
)
async def test_smart_split_separates_links_from_glued_punctuation(
    text, expected
):
    chunks = [chunk async for chunk, _, _ in smart_split(text)]
    assert chunks == [expected]
