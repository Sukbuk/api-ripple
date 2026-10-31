"""Validate and preview a source before it exists (UX4-6 step 3).

Nothing is saved. The preview reads each target once through a client that may only reach the
hosts the user has consented to, and reports what the source would contain: how many documents,
a few titles, and which hosts still need consent. A host that is not consented is never fetched.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import httpx

from apiripple.adapters.base import SourceContext
from apiripple.adapters.registry import get_adapter, list_adapter_kinds
from apiripple.config import Settings
from apiripple.fetch.client import FetchClient
from apiripple.registry.repo import RegistryError
from apiripple.registry.spec import SourceSpec
from apiripple.registry.urls import (
    HostNotAllowedError,
    UnsafeUrlError,
    canonicalize_url,
    host_allowed,
    host_of,
    validate_allowed_host,
)

MAX_TARGETS = 5
SAMPLE_TITLES = 8


@dataclass
class PreviewResult:
    ok: bool = False
    candidates: int = 0
    samples: list[str] = field(default_factory=list)
    hosts_required: list[str] = field(default_factory=list)
    hosts_allowed: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    targets_checked: int = 0


def _hosts_in(adapter_config: dict[str, Any], targets: list[dict[str, str]]) -> list[str]:
    hosts: set[str] = set()
    for value in adapter_config.values():
        if isinstance(value, str) and value.startswith(("http://", "https://")):
            hosts.add(host_of(value))
    for target in targets:
        hosts.add(host_of(target["url"]))
    return sorted(hosts)


async def preview_source(
    settings: Settings,
    *,
    adapter: str,
    adapter_config: dict[str, Any],
    targets: list[dict[str, str]],
    allowed_hosts: list[str],
    transport: httpx.AsyncBaseTransport | None = None,
) -> PreviewResult:
    result = PreviewResult()
    if adapter not in list_adapter_kinds():
        raise RegistryError(f"Unknown adapter: {adapter}")
    impl = get_adapter(adapter)
    if not targets:
        result.issues.append("Add at least one target.")
        return result
    if len(targets) > min(MAX_TARGETS, impl.capabilities.max_targets):
        raise RegistryError(f"A preview reads at most {MAX_TARGETS} targets")
    for target in targets:
        if target.get("role") not in impl.target_roles:
            raise RegistryError(f"Role must be one of: {', '.join(impl.target_roles)}")
        canonicalize_url(target["url"])  # raises UnsafeUrlError for credentials, private hosts, ...
    consented = sorted({validate_allowed_host(h) for h in allowed_hosts})
    needed = _hosts_in(adapter_config, targets)
    result.hosts_allowed = consented
    result.hosts_required = [h for h in needed if not host_allowed(h, consented)]

    spec = SourceSpec(
        id="preview",
        domain_id="preview",
        display_name="Preview",
        adapter=adapter,
        domain_folder="Preview",
        subfolder="Preview",
        adapter_config=adapter_config,
        allowed_hosts=tuple(consented),
        targets=tuple(
            {"role": t["role"], "url": t["url"], "label": "", "enabled": True} for t in targets
        ),
    )
    result.issues.extend(
        f"{i.field}: {i.message}" for i in impl.validate(spec) if i.level == "error"
    )
    if result.hosts_required:
        result.issues.append(
            "Allow these hosts to read the targets: " + ", ".join(result.hosts_required)
        )
    if result.issues:
        return result

    client = FetchClient(
        user_agent=settings.user_agent,
        max_concurrency=2,
        requests_per_second=2.0,
        max_retries=1,
        policy=impl.fetch_policy(spec),
        transport=transport,
    )
    try:
        ctx = SourceContext(spec=spec, settings=settings, client=client)
        found = await impl.discover(ctx, impl.resolve(ctx))
    except (HostNotAllowedError, UnsafeUrlError) as exc:
        result.issues.append(str(exc))
        return result
    finally:
        await client.aclose()
    result.targets_checked = len(targets)
    result.candidates = len(found.artifacts)
    result.samples = [p.display_name for p in found.artifacts[:SAMPLE_TITLES]]
    if found.failures:
        result.issues.extend(f"{failure} (could not be read)" for failure in found.failures[:3])
    elif not found.artifacts and not impl.capabilities.empty_ok:
        result.issues.append("The targets were read but contain no documents.")
    result.ok = not result.issues
    return result
