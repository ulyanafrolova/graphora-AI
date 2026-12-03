"""Python projects, their source roots and local dependencies, read as data (specs/020-python-source-roots R1–R6)."""

from graphora.resolve.pyprojects import read_projects


def projects(files: dict[str, str]):
    return read_projects(sorted(files), lambda p: files[p].encode("utf-8"))


def test_top_is_always_a_project():
    found = projects({"app/main.py": "", "src/pkg/a.py": ""})
    assert list(found.projects) == [""]
    assert found.projects[""].roots == ("src", "")


def test_markers_and_default_roots():
    found = projects(
        {
            "backend/pyproject.toml": "[tool.ruff]\nline-length = 100\n",
            "backend/src/app/a.py": "",
            "libs/cfg/setup.cfg": "[metadata]\nname = cfg\n",
            "libs/cfg/x.py": "",
            "libs/old/setup.py": "from setuptools import setup\nsetup(package_dir={'': 'nope'})\n",
            "libs/old/y.py": "",
        }
    )
    assert list(found.projects) == ["", "backend", "libs/cfg", "libs/old"]
    assert found.projects["backend"].roots == ("backend/src", "backend")
    assert found.projects["libs/cfg"].roots == ("libs/cfg",)
    assert found.projects["libs/old"].roots == ("libs/old",)  # setup.py is a marker, never read


def test_roots_from_packaging_settings_come_first():
    found = projects(
        {
            "a/pyproject.toml": '[tool.setuptools]\npackage-dir = {"" = "lib"}\n',
            "a/lib/pa/x.py": "",
            "b/pyproject.toml": '[tool.setuptools.packages.find]\nwhere = ["code"]\n',
            "b/code/pb/x.py": "",
            "c/pyproject.toml": '[tool.hatch.build.targets.wheel]\npackages = ["src/graphora"]\n',
            "c/src/graphora/x.py": "",
            "d/pyproject.toml": '[tool.poetry]\npackages = [{ include = "pd", from = "pkgs" }]\n',
            "d/pkgs/pd/x.py": "",
            "e/setup.cfg": "[options]\npackage_dir =\n    =lib\n",
            "e/lib/pe/x.py": "",
            "f/setup.cfg": "[options.packages.find]\nwhere = lib\n",
            "f/lib/pf/x.py": "",
            "g/pyproject.toml": '[tool.setuptools]\npackage-dir = {"" = "missing"}\n',
            "g/x.py": "",
            "h/pyproject.toml": '[tool.setuptools]\npackage-dir = {"" = "../a"}\n',
            "h/x.py": "",
        }
    )
    roots = {p: found.projects[p].roots for p in "abcdefgh"}
    assert roots == {
        "a": ("a/lib", "a"),
        "b": ("b/code", "b"),
        "c": ("c/src", "c"),
        "d": ("d/pkgs", "d"),
        "e": ("e/lib", "e"),
        "f": ("f/lib", "f"),
        "g": ("g",),  # a named folder that does not exist is not a root
        "h": ("h",),  # nor one outside the project
    }


def test_owner_is_the_nearest_project():
    found = projects({"pyproject.toml": "", "tools/pyproject.toml": "", "tools/x.py": "", "app/y.py": "", "z.py": ""})
    assert [found.owner(f).path for f in ("tools/x.py", "app/y.py", "z.py")] == ["tools", "", ""]


def test_local_dependencies_in_declaration_order():
    found = projects(
        {
            "pyproject.toml": '[tool.uv.workspace]\nmembers = ["services/*"]\n',
            "services/billing/pyproject.toml": (
                '[project]\nname = "Billing_Service"\n'
                'dependencies = ["shared @ file:../../libs/shared", "requests>=2", "users", "gone @ file:../../nope",'
                ' "far @ file:../../../outside", "abs @ file:///tmp/x"]\n'
                '[project.optional-dependencies]\ndev = ["tools @ file:../../tools"]\n'
                "[tool.uv.sources]\nusers = { workspace = true }\n"
            ),
            "services/billing/x.py": "",
            "services/users/pyproject.toml": '[project]\nname = "users"\n',
            "services/users/x.py": "",
            "libs/shared/pyproject.toml": '[project]\nname = "shared"\n',
            "libs/shared/x.py": "",
            "tools/pyproject.toml": '[project]\nname = "tools"\n',
            "tools/x.py": "",
            "libs/poet/pyproject.toml": (
                '[tool.poetry.dependencies]\npython = "^3.12"\nshared = { path = "../shared" }\n'
                '[tool.poetry.group.dev.dependencies]\ntools = { path = "../../tools", develop = true }\n'
            ),
            "libs/poet/x.py": "",
            "libs/uvpath/pyproject.toml": (
                '[project]\nname = "uvpath"\ndependencies = ["shared"]\n'
                '[tool.uv.sources]\nshared = { path = "../shared" }\nunused = { path = "../../tools" }\n'
            ),
            "libs/uvpath/x.py": "",
        }
    )
    assert found.projects["services/billing"].name == "billing-service"
    assert found.projects["services/billing"].dependencies == ("libs/shared", "services/users", "tools")
    assert found.projects["libs/poet"].dependencies == ("libs/shared", "tools")
    assert found.projects["libs/uvpath"].dependencies == ("libs/shared",)
    assert found.projects["services/users"].dependencies == ()


def test_unparsable_project_files_still_mark_a_project():
    found = projects({"a/pyproject.toml": "[project\n", "a/src/p/x.py": "", "b/setup.cfg": "no section\n", "b/x.py": ""})
    assert found.invalid == ("a/pyproject.toml", "b/setup.cfg")
    assert found.projects["a"].roots == ("a/src", "a")
    assert found.projects["b"].roots == ("b",)


def test_deterministic():
    files = {"b/pyproject.toml": "", "a/pyproject.toml": "", "a/x.py": "", "b/y.py": ""}
    assert projects(files) == projects(dict(reversed(list(files.items()))))
