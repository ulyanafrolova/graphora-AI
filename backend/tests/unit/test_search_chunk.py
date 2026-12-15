"""Pieces of a snapshot (specs/023-semantic-search research R2, data-model.md § Piece). Expected boundaries are
written by hand from the files below."""

from pathlib import Path

from conftest import analyze_dir
from graphora.adapters.text import text_lines
from graphora.search import chunk, limits
from graphora.search.chunk import pieces


def _pieces(root: Path, **files: str):
    for name, text in files.items():
        path = root / name.replace("__", "/")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    analysis = analyze_dir(root)
    texts = {p: text_lines(p, data) for p, data in analysis.contents.items()}
    return pieces(analysis.doc, {p: lines for p, lines in texts.items() if lines is not None})


def _rows(found):
    return [(p.path, p.kind, p.name, p.start_line, p.end_line) for p in found]


PY = '''"""Module docstring."""

import os


class Service:
    """A service."""

    def run(self):
        return os.getcwd()

    def stop(self):
        pass


def helper():
    return 1
'''


def test_definitions_header_and_order(tmp_path):
    found, stats = _pieces(tmp_path, **{"app.py": PY})
    assert _rows(found) == [
        ("app.py", "header", None, 1, 5),
        ("app.py", "definition", "Service", 6, 8),
        ("app.py", "definition", "Service.run", 9, 11),
        ("app.py", "definition", "Service.stop", 12, 15),
        ("app.py", "definition", "helper", 16, 17),
    ]
    assert [p.ord for p in found] == [0, 1, 2, 3, 4]
    assert found[1].definition_line == 6 and found[0].definition_line is None
    assert (stats.files_indexed, stats.files_skipped, stats.lexical) == (1, 0, "available")


def test_definition_piece_capped_at_200_lines(tmp_path):
    body = "def big():\n" + "    x = 1\n" * 300
    found, _ = _pieces(tmp_path, **{"big.py": body})
    big = [p for p in found if p.kind == "definition"][0]
    assert (big.start_line, big.end_line) == (1, 200)


def test_header_of_file_starting_with_a_definition_is_path_only(tmp_path):
    found, _ = _pieces(tmp_path, **{"feature.py": "def f():\n    return 1\n"})
    header = found[0]
    assert (header.kind, header.start_line, header.end_line, header.empty) == ("header", 1, 1, True)
    assert "feature:3" in header.terms.split()  # the path word
    assert found[1].empty is False


def test_file_without_definitions_gets_header_then_windows(tmp_path):
    found, _ = _pieces(tmp_path, **{"consts.py": "".join(f"X{n} = {n}\n" for n in range(1, 101))})
    assert _rows(found) == [
        ("consts.py", "header", None, 1, 40),
        ("consts.py", "text", None, 41, 80),
        ("consts.py", "text", None, 81, 100),
    ]


def test_markdown_sections_ignore_fenced_headings_and_split_long_sections(tmp_path):
    long = "".join(f"line {n}\n" for n in range(1, 169))  # heading + 168 lines + blank → 170-line section
    md = "Intro text\n\n# Title\n\n```sh\n# not a heading\n```\n\n## Long\n\n" + long
    found, _ = _pieces(tmp_path, **{"README.md": md})
    assert _rows(found) == [
        ("README.md", "section", None, 1, 2),
        ("README.md", "section", "Title", 3, 8),
        ("README.md", "section", "Long", 9, 88),
        ("README.md", "section", "Long", 89, 168),
        ("README.md", "section", "Long", 169, 178),
    ]


def test_text_windows_for_other_files(tmp_path):
    found, _ = _pieces(tmp_path, **{"conf.yaml": "".join(f"k{n}: {n}\n" for n in range(1, 101))})
    assert _rows(found) == [
        ("conf.yaml", "text", None, 1, 40),
        ("conf.yaml", "text", None, 41, 80),
        ("conf.yaml", "text", None, 81, 100),
    ]


def test_windows_per_file_are_capped(tmp_path):
    found, _ = _pieces(tmp_path, **{"big.txt": "w\n" * (limits.WINDOW_LINES * 60)})
    assert len(found) == limits.MAX_WINDOWS_PER_FILE


def test_lock_files_are_skipped(tmp_path):
    found, stats = _pieces(tmp_path, **{"uv.lock": "x = 1\n", "package-lock.json": "{}\n", "a.txt": "hello\n"})
    assert [p.path for p in found] == ["a.txt"]
    assert (stats.files_indexed, stats.files_skipped, stats.lexical) == (1, 2, "available")


def test_piece_limit_cuts_whole_files_and_marks_partial(tmp_path, monkeypatch):
    monkeypatch.setattr(chunk, "MAX_PIECES", 4)
    found, stats = _pieces(tmp_path, **{"a.py": PY, "b.txt": "x\n"})
    assert [p.path for p in found] == ["b.txt"]  # a.py has 5 pieces and does not fit; b.txt does
    assert (stats.files_indexed, stats.files_skipped, stats.lexical) == (1, 1, "partial")


def test_same_inputs_give_equal_pieces(tmp_path):
    first, _ = _pieces(tmp_path / "one", **{"app.py": PY, "README.md": "# A\ntext\n"})
    second, _ = _pieces(tmp_path / "two", **{"app.py": PY, "README.md": "# A\ntext\n"})
    assert first == second
    assert len({p.text_sha256 for p in first}) == len(first)
