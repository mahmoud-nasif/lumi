from lumi_app.emotion import Sentence, SentenceSplitter, parse_sentence, split_all


def test_basic_tags():
    assert split_all("[happy] Nice to see you. [sad] But I missed you!") == [
        Sentence("happy", "Nice to see you."), Sentence("sad", "But I missed you!")]


def test_missing_and_unknown_tags_fall_back_to_neutral():
    assert parse_sentence("Hello there.") == Sentence("neutral", "Hello there.")
    assert parse_sentence("[furious] Grr.") == Sentence("neutral", "Grr.")


def test_forgiving_tag_forms_and_aliases():
    assert parse_sentence("[ Happy ] Hi.").emotion == "happy"
    assert parse_sentence("[emotion: SAD] Oh.").emotion == "sad"
    assert parse_sentence("[surprise] Wow!").emotion == "surprised"


def test_tags_and_markdown_are_never_spoken():
    s = parse_sentence("[cool] That is **really** [wink] neat.")
    assert s.emotion == "cool"
    assert "[" not in s.text and "*" not in s.text
    assert s.text == "That is really neat."


def test_streaming_split_emits_first_sentence_early():
    sp = SentenceSplitter()
    assert sp.feed("[happy] Hel") == []
    assert sp.feed("lo there.") == []  # a full stop at the very end may be "3.5"
    out = sp.feed(" [sad] And")
    assert out == [Sentence("happy", "Hello there.")]
    assert sp.flush() == [Sentence("sad", "And")]


def test_tag_without_punctuation_starts_new_sentence():
    assert split_all("[happy] Hi [sad] oh no") == [Sentence("happy", "Hi"), Sentence("sad", "oh no")]


def test_numbers_and_abbreviations_do_not_split():
    out = split_all("[neutral] Pi is 3.14 roughly. Ich komme am 3. Mai, z.B. mit Dr. Lee. Gut?")
    assert [s.text for s in out] == ["Pi is 3.14 roughly.", "Ich komme am 3. Mai, z.B. mit Dr. Lee.", "Gut?"]


def test_german_and_question_marks():
    out = split_all("[happy] Hallo! [surprised] Wie geht es dir? [neutral] Mir geht's gut.")
    assert [(s.emotion, s.text) for s in out] == [
        ("happy", "Hallo!"), ("surprised", "Wie geht es dir?"), ("neutral", "Mir geht's gut.")]


def test_empty_and_tag_only_pieces_are_dropped():
    assert split_all("[happy]   ") == []
    assert split_all("") == []
