"""Postman collection generation from selected API pages (v4 A9, docs/plan/v4/37)."""

from apiripple.postman.builder import BuildError, BuildResult, build
from apiripple.postman.export import package_zip, serialize, slugify
from apiripple.postman.models import CollectionSpec, ItemSpec, VariableSpec

__all__ = [
    "BuildError",
    "BuildResult",
    "CollectionSpec",
    "ItemSpec",
    "VariableSpec",
    "build",
    "package_zip",
    "serialize",
    "slugify",
]
