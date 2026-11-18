"""SQLite + disk storage for template profiles and saved deck projects (C2)."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from apiripple.coaching.models import (
    CoachingBrief,
    CoachingDeckProject,
    LayoutInventory,
    RoleMapping,
    SlideContent,
    TemplateProfileSummary,
    default_role_mapping,
)
from apiripple.coaching.paths import template_dir, template_file_path
from apiripple.coaching.template_io import write_template_file
from apiripple.config import Settings
from apiripple.store.db import Store, utc_now_iso


class DuplicateName(ValueError):
    pass


class CoachingRepo:
    def __init__(self, store: Store, settings: Settings) -> None:
        self.store = store
        self.settings = settings

    def list_templates(self) -> list[TemplateProfileSummary]:
        with self.store.connect() as conn:
            rows = conn.execute(
                "SELECT id, name, description, original_name, format, inventory_json, "
                "role_mapping_json, warnings_json, created_at, updated_at "
                "FROM coaching_template_profiles ORDER BY name COLLATE NOCASE"
            ).fetchall()
        return [self._template_row(r) for r in rows]

    def get_template(self, profile_id: int) -> TemplateProfileSummary | None:
        with self.store.connect() as conn:
            row = conn.execute(
                "SELECT id, name, description, original_name, format, inventory_json, "
                "role_mapping_json, warnings_json, created_at, updated_at "
                "FROM coaching_template_profiles WHERE id = ?",
                (profile_id,),
            ).fetchone()
        return self._template_row(row) if row else None

    def template_bytes(self, profile_id: int) -> bytes:
        with self.store.connect() as conn:
            row = conn.execute(
                "SELECT storage_rel FROM coaching_template_profiles WHERE id = ?",
                (profile_id,),
            ).fetchone()
        if row is None:
            raise FileNotFoundError("Template profile not found")
        path = template_file_path(self.settings, profile_id, rel=row["storage_rel"])
        return path.read_bytes()

    def inventory_for(self, profile_id: int) -> LayoutInventory:
        with self.store.connect() as conn:
            row = conn.execute(
                "SELECT inventory_json FROM coaching_template_profiles WHERE id = ?",
                (profile_id,),
            ).fetchone()
        if row is None:
            raise FileNotFoundError("Template profile not found")
        return LayoutInventory.model_validate(json.loads(row["inventory_json"]))

    def create_template(
        self,
        *,
        name: str,
        description: str,
        original_name: str,
        fmt: str,
        file_sha256: str,
        inventory: LayoutInventory,
        warnings: list[str],
        data: bytes,
    ) -> TemplateProfileSummary:
        role_mapping = default_role_mapping(inventory)
        now = utc_now_iso()
        try:
            with self.store.connect() as conn:
                cur = conn.execute(
                    "INSERT INTO coaching_template_profiles "
                    "(name, description, original_name, storage_rel, file_sha256, format, "
                    "inventory_json, role_mapping_json, slide_width_emu, slide_height_emu, "
                    "warnings_json, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        name,
                        description,
                        original_name,
                        "original.pptx",
                        file_sha256,
                        fmt,
                        json.dumps(inventory.model_dump(mode="json")),
                        json.dumps(
                            {
                                k.value if hasattr(k, "value") else k: v
                                for k, v in role_mapping.roles.items()
                            }
                        ),
                        inventory.slide_width_emu,
                        inventory.slide_height_emu,
                        json.dumps(warnings),
                        now,
                        now,
                    ),
                )
                profile_id = int(cur.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise DuplicateName(f"A template profile named '{name}' already exists") from exc
        dest = template_file_path(self.settings, profile_id, rel="original.pptx")
        write_template_file(dest, data)
        found = self.get_template(profile_id)
        assert found is not None
        return found

    def update_template_mapping(
        self, profile_id: int, mapping: RoleMapping
    ) -> TemplateProfileSummary:
        payload = {k.value: v for k, v in mapping.roles.items()}
        with self.store.connect() as conn:
            cur = conn.execute(
                "UPDATE coaching_template_profiles SET role_mapping_json = ?, updated_at = ? "
                "WHERE id = ?",
                (json.dumps(payload), utc_now_iso(), profile_id),
            )
            if cur.rowcount == 0:
                raise FileNotFoundError("Template profile not found")
        found = self.get_template(profile_id)
        assert found is not None
        return found

    def delete_template(self, profile_id: int) -> bool:
        with self.store.connect() as conn:
            cur = conn.execute(
                "DELETE FROM coaching_template_profiles WHERE id = ?", (profile_id,)
            )
            deleted = cur.rowcount > 0
        if deleted:
            folder = template_dir(self.settings, profile_id)
            if folder.is_dir():
                for child in folder.iterdir():
                    if child.is_file():
                        child.unlink()
                folder.rmdir()
        return deleted

    def list_decks(self) -> list[dict[str, Any]]:
        with self.store.connect() as conn:
            rows = conn.execute(
                "SELECT id, name, template_profile_id, postman_collection_id, "
                "created_at, updated_at FROM coaching_decks ORDER BY updated_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def get_deck(self, deck_id: int) -> CoachingDeckProject | None:
        with self.store.connect() as conn:
            row = conn.execute("SELECT * FROM coaching_decks WHERE id = ?", (deck_id,)).fetchone()
        if row is None:
            return None
        brief = CoachingBrief.model_validate(json.loads(row["brief_json"]))
        outline = [SlideContent.model_validate(s) for s in json.loads(row["outline_json"])]
        return CoachingDeckProject(
            id=row["id"],
            name=row["name"],
            brief=brief,
            outline=outline,
            template_profile_id=row["template_profile_id"],
        )

    def save_deck(self, project: CoachingDeckProject) -> CoachingDeckProject:
        now = utc_now_iso()
        brief_json = json.dumps(project.brief.model_dump(mode="json"))
        outline_json = json.dumps([s.model_dump(mode="json") for s in project.outline])
        with self.store.connect() as conn:
            if project.id is None:
                cur = conn.execute(
                    "INSERT INTO coaching_decks "
                    "(name, brief_json, outline_json, template_profile_id, "
                    "postman_collection_id, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        project.name,
                        brief_json,
                        outline_json,
                        project.template_profile_id,
                        project.brief.postman_collection_id,
                        now,
                        now,
                    ),
                )
                deck_id = int(cur.lastrowid)
            else:
                conn.execute(
                    "UPDATE coaching_decks SET name = ?, brief_json = ?, outline_json = ?, "
                    "template_profile_id = ?, postman_collection_id = ?, updated_at = ? "
                    "WHERE id = ?",
                    (
                        project.name,
                        brief_json,
                        outline_json,
                        project.template_profile_id,
                        project.brief.postman_collection_id,
                        now,
                        project.id,
                    ),
                )
                deck_id = project.id
        saved = self.get_deck(deck_id)
        assert saved is not None
        return saved

    def delete_deck(self, deck_id: int) -> bool:
        with self.store.connect() as conn:
            cur = conn.execute("DELETE FROM coaching_decks WHERE id = ?", (deck_id,))
            return cur.rowcount > 0

    @staticmethod
    def _template_row(row: sqlite3.Row) -> TemplateProfileSummary:
        inventory = LayoutInventory.model_validate(json.loads(row["inventory_json"]))
        raw_map = json.loads(row["role_mapping_json"] or "{}")
        from apiripple.coaching.models import SlideRole

        roles: dict[SlideRole, int] = {}
        for key, value in raw_map.items():
            try:
                roles[SlideRole(key)] = int(value)
            except (ValueError, KeyError):
                continue
        return TemplateProfileSummary(
            id=row["id"],
            name=row["name"],
            description=row["description"] or "",
            original_name=row["original_name"],
            format=row["format"],
            layout_count=len(inventory.layouts),
            role_mapping=RoleMapping(roles=roles),
            warnings=json.loads(row["warnings_json"] or "[]"),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )