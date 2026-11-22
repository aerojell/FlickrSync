"""Static checks over the repository's Python source, used by the safety,
dependency and compatibility tests. Test-only; standard library only.

Every check returns a list of human-readable problems, empty when the code is
fine, and has its own tests with deliberately bad code (``test_codescan.py``)
so a check can't silently pass by finding nothing.
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path
from typing import Dict, Iterable, Iterator, List, Optional, Sequence, Set, Tuple

from support import REPO

#: Folders whose code is checked. Missing ones are fine (apps not built yet).
SHARED_PACKAGES = ("cedarwoodcommon", "flickrcommon")
APP_PACKAGES = ("flickrsync",)
#: FlickrSync's allowlist (CLAUDE.md safety rule 1). The upload endpoint isn't a method.
FLICKRSYNC_METHODS = frozenset({"flickr.test.login", "flickr.people.getPhotos"})

#: Flickr API namespaces, so a method name written without its ``flickr.`` prefix is caught too.
NAMESPACES = ("activity", "auth", "blogs", "cameras", "collections", "commons", "contacts", "favorites",
              "galleries", "groups", "interestingness", "machinetags", "panda", "people", "photos",
              "photosets", "places", "prefs", "profile", "push", "reflection", "stats", "tags", "test", "urls")
#: One-word method names (most are camelCase, which is caught by shape).
_VERBS = ("delete", "replace", "search", "add", "remove", "edit", "create", "login", "echo", "null", "browse",
          "join", "leave", "subscribe", "unsubscribe", "rotate", "upload", "checkToken")

_FULL_RE = re.compile(r"flickr\.[A-Za-z]+(?:\.[A-Za-z]+)+")
_PREFIX_RE = re.compile(r"flickr\.[A-Za-z]+\.")  # e.g. "flickr.photos." + verb
_TAIL_RE = re.compile(
    r"(?<![A-Za-z0-9_/.])(?:" + "|".join(NAMESPACES) + r")(?:\.[a-z]+)*\.(?:[a-z]+[A-Z][A-Za-z]*|"
    + "|".join(_VERBS) + r")(?![A-Za-z0-9_])")
_FORBIDDEN_TEXT = ("services/replace",)
_UPLOAD_URL = "services/upload"
_UPLOAD_HOME = "flickrcommon/flickrclient.py"


def python_files(roots: Iterable[str]) -> Iterator[Tuple[str, Path]]:
    """``(repo-relative path, path)`` for every ``.py`` file under ``roots``."""
    for root in roots:
        base = REPO / root
        if base.is_file():
            yield root, base
            continue
        for p in sorted(base.rglob("*.py")):
            if "__pycache__" not in p.parts:
                yield p.relative_to(REPO).as_posix(), p


# --------------------------------------------------------------------------- Flickr method names


def _strings(tree: ast.AST) -> Iterator[Tuple[int, str]]:
    """Every string the code contains, including constant pieces of f-strings
    and constant-folded ``"a" + "b"`` concatenations."""
    def fold(node: ast.AST) -> Optional[str]:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            left, right = fold(node.left), fold(node.right)
            if left is not None and right is not None:
                return left + right
        if isinstance(node, ast.JoinedStr):
            return "".join(v.value if isinstance(v, ast.Constant) else "\x00" for v in node.values)
        return None

    for node in ast.walk(tree):
        text = fold(node)
        if text is not None:
            yield getattr(node, "lineno", 0), text


def method_name_problems(rel: str, source: str, allowed: frozenset) -> List[str]:
    """Flickr method names outside ``allowed``, written whole, without their
    prefix, built from pieces, or in comments; the replace endpoint; and the
    upload endpoint outside the shared client."""
    problems = []
    texts: List[Tuple[int, str]] = [(i + 1, line) for i, line in enumerate(source.splitlines())]
    try:
        texts += list(_strings(ast.parse(source)))
    except SyntaxError as exc:
        return [f"{rel}: doesn't parse ({exc})"]
    allowed_tails = {m.split(".", 1)[1] for m in allowed}
    for lineno, text in texts:
        for m in _FULL_RE.finditer(text):
            if m.group(0) not in allowed:
                problems.append(f"{rel}:{lineno}: Flickr method {m.group(0)!r} isn't allowed here")
        for m in _PREFIX_RE.finditer(text):
            if _FULL_RE.match(text, m.start()) is None:  # "flickr.photos." + something
                problems.append(f"{rel}:{lineno}: a Flickr method is built from pieces: {text.strip()!r}")
        for m in _TAIL_RE.finditer(text):
            if m.group(0) not in allowed_tails:
                problems.append(f"{rel}:{lineno}: Flickr method {m.group(0)!r} (without prefix) isn't allowed here")
        for bad in _FORBIDDEN_TEXT:
            if bad in text:
                problems.append(f"{rel}:{lineno}: {bad!r} must never appear (no replace endpoint)")
        if _UPLOAD_URL in text and rel != _UPLOAD_HOME:
            problems.append(f"{rel}:{lineno}: only {_UPLOAD_HOME} may name the upload endpoint")
    return sorted(set(problems))


def scan_method_names() -> List[str]:
    problems = []
    for rel, path in python_files(SHARED_PACKAGES):
        problems += method_name_problems(rel, path.read_text("utf-8"), frozenset())
    for rel, path in python_files(APP_PACKAGES + ("run.py",)):
        if path.exists():
            problems += method_name_problems(rel, path.read_text("utf-8"), FLICKRSYNC_METHODS)
    return problems


# --------------------------------------------------------------------------- import direction

#: What each package may import besides the standard library and itself.
IMPORT_RULES: Dict[str, Set[str]] = {
    "cedarwoodcommon": set(),
    "flickrcommon": {"cedarwoodcommon"},
    "flickrsync": {"cedarwoodcommon", "flickrcommon"},
}
#: Optional packages an app may import, but only inside a function (loaded on first use).
LAZY_ONLY = {"flickrsync": {"PIL", "pillow_heif"}}
_STDLIB = set(sys.stdlib_module_names)


def _imports(tree: ast.AST) -> Iterator[Tuple[int, str, bool]]:
    """``(line, top-level module, at module level)`` for each absolute import,
    including ``importlib.import_module("x")`` and ``__import__("x")``."""
    func_lines: Set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            for inner in ast.walk(node):
                if inner is not node and hasattr(inner, "lineno"):
                    func_lines.add(id(inner))
    for node in ast.walk(tree):
        top = id(node) not in func_lines
        if isinstance(node, ast.Import):
            for a in node.names:
                yield node.lineno, a.name.split(".")[0], top
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            yield node.lineno, node.module.split(".")[0], top
        elif isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant) \
                and isinstance(node.args[0].value, str):
            f = node.func
            name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
            if name in ("import_module", "__import__"):
                yield node.lineno, node.args[0].value.split(".")[0], top


def import_problems(rel: str, source: str, package: str) -> List[str]:
    problems = []
    may = IMPORT_RULES[package] | {package}
    lazy = LAZY_ONLY.get(package, set())
    for lineno, mod, top in _imports(ast.parse(source)):
        if mod in _STDLIB or mod in may or mod == "__future__":
            continue
        if mod in lazy:
            if top:
                problems.append(f"{rel}:{lineno}: {mod} may only be imported inside a function, on first use")
            continue
        problems.append(f"{rel}:{lineno}: {package} may not import {mod!r}")
    return problems


def scan_imports() -> List[str]:
    problems = []
    for package in IMPORT_RULES:
        for rel, path in python_files((package,)):
            problems += import_problems(rel, path.read_text("utf-8"), package)
    return problems


# --------------------------------------------------------------------------- Python 3.10

#: Standard-library names newer than Python 3.10, by module ("" = built-in).
NEWER_THAN_310 = {
    "": {"ExceptionGroup", "BaseExceptionGroup"},
    "datetime": {"UTC"},
    "typing": {"Self", "Never", "LiteralString", "assert_never", "assert_type", "reveal_type", "Required",
               "NotRequired", "TypeVarTuple", "Unpack", "dataclass_transform", "override", "get_overloads",
               "clear_overloads", "TypeAliasType", "ReadOnly", "TypeIs", "get_protocol_members", "is_protocol"},
    "itertools": {"batched"},
    "enum": {"StrEnum", "ReprEnum", "verify", "member", "nonmember", "global_enum", "EnumCheck", "FlagBoundary"},
    "hashlib": {"file_digest"},
    "asyncio": {"TaskGroup", "timeout", "timeout_at", "Runner"},
    "contextlib": {"chdir"},
    "operator": {"call"},
    "logging": {"getLevelNamesMapping", "getHandlerByName", "getHandlerNames"},
    "math": {"cbrt", "exp2", "sumprod", "fma"},
    "shutil": set(),
    "sqlite3": {"Blob"},
    "os": {"process_cpu_count"},
}
NEWER_MODULES = {"tomllib", "wsgiref.types"}


def compat_problems(rel: str, source: str) -> List[str]:
    problems = []
    try:
        tree = ast.parse(source, feature_version=(3, 10))
    except SyntaxError as exc:
        return [f"{rel}:{exc.lineno}: syntax newer than Python 3.10 ({exc.msg})"]
    aliases: Dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name in NEWER_MODULES:
                    problems.append(f"{rel}:{node.lineno}: module {a.name} is newer than Python 3.10")
                aliases[a.asname or a.name] = a.name
        elif isinstance(node, ast.ImportFrom) and node.module:
            if node.module in NEWER_MODULES:
                problems.append(f"{rel}:{node.lineno}: module {node.module} is newer than Python 3.10")
            for a in node.names:
                if a.name in NEWER_THAN_310.get(node.module, ()):
                    problems.append(f"{rel}:{node.lineno}: {node.module}.{a.name} is newer than Python 3.10")
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            mod = aliases.get(node.value.id, node.value.id)
            if node.attr in NEWER_THAN_310.get(mod, ()):
                problems.append(f"{rel}:{node.lineno}: {mod}.{node.attr} is newer than Python 3.10")
        elif isinstance(node, ast.Name) and node.id in NEWER_THAN_310[""]:
            problems.append(f"{rel}:{node.lineno}: {node.id} is newer than Python 3.10")
        elif isinstance(node, ast.TryStar if hasattr(ast, "TryStar") else ()):  # except* (3.11)
            problems.append(f"{rel}:{node.lineno}: except* is newer than Python 3.10")
    return problems


def scan_compat(roots: Sequence[str] = SHARED_PACKAGES + APP_PACKAGES + ("tests", "run.py")) -> List[str]:
    problems = []
    for rel, path in python_files(r for r in roots if (REPO / r).exists()):
        problems += compat_problems(rel, path.read_text("utf-8"))
    return problems
