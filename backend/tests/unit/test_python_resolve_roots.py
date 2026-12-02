"""Python imports resolved against the roots of the importing file's project (specs/020-python-source-roots)."""

import pytest

from graphora.adapters.python.extract import extract
from graphora.resolve.pyprojects import read_projects
from graphora.resolve.python import build_index, resolve


def index(files: dict[str, str]):
    paths = sorted(files)
    return build_index(paths, read_projects(paths, lambda p: files[p].encode("utf-8")))


def targets(ix, path, src):
    record = extract(src.encode()).imports[-1]
    return [(t.node_id, t.symbol, t.confidence, t.reason) for t in resolve(path, record, ix)]


# --- US1: a project in a subfolder ---------------------------------------------------------------------------

NESTED = index(
    {
        "backend/pyproject.toml": '[project]\nname = "backend"\n',
        "backend/src/app/__init__.py": "",
        "backend/src/app/service.py": "",
        "backend/src/app/api.py": "",
        "backend/tests/test_api.py": "",
        "full/pyproject.toml": "",
        "full/app/__init__.py": "",
        "full/app/models.py": "",
        "full/app/main.py": "",
        "top.py": "",
        "pkg/__init__.py": "",
        "pkg/a.py": "",
    }
)


@pytest.mark.parametrize(
    "path, src, expected",
    [
        ("backend/src/app/api.py", "from app.service import run", [("file:backend/src/app/service.py", "run", "resolved", None)]),
        ("backend/src/app/api.py", "import app.service", [("file:backend/src/app/service.py", None, "resolved", None)]),
        ("backend/tests/test_api.py", "from app.api import router", [("file:backend/src/app/api.py", "router", "resolved", None)]),
        ("full/app/main.py", "from app.models import User", [("file:full/app/models.py", "User", "resolved", None)]),
        ("full/app/main.py", "from app import models", [("file:full/app/models.py", "models", "resolved", None)]),
        ("top.py", "from pkg import a", [("file:pkg/a.py", "a", "resolved", None)]),
        ("backend/src/app/api.py", "import os", [("ext:python:os", None, "resolved", None)]),
        ("backend/src/app/api.py", "from requests import get", [("ext:python:requests", "get", "resolved", None)]),
        ("backend/src/app/api.py", "from app.gone import x", [("unresolved:python:app.gone", "x", "unresolved", "not_found")]),
        # a folder of the repository named from inside a project that does not hold it: never a package on PyPI
        ("backend/src/app/api.py", "from backend.src.app import service", [("unresolved:python:backend.src.app", "service", "unresolved", "not_found")]),
    ],
)
def test_nested_project_roots(path, src, expected):
    assert targets(NESTED, path, src) == expected


@pytest.mark.parametrize(
    "path, src, expected",
    [
        ("backend/src/app/api.py", "from .service import run", [("file:backend/src/app/service.py", "run", "resolved", None)]),
        ("backend/src/app/api.py", "from . import service", [("file:backend/src/app/service.py", "service", "resolved", None)]),
        ("backend/src/app/api.py", "from ..up import x", [("unresolved:python:..up", "x", "unresolved", "relative_beyond_top")]),
        ("full/app/main.py", "from .models import User", [("file:full/app/models.py", "User", "resolved", None)]),
        ("backend/tests/test_api.py", "from . import x", [("unresolved:python:tests.x", "x", "unresolved", "not_found")]),
    ],
)
def test_relative_imports_stay_inside_their_root(path, src, expected):
    assert targets(NESTED, path, src) == expected


def test_src_before_the_project_folder():
    ix = index({"pyproject.toml": "", "app/__init__.py": "", "src/app/__init__.py": "", "t.py": ""})
    assert targets(ix, "t.py", "import app") == [("file:src/app/__init__.py", None, "resolved", None)]


def test_roots_named_by_packaging_settings():
    ix = index(
        {
            "libs/shared/pyproject.toml": '[tool.setuptools]\npackage-dir = {"" = "lib"}\n',
            "libs/shared/lib/shared/__init__.py": "",
            "libs/shared/lib/shared/money.py": "",
            "libs/shared/tests/test_money.py": "",
        }
    )
    assert targets(ix, "libs/shared/tests/test_money.py", "from shared.money import cents") == [
        ("file:libs/shared/lib/shared/money.py", "cents", "resolved", None)
    ]
