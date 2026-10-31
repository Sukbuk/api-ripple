"""``build``: a selection plus the current documents becomes a collection and an environment.

Pure: no I/O, no clock, no randomness. The same inputs give the same bytes, and ids come from
``uuid5`` so importing the file again updates the collection in Postman instead of duplicating it.
"""

from __future__ import annotations

import uuid
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from apiripple.parse.models import PageDocument, PageKind
from apiripple.postman import auth as auth_mod
from apiripple.postman import chain as chain_mod
from apiripple.postman.export import slugify
from apiripple.postman.ids import derived_name, id_script
from apiripple.postman.models import CollectionSpec
from apiripple.postman.request import DEFAULT_ORIGIN, build_item, method_of, origin_of
from apiripple.postman.variables import (
    BuildError,
    Context,
    apply_overrides,
    finalize,
    undefined_references,
)

SCHEMA_URL = "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"
_NAMESPACE = uuid.UUID("6f1d2c1e-8a41-4b8e-9d57-2c7c3a1f5e90")
_GENERIC_CRUMBS = frozenset(
    {"api reference", "http specification", "reference", "reference guide", "rest api reference"}
)
CALLBACK_URL = "https://oauth.pstmn.io/v1/callback"

__all__ = ["BuildError", "BuildResult", "build"]


@dataclass
class BuildResult:
    collection: dict[str, Any]
    environment: dict[str, Any]
    warnings: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)  # page ids with no current document
    summary: dict[str, Any] = field(default_factory=dict)


def _uid(key: str, name: str) -> str:
    return str(uuid.uuid5(_NAMESPACE, f"{key}:{name}"))


def _folder_path(doc: PageDocument, strategy: str, override: str | None) -> list[str]:
    if strategy == "flat" and not override:
        return []
    if override:
        return [p.strip() for p in override.split("/") if p.strip()]
    api = (doc.api_title or doc.source_id).strip()
    if strategy == "by_api":
        return [api]
    crumbs = [c.strip() for c in doc.breadcrumb if c and c.strip()][:-1]  # the page itself is last
    path = [api]
    for crumb in crumbs:
        if crumb.lower() in _GENERIC_CRUMBS or crumb.lower() == path[-1].lower():
            continue
        path.append(crumb)
    return path


class _Tree:
    def __init__(self, key: str) -> None:
        self.key = key
        self.root: list[dict[str, Any]] = []
        self.folders = 0
        self._names: Counter[tuple[tuple[str, ...], str]] = Counter()

    def add(self, path: list[str], item: dict[str, Any]) -> None:
        level = self.root
        for depth, name in enumerate(path):
            folder = next((f for f in level if "item" in f and f["name"] == name), None)
            if folder is None:
                folder = {
                    "name": name,
                    "id": _uid(self.key, "folder:" + "/".join(path[: depth + 1])),
                    "item": [],
                }
                level.append(folder)
                self.folders += 1
            level = folder["item"]
        base = item["name"]
        slot = (tuple(path), base.lower())
        self._names[slot] += 1
        seen = self._names[slot]
        if seen > 1:
            item["name"] = f"{base} ({seen})"
        level.append(item)


def _setup_notes(mode: str, path_names: list[str], ctx: Context) -> str:
    steps = ["Import this collection and its environment file, then select the environment."]
    n = ctx.n
    if mode in ("2lo", "mixed", "3lo"):
        steps.append(f"Fill in `{n('client_id')}` and `{n('client_secret')}` from your APS app.")
    if mode in ("3lo", "mixed"):
        steps.append(
            f"Register `{n('callback_url')}` as a callback URL on the APS app, "
            "then use Get New Access Token on the collection's Authorization tab."
        )
    if mode == "bearer_only":
        steps.append(f"Paste a token into `{n('access_token')}`.")
    if ctx.derived:
        steps.append(
            "Enter account, hub and project IDs as you have them, with or without the `b.` prefix; "
            "the collection works out the form each request needs."
        )
    if path_names:
        steps.append(
            "Fill in the IDs the requests use: " + ", ".join(f"`{x}`" for x in path_names) + "."
        )
    return "\n".join(f"{i}. {s}" for i, s in enumerate(steps, 1))


def build(
    spec: CollectionSpec,
    documents: dict[str, dict[str, Any]],
    *,
    collection_key: str | None = None,
) -> BuildResult:
    """``documents`` maps ``page_id`` to the stored model of each page's current version."""
    key = collection_key or slugify(spec.name)
    ctx = Context()
    apply_overrides(ctx, spec.variables)

    chosen: list[tuple[Any, PageDocument]] = []
    missing: list[str] = []
    for item in spec.items:
        raw = documents.get(item.page_id)
        if raw is None:
            missing.append(item.page_id)
            continue
        try:
            doc = PageDocument.model_validate(raw)
        except ValueError:
            ctx.warn(f"Page {item.page_id} could not be read and was left out")
            continue
        if doc.kind != PageKind.HTTP_REFERENCE or doc.endpoint is None or not method_of(doc):
            ctx.warn(f"'{doc.display_name}' is not an HTTP endpoint and was left out")
            continue
        chosen.append((item, doc))
    if missing:
        ctx.warn(f"{len(missing)} selected page(s) no longer exist and were left out")
    if not chosen:
        raise BuildError(["Select at least one HTTP endpoint"])

    origins = Counter(o for _, d in chosen if (o := origin_of(d)))
    primary = (
        sorted(origins.items(), key=lambda kv: (-kv[1], kv[0]))[0][0] if origins else DEFAULT_ORIGIN
    )
    contexts = [
        (auth_mod.normalize_context(d.endpoint.auth_context), list(d.endpoint.scopes))  # type: ignore[union-attr]
        for _, d in chosen
    ]
    plan = auth_mod.plan_auth(contexts, spec.auth)
    for w in plan.warnings:
        ctx.warn(w)
    if (
        plan.mode != "none"
        and not (plan.scopes_2lo or plan.scopes_3lo)
        and plan.mode != "bearer_only"
    ):
        ctx.warn("The selected endpoints list no scopes; fill in the scopes variable yourself")

    ctx.define("base_url", value=primary, description="Server for the requests")
    if plan.mode not in ("none", "bearer_only"):
        ctx.define("auth_base_url", value=DEFAULT_ORIGIN, description="APS authentication server")
        ctx.define("client_id", description="Client ID of your APS app")
        ctx.define("client_secret", secret=True, description="Client secret of your APS app")
    if plan.uses_3lo:
        ctx.define("callback_url", value=CALLBACK_URL, description="Register it on your APS app")
        ctx.define(
            "scopes_3lo", value=" ".join(plan.scopes_3lo), description="Scopes for user tokens"
        )
    if plan.uses_2lo_script:
        ctx.define(
            "scopes_2lo", value=" ".join(plan.scopes_2lo), description="Scopes for app tokens"
        )
        ctx.define("token_expires_at", description="Set by the collection's token script")
    if plan.mode in ("2lo", "mixed", "bearer_only"):
        ctx.define("access_token", secret=True, description="Set by the token script or by you")

    tree = _Tree(key)
    requests = 0
    built_items: list[dict[str, Any]] = []
    for item, doc in chosen:
        name = (item.name or doc.display_name).strip() or doc.display_name
        built = build_item(doc, ctx, primary, plan, name)
        built["id"] = _uid(key, item.page_id)
        tree.add(_folder_path(doc, spec.folder_strategy, item.folder), built)
        built_items.append(built)
        requests += 1

    chained = chain_mod.apply(built_items, ctx) if spec.chain_ids else []

    # The IDs the user fills in: what the path variables point at, but not the derived forms,
    # which the collection's script sets from the one ID that was entered.
    referenced = {
        v["value"].strip("{}")
        for node in _walk_items(tree.root)
        for v in node["request"]["url"].get("variable", [])
    }
    derived = {ctx.n(derived_name(c, f)) for c, forms in ctx.derived.items() for f in forms}
    path_names = sorted((referenced - derived) | {ctx.n(c) for c in ctx.derived})
    rows = finalize(ctx)
    description = "\n\n".join(
        p
        for p in (
            spec.description.strip(),
            "## Setup\n" + _setup_notes(plan.mode, path_names, ctx),
        )
        if p
    )

    collection: dict[str, Any] = {
        "info": {
            "_postman_id": _uid(key, "collection"),
            "name": spec.name,
            "description": description,
            "schema": SCHEMA_URL,
        },
        "item": tree.root,
    }
    if plan.mode == "none":
        collection["auth"] = {"type": "noauth"}
    elif plan.mode == "3lo":
        collection["auth"] = auth_mod.oauth2_block(ctx.n)
    else:
        collection["auth"] = auth_mod.bearer_block(ctx.n)
    script: list[str] = []
    if ctx.derived:
        script += id_script(ctx.derived, ctx.n)
    if plan.uses_2lo_script:
        script += auth_mod.two_legged_script(ctx.n)
    if script:
        collection["event"] = [
            {"listen": "prerequest", "script": {"type": "text/javascript", "exec": script}}
        ]

    environment = {
        "id": _uid(key, "environment"),
        "name": f"{spec.name} environment",
        "values": [
            {
                "key": name,
                "value": info.value,
                "type": "secret" if info.secret else "default",
                "enabled": True,
            }
            for name, info in rows
        ],
        "_postman_variable_scope": "environment",
    }

    undefined = undefined_references(collection, {name for name, _ in rows})
    if undefined:
        raise BuildError([f"The variable '{u}' is used but not defined" for u in undefined])

    return BuildResult(
        collection=collection,
        environment=environment,
        warnings=ctx.warnings,
        missing=missing,
        summary={
            "requests": requests,
            "folders": tree.folders,
            "auth_mode": plan.mode,
            "scopes_2lo": plan.scopes_2lo,
            "scopes_3lo": plan.scopes_3lo,
            "chained": chained,
            "variables": [
                {
                    "name": name,
                    "value": info.value,
                    "secret": info.secret,
                    "description": info.description,
                    "used_by": info.used_by,
                    "custom": info.custom,
                }
                for name, info in rows
            ],
        },
    )


def _walk_items(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for node in items:
        if "item" in node:
            out.extend(_walk_items(node["item"]))
        else:
            out.append(node)
    return out
