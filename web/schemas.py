"""Request bodies of the MedCrypt web API.

Files travel as base64 inside JSON so that the server never uses multipart
spooling, which would write uploads larger than 1 MB to a temporary file.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

MAX_FILE_NAME = 255


class FilePayload(BaseModel):
    """One uploaded file: its display name and base64-encoded bytes."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(default="upload", max_length=MAX_FILE_NAME)
    data_b64: str = Field(min_length=1)


class InspectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: FilePayload


class EncodeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: FilePayload
    expertise: dict[str, Any]
    password: str = Field(min_length=1, max_length=1_024)
    mask_approved: bool = False


class DecodeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    file: FilePayload
    password: str = Field(min_length=1, max_length=1_024)


class EvaluateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source: Literal["synthetic", "files"] = "synthetic"
    count: int = Field(default=6, ge=2, le=40)
    size: Literal[256, 512, 1024] = 512
    seed: int = Field(default=2026, ge=0, le=999_999)
    include_max: bool = False
    files: list[FilePayload] = Field(default_factory=list, max_length=20)
