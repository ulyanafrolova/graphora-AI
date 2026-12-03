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


# --- US2: projects never resolve into each other by accident -------------------------------------------------

MONO = index(
    {
        "pyproject.toml": '[tool.uv.workspace]\nmembers = ["services/*"]\n',
        "app/__init__.py": "",
        "app/db.py": "",
        "services/billing/pyproject.toml": (
            '[project]\nname = "billing"\ndependencies = ["shared @ file:../../libs/shared", "users"]\n'
            "[tool.uv.sources]\nusers = { workspace = true }\n"
        ),
        "services/billing/src/app/__init__.py": "",
        "services/billing/src/app/db.py": "",
        "services/billing/src/app/api.py": "",
        "services/users/pyproject.toml": '[project]\nname = "users"\n',
        "services/users/app/__init__.py": "",
        "services/users/app/db.py": "",
        "services/users/app/main.py": "",
        "services/users/accounts.py": "",
        "services/users/tools/pyproject.toml": "",
        "services/users/tools/app/__init__.py": "",
        "services/users/tools/run.py": "",
        "libs/shared/pyproject.toml": '[tool.setuptools]\npackage-dir = {"" = "lib"}\n',
        "libs/shared/lib/shared/__init__.py": "",
        "libs/shared/lib/shared/money.py": "",
        "libs/other/pyproject.toml": "",
        "libs/other/reports.py": "",
    }
)


@pytest.mark.parametrize(
    "path, src, expected",
    [
        ("services/billing/src/app/api.py", "from app.db import session", [("file:services/billing/src/app/db.py", "session", "resolved", None)]),
        ("services/users/app/main.py", "from app.db import session", [("file:services/users/app/db.py", "session", "resolved", None)]),
        ("app/db.py", "import app", [("file:app/__init__.py", None, "resolved", None)]),
        ("services/billing/src/app/api.py", "from shared.money import cents", [("file:libs/shared/lib/shared/money.py", "cents", "resolved", None)]),
        ("services/billing/src/app/api.py", "import accounts", [("file:services/users/accounts.py", None, "resolved", None)]),
        ("services/users/app/main.py", "from reports import monthly", [("unresolved:python:reports", "monthly", "unresolved", "other_project")]),
        ("services/users/app/main.py", "import shared.money", [("unresolved:python:shared.money", None, "unresolved", "other_project")]),
        ("services/users/tools/run.py", "import app", [("file:services/users/tools/app/__init__.py", None, "resolved", None)]),
    ],
)
def test_projects_stay_apart(path, src, expected):
    assert targets(MONO, path, src) == expected


# --- US3: folders without a project file ---------------------------------------------------------------------

LOOSE = index(
    {
        "pyproject.toml": "",
        "app/__init__.py": "",
        "fixtures/py-cycles/repo/loop/__init__.py": "",
        "fixtures/py-cycles/repo/loop/a.py": "",
        "fixtures/py-cycles/repo/loop/b.py": "",
        "fixtures/py-cycles/repo/helpers.py": "",
        "fixtures/py-cycles/helpers.py": "",
        "scripts/tool/run.py": "",
        "scripts/tool/fmt.py": "",
        "scripts/other.py": "",
        "svc/pyproject.toml": "",
        "svc/a/b/c.py": "",
        "svc/lone.py": "",
    }
)


@pytest.mark.parametrize(
    "path, src, expected",
    [
        ("fixtures/py-cycles/repo/loop/a.py", "from loop import b", [("file:fixtures/py-cycles/repo/loop/b.py", "b", "heuristic", "nearest_root")]),
        ("fixtures/py-cycles/repo/loop/a.py", "import helpers", [("file:fixtures/py-cycles/repo/helpers.py", None, "heuristic", "nearest_root")]),
        ("fixtures/py-cycles/repo/loop/a.py", "from loop import gone", [("file:fixtures/py-cycles/repo/loop/__init__.py", "gone", "heuristic", "nearest_root")]),
        ("fixtures/py-cycles/repo/loop/a.py", "import loop.gone", [("unresolved:python:loop.gone", None, "unresolved", "not_found")]),
        ("scripts/tool/run.py", "from fmt import line", [("file:scripts/tool/fmt.py", "line", "heuristic", "nearest_root")]),
        ("scripts/tool/run.py", "import app", [("file:app/__init__.py", None, "resolved", None)]),
        ("scripts/tool/run.py", "import requests", [("ext:python:requests", None, "resolved", None)]),
        # the project folder itself is a root, never an ancestor guess, and the lookup stops there
        ("svc/a/b/c.py", "import lone", [("file:svc/lone.py", None, "resolved", None)]),
        ("svc/a/b/c.py", "import app", [("unresolved:python:app", None, "unresolved", "other_project")]),
        ("svc/a/b/c.py", "import other", [("unresolved:python:other", None, "unresolved", "not_found")]),
    ],
)
def test_nearest_root_for_folders_without_a_project(path, src, expected):
    assert targets(LOOSE, path, src) == expected
