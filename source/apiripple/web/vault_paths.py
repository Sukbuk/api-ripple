from __future__ import annotations

from pathlib import Path

from fastapi import HTTPException

from apiripple.vault.policy import VaultPolicyError, validate_path_segments


def safe_vault_relative(rel: str) -> str:
    cleaned = rel.strip().replace("\\", "/").lstrip("/")
    if not cleaned:
        return ""
    parts = [p for p in cleaned.split("/") if p and p != "."]
    for part in parts:
        if part == "..":
            raise HTTPException(status_code=400, detail="Invalid path")
    try:
        validate_path_segments("/".join(parts))
    except VaultPolicyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return "/".join(parts)


def resolve_vault_path(vault_root: Path, rel: str) -> Path:
    rel_norm = safe_vault_relative(rel)
    root = vault_root.resolve()
    target = (root / rel_norm).resolve() if rel_norm else root
    try:
        target.relative_to(root)
    except ValueError:
        raise HTTPException(status_code=400, detail="Path outside vault") from None
    return target
