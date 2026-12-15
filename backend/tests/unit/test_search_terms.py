"""Terms of the lexical index (specs/023-semantic-search research R4)."""

from graphora.search.terms import STOP_WORDS, piece_terms, query_terms, split_identifier, stem, tokens


def test_split_identifier_camel_acronym_digits():
    assert split_identifier("getHTTPResponse2") == ["get", "http", "response", "2"]


def test_split_identifier_keeps_words_with_non_ascii_letters_whole():
    assert split_identifier("hasła") == ["hasła"]
    assert split_identifier("sprawdzanyHasła") == ["sprawdzany", "hasła"]
    assert split_identifier("Łódź") == ["łódź"]
    assert split_identifier("проверяется") == ["проверяется"]


def test_split_identifier_separators():
    assert split_identifier("hash_password") == ["hash", "password"]
    assert split_identifier("kebab-case-name") == ["kebab", "case", "name"]
    assert split_identifier("app.auth.tokens") == ["app", "auth", "tokens"]
    assert split_identifier("app/auth/tokens.py") == ["app", "auth", "tokens", "py"]
    assert split_identifier("TokenValidator") == ["token", "validator"]


def test_tokens_keep_parts_and_whole_identifier_and_drop_keywords():
    found = tokens("def hash_password(raw):")
    assert "hash" in found and "password" in found and "raw" in found
    assert "hash_password" in found
    assert "def" not in found


def test_tokens_keep_words_of_other_languages():
    found = tokens("Gdzie hashowane są hasła?")
    assert "hasła" in found and "hashowane" in found
    assert "токен" in tokens("где проверяется токен")


def test_tokens_stem_plain_english_suffixes():
    assert tokens("passwords hashed sending retries emails class_names") == [
        "password", "hash", "send", "retry", "email", "class", "name", "class_names"
    ]
    assert stem("retried") == "retry"
    assert stem("process") == "process"
    assert stem("is") == "is"


def test_stop_words_hold_language_keywords():
    for word in ("def", "class", "import", "from", "return", "const", "let", "var", "public", "private", "static",
                 "using", "namespace", "function", "self", "this", "new", "true", "false", "none", "null"):
        assert word in STOP_WORDS


def test_piece_terms_weights_name_and_path_three_times():
    text = piece_terms("TokenValidator.validate", "app/auth/tokens.py", ["check the token"])
    counts = dict(pair.split(":") for pair in text.split())
    assert list(counts) == sorted(counts)
    assert counts["validator"] == "3"
    assert counts["validate"] == "3"
    assert counts["auth"] == "3"
    assert counts["tokenvalidator"] == "3"
    assert counts["token"] == "7"  # 3 from the name, 3 from the path (tokens), 1 from the body
    assert counts["check"] == "1"


def test_query_terms_unique_sorted():
    assert query_terms("Where are passwords hashed? passwords!") == ["hash", "password"]
