from typing import Literal

from pydantic import BaseModel, Field, field_validator


SUPPORTED_LANGUAGE_INPUTS = {
    "python",
    "py",
    "javascript",
    "js",
    "typescript",
    "ts",
    "java",
    "c",
    "cpp",
    "c++",
    "cc",
    "csharp",
    "c#",
    "cs",
    "html",
    "xml",
    "json",
}


class RepairRequest(BaseModel):
    code: str = Field(..., description="Pasted code to repair. Code is never executed or stored.")
    language: str | None = Field(default=None, description="Optional manual language override.")
    indent_style: Literal["spaces", "tabs"] | None = Field(
        default=None,
        description="Optional manual indentation override: spaces or tabs.",
    )
    indent_size: int | None = Field(
        default=None,
        ge=1,
        le=8,
        description="Optional manual indentation size for spaces.",
    )

    @field_validator("code")
    @classmethod
    def code_must_not_be_empty(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("Code input cannot be empty.")
        return value

    @field_validator("language")
    @classmethod
    def language_must_be_supported(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip().lower()
        if normalized not in SUPPORTED_LANGUAGE_INPUTS:
            raise ValueError("Unsupported language.")
        return normalized


class RepairResult(BaseModel):
    language: str
    detected_language: str
    language_confidence: int
    language_detection_reason: str
    indent_style: str
    indent_size: int
    indentation_confidence: int
    indentation_detection_reason: str
    original_line_count: int
    repaired_line_count: int
    lines_changed: int
    confidence: int
    ambiguous_blocks: int
    warnings: list[str]
    summary: list[str]
    repaired_code: str
