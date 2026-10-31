"""What a user saves: the selection and the settings, never a secret value."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

MAX_ITEMS = 1000
NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_.\-]*$")
# Always secret: the API refuses a value for these, and the export never carries one.
ALWAYS_SECRET = frozenset({"client_secret", "access_token"})

FolderStrategy = Literal["by_api_resource", "by_api", "flat"]
AuthMode = Literal["auto", "2lo", "3lo", "bearer_only"]


class ItemSpec(BaseModel):
    page_id: str = Field(min_length=1, max_length=200)
    folder: str | None = Field(default=None, max_length=200)  # "A/B" makes a nested folder
    name: str | None = Field(default=None, max_length=200)


class VariableSpec(BaseModel):
    """Overrides a generated variable, or adds a custom one when the name is not generated."""

    name: str
    value: str = Field(default="", max_length=2000)
    secret: bool = False
    description: str = Field(default="", max_length=500)
    rename_to: str | None = None

    @field_validator("name", "rename_to")
    @classmethod
    def _identifier(cls, value: str | None) -> str | None:
        if value is not None and not NAME_RE.match(value):
            raise ValueError(
                f"'{value}' is not a valid variable name (letters, digits, _ . - ; no spaces)"
            )
        return value

    @model_validator(mode="after")
    def _no_secret_value(self) -> VariableSpec:
        if (self.secret or self.name in ALWAYS_SECRET) and self.value:
            raise ValueError(
                f"'{self.name}' is a secret: leave its value empty and enter it in Postman"
            )
        return self


class CollectionSpec(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=4000)
    folder_strategy: FolderStrategy = "by_api_resource"
    auth: AuthMode = "auto"
    chain_ids: bool = False  # set IDs from list and create responses for later requests
    variables: list[VariableSpec] = Field(default_factory=list, max_length=200)
    items: list[ItemSpec] = Field(default_factory=list, max_length=MAX_ITEMS)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("The collection needs a name")
        return value

    @model_validator(mode="after")
    def _unique_items(self) -> CollectionSpec:
        ids = [i.page_id for i in self.items]
        if len(ids) != len(set(ids)):
            raise ValueError("An endpoint is selected more than once")
        return self
