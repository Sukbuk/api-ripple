"""Safe template upload, zip import, and layout inventory (C2)."""

from __future__ import annotations

import hashlib
import io
import zipfile
from pathlib import Path, PurePosixPath

from pptx import Presentation
from pptx.enum.shapes import PP_PLACEHOLDER

from apiripple.coaching.models import (
    LayoutDescriptor,
    LayoutInventory,
    LayoutPlaceholder,
    default_role_mapping,
)

MAX_UPLOAD_BYTES = 64 * 1024 * 1024
MAX_ZIP_EXPANDED_BYTES = 128 * 1024 * 1024
MAX_ZIP_MEMBERS = 2000
SUPPORTED_SUFFIXES = frozenset({".pptx", ".potx"})
FORBIDDEN_ZIP_PARTS = frozenset(
    {"vbaProject.bin", "vbaData.xml", "vbaProjectSignature.bin", "vbaProjectSignatureAgile.bin"}
)


class TemplateImportError(ValueError):
    pass


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _reject_legacy_ppt(name: str) -> None:
    lower = name.lower()
    if lower.endswith(".ppt") and not lower.endswith(".pptx"):
        raise TemplateImportError(
            "Legacy .ppt files are not supported. Save the presentation as .pptx or .potx first."
        )


def _safe_zip_member(name: str) -> bool:
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts:
        return False
    return True


def _read_zip_presentation(data: bytes) -> tuple[bytes, str, str]:
    expanded = 0
    with io.BytesIO(data) as buf:
        try:
            zf = zipfile.ZipFile(buf)
        except zipfile.BadZipFile as exc:
            raise TemplateImportError("The archive is not a valid zip file.") from exc
        members = [i for i in zf.infolist() if not i.is_dir()]
        if len(members) > MAX_ZIP_MEMBERS:
            raise TemplateImportError("The archive has too many files.")
        candidates: list[tuple[str, bytes]] = []
        for info in members:
            if not _safe_zip_member(info.filename):
                raise TemplateImportError(f"Unsafe path in archive: {info.filename}")
            part = PurePosixPath(info.filename).name
            if part in FORBIDDEN_ZIP_PARTS:
                raise TemplateImportError("Macro-enabled presentations are not supported.")
            expanded += info.file_size
            if expanded > MAX_ZIP_EXPANDED_BYTES:
                raise TemplateImportError("The archive expands to more than the allowed size.")
            lower = info.filename.lower()
            if lower.endswith(".pptx") or lower.endswith(".potx"):
                candidates.append((info.filename, zf.read(info.filename)))
        if not candidates:
            raise TemplateImportError(
                "The zip archive must contain exactly one .pptx or .potx presentation."
            )
        if len(candidates) > 1:
            raise TemplateImportError(
                "The zip archive must contain only one presentation file (.pptx or .potx)."
            )
        name, payload = candidates[0]
        fmt = ".potx" if name.lower().endswith(".potx") else ".pptx"
        return payload, name, fmt.lstrip(".")


def normalize_upload(filename: str, data: bytes) -> tuple[bytes, str, str]:
    _reject_legacy_ppt(filename)
    if len(data) > MAX_UPLOAD_BYTES:
        raise TemplateImportError(
            f"The file exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MiB upload limit."
        )
    lower = filename.lower()
    if lower.endswith(".zip"):
        return _read_zip_presentation(data)
    for suffix in SUPPORTED_SUFFIXES:
        if lower.endswith(suffix):
            fmt = suffix.lstrip(".")
            if b"vbaProject.bin" in data:
                raise TemplateImportError("Macro-enabled presentations are not supported.")
            return data, filename, fmt
    raise TemplateImportError(
        "Upload a .pptx, .potx, or .zip archive containing a single presentation file."
    )


def _placeholder_type(shape) -> str:
    try:
        ph = shape.placeholder_format
        kind = ph.type
        if kind == PP_PLACEHOLDER.TITLE:
            return "title"
        if kind == PP_PLACEHOLDER.CENTER_TITLE:
            return "center_title"
        if kind == PP_PLACEHOLDER.SUBTITLE:
            return "subtitle"
        if kind == PP_PLACEHOLDER.BODY:
            return "body"
        if kind == PP_PLACEHOLDER.OBJECT:
            return "object"
        return str(int(kind))
    except (AttributeError, ValueError):
        return "unknown"


def inventory_from_presentation(prs: Presentation) -> tuple[LayoutInventory, list[str]]:
    warnings: list[str] = []
    layouts: list[LayoutDescriptor] = []
    for index, layout in enumerate(prs.slide_layouts):
        placeholders: list[LayoutPlaceholder] = []
        for shape in layout.placeholders:
            placeholders.append(
                LayoutPlaceholder(
                    idx=shape.placeholder_format.idx,
                    type=_placeholder_type(shape),
                    name=(shape.name or ""),
                )
            )
        layouts.append(LayoutDescriptor(index=index, name=layout.name, placeholders=placeholders))
    inv = LayoutInventory(
        slide_width_emu=int(prs.slide_width),
        slide_height_emu=int(prs.slide_height),
        layouts=layouts,
    )
    ratio = inv.slide_width_emu / max(inv.slide_height_emu, 1)
    if abs(ratio - (16 / 9)) > 0.05:
        warnings.append("Template slide size is not 16:9; visual fit may vary.")
    return inv, warnings


def load_presentation_bytes(data: bytes) -> Presentation:
    with io.BytesIO(data) as buf:
        try:
            return Presentation(buf)
        except Exception as exc:  # noqa: BLE001 — OOXML parse errors vary by library
            raise TemplateImportError("The file is not a readable PowerPoint package.") from exc


def inspect_template_bytes(data: bytes) -> tuple[LayoutInventory, list[str], str]:
    digest = _sha256(data)
    prs = load_presentation_bytes(data)
    inv, warnings = inventory_from_presentation(prs)
    default_role_mapping(inv)  # validate hints do not crash
    return inv, warnings, digest


def write_template_file(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)