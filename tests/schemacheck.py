"""A small JSON Schema (draft 2020-12) checker for the contract tests.

FlickrSync uses only the standard library, so the ``jsonschema`` package isn't
available. This supports exactly the keywords the spec's schemas use and
refuses to load a schema with any other keyword, so a schema can never rely on
a rule that would be silently ignored. Test code only.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List

_ANNOTATIONS = {"$schema", "$id", "title", "description", "examples", "$comment"}
_SCHEMA_MAPS = {"properties", "$defs"}  # name -> subschema
_SCHEMA_LISTS = {"allOf", "anyOf", "oneOf"}
_SCHEMA_SINGLE = {"items", "additionalProperties", "if", "then", "else", "not"}
_ASSERTIONS = {
    "type", "required", "enum", "const", "pattern", "minimum", "maximum",
    "minLength", "maxLength", "minItems", "maxItems", "uniqueItems", "$ref",
}
KNOWN = _ANNOTATIONS | _SCHEMA_MAPS | _SCHEMA_LISTS | _SCHEMA_SINGLE | _ASSERTIONS


class SchemaError(Exception):
    pass


def _same(a: Any, b: Any) -> bool:
    """JSON equality: unlike Python, true != 1."""
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a == b
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    return type(a) is type(b) and a == b


def _is_type(value: Any, name: str) -> bool:
    if name == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if name == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if name == "boolean":
        return isinstance(value, bool)
    if name == "string":
        return isinstance(value, str)
    if name == "object":
        return isinstance(value, dict)
    if name == "array":
        return isinstance(value, list)
    if name == "null":
        return value is None
    raise SchemaError(f"unknown type {name!r}")


class Registry:
    """All ``*.schema.json`` files in one folder, addressed by their ``$id``."""

    def __init__(self, folder: Path):
        self.docs: Dict[str, dict] = {}
        for p in sorted(Path(folder).glob("*.schema.json")):
            doc = json.loads(p.read_text(encoding="utf-8"))
            if doc.get("$id") != p.name:
                raise SchemaError(f"{p.name}: $id must equal the file name")
            self._check_keywords(doc, p.name)
            self.docs[p.name] = doc
        for name, doc in self.docs.items():
            self._check_refs(doc, name)

    # -- loading checks

    def _check_keywords(self, schema: Any, where: str) -> None:
        if isinstance(schema, bool):
            return
        if not isinstance(schema, dict):
            raise SchemaError(f"{where}: a schema must be an object or boolean")
        for key, value in schema.items():
            if key not in KNOWN:
                raise SchemaError(f"{where}: unsupported keyword {key!r}")
            if key in _SCHEMA_MAPS:
                for sub, s in value.items():
                    self._check_keywords(s, f"{where}/{key}/{sub}")
            elif key in _SCHEMA_LISTS:
                for i, s in enumerate(value):
                    self._check_keywords(s, f"{where}/{key}/{i}")
            elif key in _SCHEMA_SINGLE:
                self._check_keywords(value, f"{where}/{key}")

    def _check_refs(self, schema: Any, base: str) -> None:
        if isinstance(schema, dict):
            if "$ref" in schema:
                self.resolve(schema["$ref"], base)
            for v in schema.values():
                if isinstance(v, (dict, list)):
                    self._check_refs(v, base)
        elif isinstance(schema, list):
            for v in schema:
                self._check_refs(v, base)

    # -- refs

    def resolve(self, ref: str, base: str):
        """Return ``(schema, doc_name)`` for ``file#/a/b`` or ``#/a/b``."""
        doc_name, _, pointer = ref.partition("#")
        doc_name = doc_name or base
        if doc_name not in self.docs:
            raise SchemaError(f"unknown schema {doc_name!r} in $ref {ref!r}")
        node: Any = self.docs[doc_name]
        for part in [p for p in pointer.split("/") if p]:
            if not isinstance(node, dict) or part not in node:
                raise SchemaError(f"bad $ref {ref!r}")
            node = node[part]
        return node, doc_name

    # -- validation

    def errors(self, instance: Any, ref: str) -> List[str]:
        """Every way ``instance`` breaks the schema at ``ref`` (empty if valid)."""
        schema, base = self.resolve(ref, "")
        out: List[str] = []
        self._validate(instance, schema, base, "$", out)
        return out

    def _validate(self, inst: Any, schema: Any, base: str, at: str, out: List[str]) -> None:
        if schema is True:
            return
        if schema is False:
            out.append(f"{at}: not allowed")
            return
        if "$ref" in schema:
            target, tbase = self.resolve(schema["$ref"], base)
            self._validate(inst, target, tbase, at, out)
        if "type" in schema:
            types = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
            if not any(_is_type(inst, t) for t in types):
                out.append(f"{at}: expected {'/'.join(types)}, got {type(inst).__name__}")
                return
        if "const" in schema and not _same(inst, schema["const"]):
            out.append(f"{at}: must be {schema['const']!r}")
        if "enum" in schema and not any(_same(inst, e) for e in schema["enum"]):
            out.append(f"{at}: {inst!r} not one of {schema['enum']}")
        if isinstance(inst, str):
            if "pattern" in schema and not re.search(schema["pattern"], inst):
                out.append(f"{at}: {inst!r} doesn't match {schema['pattern']}")
            if "minLength" in schema and len(inst) < schema["minLength"]:
                out.append(f"{at}: shorter than {schema['minLength']}")
            if "maxLength" in schema and len(inst) > schema["maxLength"]:
                out.append(f"{at}: longer than {schema['maxLength']}")
        if _is_type(inst, "number"):
            if "minimum" in schema and inst < schema["minimum"]:
                out.append(f"{at}: below {schema['minimum']}")
            if "maximum" in schema and inst > schema["maximum"]:
                out.append(f"{at}: above {schema['maximum']}")
        if isinstance(inst, dict):
            for name in schema.get("required", []):
                if name not in inst:
                    out.append(f"{at}: missing {name!r}")
            props = schema.get("properties", {})
            for name, value in inst.items():
                if name in props:
                    self._validate(value, props[name], base, f"{at}.{name}", out)
                elif "additionalProperties" in schema:
                    self._validate(value, schema["additionalProperties"], base, f"{at}.{name}", out)
        if isinstance(inst, list):
            if "minItems" in schema and len(inst) < schema["minItems"]:
                out.append(f"{at}: fewer than {schema['minItems']} items")
            if "maxItems" in schema and len(inst) > schema["maxItems"]:
                out.append(f"{at}: more than {schema['maxItems']} items")
            if schema.get("uniqueItems"):
                seen = [json.dumps(x, sort_keys=True) for x in inst]
                if len(seen) != len(set(seen)):
                    out.append(f"{at}: items not unique")
            if "items" in schema:
                for i, item in enumerate(inst):
                    self._validate(item, schema["items"], base, f"{at}[{i}]", out)
        for sub in schema.get("allOf", []):
            self._validate(inst, sub, base, at, out)
        if "anyOf" in schema and not any(self._ok(inst, s, base) for s in schema["anyOf"]):
            out.append(f"{at}: matches none of anyOf")
        if "oneOf" in schema and sum(self._ok(inst, s, base) for s in schema["oneOf"]) != 1:
            out.append(f"{at}: must match exactly one of oneOf")
        if "not" in schema and self._ok(inst, schema["not"], base):
            out.append(f"{at}: matches a 'not' schema")
        if "if" in schema:
            branch = "then" if self._ok(inst, schema["if"], base) else "else"
            if branch in schema:
                self._validate(inst, schema[branch], base, at, out)

    def _ok(self, inst: Any, schema: Any, base: str) -> bool:
        out: List[str] = []
        self._validate(inst, schema, base, "$", out)
        return not out
