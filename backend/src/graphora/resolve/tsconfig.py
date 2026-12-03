"""Read tsconfig.json / jsconfig.json as data (specs/003-ts-js-analysis/research.md § R4).

Only `extends`, `compilerOptions.baseUrl` and `compilerOptions.paths` are used. Every path stays inside the
analyzed folder: configs and `extends` targets must be walked, non-skipped files.
"""

from __future__ import annotations

import functools
import json
import posixpath
import re
from collections.abc import Callable
from dataclasses import dataclass

CONFIG_NAMES = ("tsconfig.json", "jsconfig.json")  # in order of preference within one folder
DEFAULT_EXCLUDE = ("node_modules", "bower_components", "jspm_packages")


def _strip_comments(text: str) -> str:
    out: list[str] = []
    i, n, in_string = 0, len(text), False
    while i < n:
        ch = text[i]
        if in_string:
            out.append(ch)
            if ch == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 1
            elif ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
            out.append(ch)
        elif text.startswith("//", i):
            end = text.find("\n", i)
            i = n if end == -1 else end
            continue
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end == -1 else end + 2
            continue
        else:
            out.append(ch)
        i += 1
    return "".join(out)


def _strip_trailing_commas(text: str) -> str:
    out: list[str] = []
    i, n, in_string = 0, len(text), False
    while i < n:
        ch = text[i]
        if in_string:
            if ch == "\\" and i + 1 < n:
                out.append(text[i : i + 2])
                i += 2
                continue
            if ch == '"':
                in_string = False
        elif ch == '"':
            in_string = True
        elif ch == ",":
            j = i + 1
            while j < n and text[j] in " \t\r\n":
                j += 1
            if j < n and text[j] in "}]":
                i += 1
                continue
        out.append(ch)
        i += 1
    return "".join(out)


def parse_jsonc(text: str) -> dict | None:
    """JSON with `//` and `/* */` comments and trailing commas. None unless the result is a JSON object."""
    try:
        value = json.loads(_strip_trailing_commas(_strip_comments(text)))
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def _inside(path: str) -> str | None:
    """Normalize a joined repository-relative path; None if it leaves the root. The root itself is ""."""
    norm = posixpath.normpath(path) if path else "."
    if norm == ".." or norm.startswith("../") or norm.startswith("/"):
        return None
    return "" if norm == "." else norm


@dataclass(frozen=True)
class Effective:
    """Options that apply to one file. Paths are repository-relative; targets may contain one `*`."""

    base_url: str | None
    paths: tuple[tuple[str, tuple[str, ...]], ...]


_NONE = Effective(None, ())


@functools.cache
def _glob(pattern: str) -> re.Pattern[str]:
    """A tsconfig `include`/`exclude` pattern as a regex over paths relative to the config's folder. A last segment
    without `*`, `?` or `.` names a folder, so everything below it matches."""
    pattern = pattern.removeprefix("./").rstrip("/")
    last = pattern.rsplit("/", 1)[-1]
    folder = not any(c in last for c in "*?.")
    out = ""
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif pattern[i] == "*":
            out, i = out + "[^/]*", i + 1
        elif pattern[i] == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(pattern[i]), i + 1
    return re.compile(out + ("(?:/.*)?" if folder else "") + r"\Z")


def _pattern_order(pattern: str) -> tuple[int, int, str]:
    if "*" not in pattern:
        return (0, 0, pattern)
    return (1, -len(pattern.split("*", 1)[0]), pattern)


class Configs:
    def __init__(self, files: frozenset[str], read: Callable[[str], bytes]) -> None:
        self._files = files
        self._read = read
        self._parsed: dict[str, dict | None] = {}
        self._options: dict[str, dict] = {}
        self._by_folder: dict[str, str | None] = {}
        self._effectives: dict[str, Effective] = {}
        self._refs: dict[str, list[str]] = {}
        for path in sorted(files):
            if posixpath.basename(path) in CONFIG_NAMES:
                self._merged(path)  # loads the whole `extends` chain now, so `invalid` is complete before any lookup
                for ref in self._references(path):
                    self._merged(ref)

    @property
    def invalid(self) -> tuple[str, ...]:
        return tuple(sorted(path for path, value in self._parsed.items() if value is None))

    def _load(self, path: str) -> dict | None:
        if path not in self._parsed:
            try:
                text = self._read(path).decode("utf-8-sig")
            except UnicodeDecodeError:
                text = ""
            self._parsed[path] = parse_jsonc(text)
        return self._parsed[path]

    def _extends_targets(self, path: str, raw) -> list[str]:
        entries = raw if isinstance(raw, list) else [raw] if isinstance(raw, str) else []
        folder = posixpath.dirname(path)
        targets = []
        for entry in entries:
            if not isinstance(entry, str) or not entry.startswith("."):
                continue  # package names and absolute paths would need node_modules or the outside world
            joined = _inside(posixpath.join(folder, entry))
            if joined is None:
                continue
            target = next((c for c in (joined, joined + ".json") if c in self._files), None)
            if target is not None:
                targets.append(target)
        return targets

    def _merged(self, path: str, chain: tuple[str, ...] = ()) -> dict:
        """{"baseUrl": repo path, "paths": (mapping, folder of the defining config)} for one config file."""
        if path in self._options:
            return self._options[path]
        config = self._load(path)
        merged: dict = {}
        if config is not None:
            for target in self._extends_targets(path, config.get("extends")):
                if target not in chain and target != path:
                    merged.update(self._merged(target, chain + (path,)))
            options = config.get("compilerOptions")
            if isinstance(options, dict):
                folder = posixpath.dirname(path)
                base_url = options.get("baseUrl")
                if isinstance(base_url, str):
                    anchored = _inside(posixpath.join(folder, base_url))
                    if anchored is not None:
                        merged["baseUrl"] = anchored
                paths = options.get("paths")
                if isinstance(paths, dict):
                    merged["paths"] = (paths, folder)
        if not chain:
            self._options[path] = merged
        return merged

    def _effective(self, config_path: str) -> Effective:
        merged = self._merged(config_path)
        base_url = merged.get("baseUrl")
        mapping, defining_folder = merged.get("paths", ({}, ""))
        anchor = base_url if base_url is not None else defining_folder
        paths = []
        for pattern in sorted(mapping, key=_pattern_order):
            targets = mapping[pattern]
            if not isinstance(targets, list):
                continue
            anchored = [_inside(posixpath.join(anchor, t)) for t in targets if isinstance(t, str)]
            paths.append((pattern, tuple(t for t in anchored if t is not None)))
        return Effective(base_url, tuple(paths))

    def _references(self, path: str) -> list[str]:
        """Configs named by `references` (021): a file, or a folder meaning its tsconfig.json; inside the root only."""
        if path not in self._refs:
            self._refs[path] = self._read_references(path)
        return self._refs[path]

    def _read_references(self, path: str) -> list[str]:
        config = self._load(path)
        entries = config.get("references") if config is not None else None
        out: list[str] = []
        for entry in entries if isinstance(entries, list) else []:
            target = entry.get("path") if isinstance(entry, dict) else None
            joined = _inside(posixpath.join(posixpath.dirname(path), target)) if isinstance(target, str) else None
            if joined is None:
                continue
            found = next((c for c in (joined, posixpath.join(joined, "tsconfig.json")) if c in self._files), None)
            if found is not None and found != path and found not in out:
                out.append(found)
        return out

    def _covers(self, config_path: str, path: str) -> bool:
        """`files`, else `include` minus `exclude`, relative to the config's folder (021)."""
        config = self._load(config_path)
        if config is None:
            return False
        folder = posixpath.dirname(config_path)
        if folder and not path.startswith(folder + "/"):
            return False
        rel = path[len(folder) + 1 :] if folder else path
        listed = config.get("files")
        if isinstance(listed, list) and any(isinstance(f, str) and _inside(f) == rel for f in listed):
            return True
        include = config.get("include")
        if not isinstance(include, list):
            include = [] if isinstance(listed, list) else ["**/*"]
        exclude = config.get("exclude")
        exclude = exclude if isinstance(exclude, list) else list(DEFAULT_EXCLUDE)
        def matches(patterns: list) -> bool:
            return any(isinstance(p, str) and _glob(p).match(rel) for p in patterns)
        return matches(include) and not matches(exclude)

    def _effective_of(self, config_path: str) -> Effective:
        if config_path not in self._effectives:
            self._effectives[config_path] = self._effective(config_path)
        return self._effectives[config_path]

    def for_file(self, path: str) -> Effective:
        """The nearest valid config in the file's folder or an ancestor inside the root; when it lists `references`,
        the first referenced config that covers the file (021)."""
        nearest = self._nearest(posixpath.dirname(path))
        if nearest is None:
            return _NONE
        for ref in self._references(nearest):
            if self._covers(ref, path):
                return self._effective_of(ref)
        return self._effective_of(nearest)

    def _nearest(self, folder: str) -> str | None:
        if folder not in self._by_folder:
            found = None
            for name in CONFIG_NAMES:
                candidate = posixpath.join(folder, name)
                if candidate in self._files and self._load(candidate) is not None:
                    found = candidate
                    break
            if found is None and folder:
                found = self._nearest(posixpath.dirname(folder))
            self._by_folder[folder] = found
        return self._by_folder[folder]


def load_configs(files: frozenset[str], read: Callable[[str], bytes]) -> Configs:
    return Configs(files, read)
