"""Deck export and optional Postman pairing zip (C4)."""

from __future__ import annotations

import io
import zipfile
from typing import Any

from apiripple.coaching.models import CoachingDeckProject
from apiripple.coaching.renderer import render_deck_bytes
from apiripple.coaching.repo import CoachingRepo
from apiripple.postman import build, serialize
from apiripple.postman.export import file_names
from apiripple.postman.models import CollectionSpec, ItemSpec, VariableSpec
from apiripple.postman.repo import PostmanRepo


def export_pptx(
    repo: CoachingRepo,
    project: CoachingDeckProject,
) -> tuple[bytes, str, list[dict[str, Any]]]:
    if project.template_profile_id is None:
        raise ValueError("Choose a template profile before export.")
    template = repo.get_template(project.template_profile_id)
    if template is None:
        raise FileNotFoundError("Template profile not found")
    inventory = repo.inventory_for(project.template_profile_id)
    template_bytes = repo.template_bytes(project.template_profile_id)
    pptx_bytes, result = render_deck_bytes(
        template_bytes,
        slides=project.outline,
        role_mapping=template.role_mapping,
        inventory=inventory,
    )
    safe_name = "".join(c if c.isalnum() or c in " -_" else "_" for c in project.name).strip()
    file_name = f"{safe_name or 'coaching-deck'}.pptx"
    warnings = [w.model_dump(mode="json") for w in result.warnings]
    return pptx_bytes, file_name, warnings


def export_zip_bundle(
    repo: CoachingRepo,
    project: CoachingDeckProject,
) -> tuple[bytes, str]:
    pptx_bytes, pptx_name, _warnings = export_pptx(repo, project)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(pptx_name, pptx_bytes)
        collection_id = project.brief.postman_collection_id
        if collection_id is not None:
            postman = PostmanRepo(repo.store)
            found = postman.get(collection_id)
            if found:
                items = [ItemSpec.model_validate(i) for i in found["items"]]
                raw_vars = found.get("variables") or []
                variables = [VariableSpec.model_validate(v) for v in raw_vars]
                spec = CollectionSpec(
                    name=found["name"],
                    description=found.get("description", ""),
                    items=items,
                    folder_strategy=found.get("folder_strategy", "by_api_resource"),
                    auth=found.get("auth", "auto"),
                    chain_ids=bool(found.get("chain_ids", False)),
                    variables=variables,
                )
                documents = postman.documents([i.page_id for i in items])
                built = build(spec, documents, collection_key=f"collection-{collection_id}")
                coll_name, env_name, _zip = file_names(spec.name)
                zf.writestr(coll_name, serialize(built.collection))
                if built.environment:
                    zf.writestr(env_name, serialize(built.environment))
    zip_name = pptx_name.replace(".pptx", "") + "-bundle.zip"
    return buf.getvalue(), zip_name