from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .models import RepairRequest, RepairResult
from .repair import (
    INTERNAL_LANGUAGES,
    MAX_INPUT_BYTES,
    SUPPORTED_LANGUAGES,
    detect_indentation,
    detect_language,
    normalize_indent_options,
    normalize_language,
    repair_code,
)

app = FastAPI(
    title="CodeAlign API",
    description="Repair-focused indentation recovery for damaged pasted code. Submitted code is never executed or stored.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5177",
        "http://127.0.0.1:5177",
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "CodeAlign API"}


def format_indent_reason(indent_style: str, indent_size: int) -> str:
    return "tabs" if indent_style == "tabs" else f"{indent_size} spaces"


@app.post("/repair", response_model=RepairResult)
def repair(request: RepairRequest) -> RepairResult:
    if len(request.code.encode("utf-8")) > MAX_INPUT_BYTES:
        raise HTTPException(status_code=413, detail="Input exceeded maximum supported size.")

    detection_warnings: list[str] = []
    if request.language:
        language = normalize_language(request.language)
        if language not in SUPPORTED_LANGUAGES:
            raise HTTPException(status_code=400, detail="Unsupported language.")
        language_confidence = 100
        language_reason = f"Manual language override: {language}."
    else:
        language_detection = detect_language(request.code)
        language = language_detection.language
        language_confidence = language_detection.confidence
        language_reason = language_detection.reason
        if language_detection.uncertain:
            detection_warnings.append("Language detection is uncertain. Repair was applied using generic indentation rules.")

    if request.indent_style is not None or request.indent_size is not None:
        style = request.indent_style or "spaces"
        size = request.indent_size if request.indent_size is not None else (1 if style == "tabs" else 4)
        try:
            indent_style, indent_size = normalize_indent_options(style, size)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        indentation_confidence = 100
        indentation_reason = f"Manual indentation override: {format_indent_reason(indent_style, indent_size)}."
    else:
        indentation_detection = detect_indentation(request.code, language)
        indent_style = indentation_detection.indent_style
        indent_size = indentation_detection.indent_size
        indentation_confidence = indentation_detection.confidence
        indentation_reason = indentation_detection.reason

    if language not in INTERNAL_LANGUAGES:
        raise HTTPException(status_code=400, detail="Unsupported language.")

    return repair_code(
        request.code,
        language,
        indent_style,
        indent_size,
        language_confidence=language_confidence,
        language_detection_reason=language_reason,
        indentation_confidence=indentation_confidence,
        indentation_detection_reason=indentation_reason,
        extra_warnings=detection_warnings,
    )
