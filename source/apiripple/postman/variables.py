"""Variables: one place that names them, applies renames and checks every reference is defined."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from apiripple.postman.ids import WITH, WITHOUT, concept, derived_name, id_form
from apiripple.postman.models import ALWAYS_SECRET, NAME_RE, VariableSpec

_REF_RE = re.compile(r"\{\{\s*([^{}\s]+)\s*\}\}")
_SCRIPT_REF_RE = re.compile(r"pm\.(?:environment|collectionVariables)\.get\(\"([^\"]+)\"\)")


@dataclass
class VarInfo:
    description: str = ""
    value: str = ""
    secret: bool = False
    # How many requests use it, for the "used by N requests" column.
    used_by: int = 0
    custom: bool = False


@dataclass
class Context:
    """State shared while one collection is built."""

    overrides: dict[str, VariableSpec] = field(default_factory=dict)
    renames: dict[str, str] = field(default_factory=dict)
    variables: dict[str, VarInfo] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    # The "b." prefix family: concept -> the variable the user fills in, and the forms derived.
    families: dict[str, str] = field(default_factory=dict)
    derived: dict[str, set[str]] = field(default_factory=dict)
    _path_names: dict[str, str] = field(default_factory=dict)

    def warn(self, message: str) -> None:
        if message not in self.warnings:
            self.warnings.append(message)

    def n(self, name: str) -> str:
        """The final name of a variable, after a user rename."""
        if name in self.renames:
            return self.renames[name]
        for suffix in ("_with_b", "_without_b"):  # derived names follow their variable's rename
            base = name.removesuffix(suffix)
            if base != name and base in self.renames:
                return self.renames[base] + suffix
        return name

    def ref(self, name: str) -> str:
        return "{{" + self.n(name) + "}}"

    def define(
        self, name: str, *, value: str = "", description: str = "", secret: bool = False
    ) -> None:
        info = self.variables.setdefault(name, VarInfo())
        if description and not info.description:
            info.description = description
        if value and not info.value:
            info.value = value
        info.secret = info.secret or secret or name in ALWAYS_SECRET

    def use(self, name: str, **kwargs: Any) -> str:
        """Define ``name`` (if new), count one more request using it, and return its reference."""
        self.define(name, **kwargs)
        self.variables[name].used_by += 1
        return self.ref(name)

    def path_variable(self, raw: str, description: str = "") -> str:
        """The canonical name for a path parameter: names that differ only by case are merged."""
        key = raw.lower()
        canonical = self._path_names.setdefault(key, raw)
        if canonical != raw:
            self.warn(
                f"Path parameters '{canonical}' and '{raw}' differ only by case "
                f"and share the variable '{canonical}'"
            )
        self.define(canonical, description=description)
        return canonical

    def id_variable(self, raw: str, description: str = "", *, form: str | None = None) -> str:
        """The variable a request uses for an account, hub or project ID.

        One variable holds the ID as the user has it. When the page asks for a specific form (with
        or without the ``b.`` prefix) the request uses a derived variable that the collection's
        script sets from it.
        """
        canonical = self.families.setdefault(concept(raw), raw)
        self.define(canonical, description=description)
        wanted = form or id_form(description)
        if wanted not in (WITH, WITHOUT):
            return canonical
        self.derived.setdefault(canonical, set()).add(wanted)
        name = derived_name(canonical, wanted)
        self.define(name, description=f"Set by the collection's script from {self.n(canonical)}")
        return name


class BuildError(ValueError):
    """The build produced something that Postman would not run correctly."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


def apply_overrides(ctx: Context, specs: list[VariableSpec]) -> None:
    """Register the user's overrides; the renames take effect from here on."""
    seen: set[str] = set()
    for spec in specs:
        if spec.name in seen:
            raise BuildError([f"Variable '{spec.name}' is listed more than once"])
        seen.add(spec.name)
        ctx.overrides[spec.name] = spec
        if spec.rename_to and spec.rename_to != spec.name:
            ctx.renames[spec.name] = spec.rename_to


def finalize(ctx: Context) -> list[tuple[str, VarInfo]]:
    """The variables in output order with overrides applied; renames must not collide."""
    names = dict.fromkeys(ctx.variables)
    for spec in ctx.overrides.values():
        if spec.name not in names:  # a custom variable
            ctx.variables[spec.name] = VarInfo(custom=True)
            names[spec.name] = None
    final: dict[str, str] = {}
    problems: list[str] = []
    for name in ctx.variables:
        out = ctx.n(name)
        if not NAME_RE.match(out):
            problems.append(f"'{out}' is not a valid variable name")
        if out in final:
            problems.append(f"Variables '{final[out]}' and '{name}' would both be named '{out}'")
        final[out] = name
    if problems:
        raise BuildError(problems)
    rows: list[tuple[str, VarInfo]] = []
    for name, info in ctx.variables.items():
        spec = ctx.overrides.get(name)
        if spec:
            info.value = spec.value or info.value
            info.description = spec.description or info.description
            info.secret = info.secret or spec.secret
        if info.secret:
            info.value = ""  # never carried, whatever was supplied
        rows.append((ctx.n(name), info))
    return rows


def undefined_references(document: Any, defined: set[str]) -> list[str]:
    """Names used as ``{{name}}`` or in ``pm.environment.get("name")`` but not defined."""
    strings: list[str] = []

    def walk(node: Any) -> None:
        if isinstance(node, str):
            strings.append(node)
        elif isinstance(node, dict):
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(document)
    found: set[str] = set()
    for s in strings:
        found.update(m for m in _REF_RE.findall(s) if not m.startswith("$"))
    found.update(m for m in _SCRIPT_REF_RE.findall("\n".join(strings)))
    return sorted(found - defined)
