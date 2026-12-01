"""The ``cms_preview`` and ``cms_push`` job bodies.

Drive the tool, stream progress to the reporter, and record the outcome in the audit log.
"""

from __future__ import annotations

from typing import Any

from apiripple.cms import runner
from apiripple.cms.repo import CmsPipelineRepo, now_iso
from apiripple.cms.runner import HydrationToolError
from apiripple.config import get_settings
from apiripple.web.progress import JobCancelled, ProgressReporter

PREVIEW_TIMEOUT_S = 600  # 10 minutes: produce, verify, stage
PUSH_TIMEOUT_S = 300  # 5 minutes: verify, apply, finalize

# The tool's binding refusals are not failures of ours; they mean "preview no longer matches".
_REFUSAL_CODES = frozenset({"CMS_CHANGED_SINCE_PREVIEW", "CMS_BUNDLE_CHANGED"})


def run_cms_job(
    *,
    kind: str,
    params: dict[str, Any],
    reporter: ProgressReporter,
    store: Any,
    actor: str = "ui",
) -> dict[str, Any]:
    """Run a preview or push and record it.

    Returns the tool's result; re-raises on failure or cancellation.
    """
    settings = get_settings()
    repo = CmsPipelineRepo(store)
    audit_kind = "preview" if kind == "cms_preview" else "push"
    started = now_iso()

    tool = runner.resolve_tool(settings)
    runner.handshake(tool.node, tool.cli)
    env = tool.env()

    try:
        if kind == "cms_preview":
            run = runner.run(
                runner.preview_argv(tool), env=env, reporter=reporter, timeout_s=PREVIEW_TIMEOUT_S
            )
        elif kind == "cms_push":
            run = runner.run(
                runner.push_argv(
                    tool,
                    expect_manifest=params.get("expect_manifest"),
                    expect_cms=params.get("expect_cms"),
                ),
                env=env,
                reporter=reporter,
                timeout_s=PUSH_TIMEOUT_S,
            )
        else:  # pragma: no cover - guarded by the allow-list
            raise ValueError(f"Unknown CMS job kind: {kind}")
    except JobCancelled:
        repo.record(
            kind=audit_kind,
            status="cancelled",
            started_at=started,
            finished_at=now_iso(),
            actor=actor,
        )
        raise
    except HydrationToolError as exc:
        status = "refused" if exc.code in _REFUSAL_CODES else "failed"
        repo.record(
            kind=audit_kind,
            status=status,
            started_at=started,
            finished_at=now_iso(),
            actor=actor,
            error_code=exc.code,
            error_message=str(exc),
        )
        raise

    result = run.result
    bundle = result.get("bundle", {})
    diff = result.get("diff", {})
    repo.record(
        kind=audit_kind,
        status="completed",
        started_at=started,
        finished_at=now_iso(),
        actor=actor,
        bundle_run_id=bundle.get("runId"),
        manifest_sha256=bundle.get("manifestSha256"),
        cms_fingerprint_after=result.get("cms", {}).get("fingerprint"),
        files_added=len(diff.get("added", [])),
        files_changed=len(diff.get("changed", [])),
        breaking_count=result.get("changes", {}).get("byRisk", {}).get("potential_breaking", 0),
        unmapped_count=len(result.get("reconciliation", {}).get("unmapped", [])),
        acknowledged=bool(params.get("acknowledge")),
        summary=result,
    )
    return result
