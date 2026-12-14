from provenant.cascade import decompose, filter_objections, interleave


def test_single_question_is_not_split():
    assert decompose("Who is the CEO of OpenAI now?") == ["Who is the CEO of OpenAI now?"]


def test_compound_request_splits_on_explicit_boundaries():
    parts = decompose("Who runs Acme? Was Beta sued in 2023? Did Gamma buy Delta?")
    assert parts == ["Who runs Acme?", "Was Beta sued in 2023?", "Did Gamma buy Delta?"]


def test_fragments_are_glued_back_and_capped():
    assert decompose("Is Acme sanctioned; ok") == ["Is Acme sanctioned; ok"]  # one real part: unsplit
    assert len(decompose("a b c? d e f? g h i? j k l? m n o?")) == 4


def test_interleave_keeps_every_part_represented():
    assert interleave([[1, 2, 3], ["a", "b"]]) == [1, "a", 2, "b", 3]


def test_objections_need_a_real_record_or_rule():
    assert filter_objections("wrong date [3]\nfeels off\nPOL-002 applies", {1, 2, 3}, {"POL-002"}) == [
        "wrong date [3]",
        "POL-002 applies",
    ]
