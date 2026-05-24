from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import reduce
from math import gcd

from .models import RepairResult

MAX_INPUT_BYTES = 1024 * 1024

LANGUAGE_ALIASES = {
    "python": "python",
    "py": "python",
    "javascript": "javascript",
    "js": "javascript",
    "typescript": "typescript",
    "ts": "typescript",
    "java": "java",
    "c": "c",
    "cpp": "cpp",
    "c++": "cpp",
    "cc": "cpp",
    "csharp": "csharp",
    "c#": "csharp",
    "cs": "csharp",
    "html": "html",
    "xml": "xml",
    "json": "json",
}

BRACE_LANGUAGES = {"javascript", "typescript", "java", "c", "cpp", "csharp"}
MARKUP_LANGUAGES = {"html", "xml"}
SUPPORTED_LANGUAGES = {"python", "json", *BRACE_LANGUAGES, *MARKUP_LANGUAGES}
INTERNAL_LANGUAGES = {*SUPPORTED_LANGUAGES, "plain"}

PYTHON_DEDENT_RE = re.compile(r"^(elif\b|else\b|except\b|finally\b)")
CASE_RE = re.compile(r"^(case\b.*:|default\s*:)")
TAG_RE = re.compile(r"^<\s*/?\s*([a-zA-Z][\w:.-]*)")
MARKUP_TOKEN_RE = re.compile(r"<!--.*?-->|<!\[CDATA\[.*?\]\]>|<[^>]+>|[^<]+", re.DOTALL)
HTML_VOID_ELEMENTS = {
    "area",
    "base",
    "br",
    "col",
    "embed",
    "hr",
    "img",
    "input",
    "link",
    "meta",
    "param",
    "source",
    "track",
    "wbr",
}


@dataclass
class RepairContext:
    language: str
    indent_style: str
    indent_size: int

    @property
    def indent_unit(self) -> str:
        return "\t" if self.indent_style == "tabs" else " " * self.indent_size


@dataclass
class LanguageDetection:
    language: str
    confidence: int
    reason: str
    uncertain: bool = False


@dataclass
class IndentationDetection:
    indent_style: str
    indent_size: int
    confidence: int
    reason: str


def normalize_language(language: str) -> str:
    return LANGUAGE_ALIASES.get(language.strip().lower(), "")


def normalize_indent_options(indent_style: str, indent_size: int) -> tuple[str, int]:
    style = indent_style.strip().lower()
    if style not in {"spaces", "tabs"}:
        raise ValueError("indent_style must be 'spaces' or 'tabs'.")
    if style == "tabs":
        return "tabs", 1
    if indent_size not in {2, 4}:
        raise ValueError("indent_size must be 2 or 4 when using spaces.")
    return "spaces", indent_size


def detect_language(code: str) -> LanguageDetection:
    stripped = code.strip()
    scores = {language: 0 for language in SUPPORTED_LANGUAGES}
    reasons: dict[str, list[str]] = {language: [] for language in SUPPORTED_LANGUAGES}

    def add(language: str, points: int, reason: str) -> None:
        scores[language] += points
        if reason not in reasons[language]:
            reasons[language].append(reason)

    if not stripped:
        return LanguageDetection("plain", 0, "No code was available for language detection.", True)

    if stripped[0] in "{[":
        add("json", 25, "Input starts with a JSON container.")
        try:
            json.loads(stripped)
        except json.JSONDecodeError:
            add("json", 35, "Input resembles JSON, but JSON parsing failed.")
        else:
            add("json", 70, "JSON parsed successfully.")

    if re.search(r"^\s*def\s+\w+\s*\(", code, re.MULTILINE):
        add("python", 35, "Found a Python function definition.")
    if re.search(r"^\s*class\s+\w+.*:\s*(#.*)?$", code, re.MULTILINE):
        add("python", 28, "Found a Python class block.")
    if re.search(r"^\s*from\s+\S+\s+import\s+\S+", code, re.MULTILINE):
        add("python", 28, "Found a Python from-import statement.")
    if re.search(r"^\s*import\s+[A-Za-z_][\w.]*", code, re.MULTILINE):
        add("python", 20, "Found a Python import statement.")
    if re.search(r"^\s*(if|for|while|with|try|except|finally|else|elif)\b.*:\s*(#.*)?$", code, re.MULTILINE):
        add("python", 32, "Found indentation-sensitive colon blocks.")
    if re.search(r"\bprint\s*\(", code):
        add("python", 15, "Found Python-style print calls.")

    if re.search(r"\bfunction\s+\w*\s*\(", code):
        add("javascript", 28, "Found a JavaScript function declaration.")
    if re.search(r"\b(const|let|var)\s+\w+", code):
        add("javascript", 24, "Found JavaScript variable declarations.")
    if "console.log" in code:
        add("javascript", 28, "Found console.log calls.")
    if "=>" in code:
        add("javascript", 22, "Found arrow functions.")
    if re.search(r"^\s*import\s+.+\s+from\s+['\"]", code, re.MULTILINE):
        add("javascript", 20, "Found ES module imports.")
        add("typescript", 14, "Found ES module imports.")
    if re.search(r"^\s*export\s+", code, re.MULTILINE):
        add("javascript", 16, "Found ES module exports.")
        add("typescript", 14, "Found ES module exports.")
    if re.search(r"^\s*interface\s+\w+", code, re.MULTILINE):
        add("typescript", 70, "interface declarations")
    if re.search(r"^\s*type\s+\w+\s*=", code, re.MULTILINE):
        add("typescript", 65, "type aliases")
    if re.search(r"\bReturnType\s*<\s*typeof\b", code):
        add("typescript", 55, "ReturnType usage")
    if re.search(r"\b(?:const|let|var)\s+\w+\s*:\s*[\w<>{}\[\]|'\" ]+", code):
        add("typescript", 45, "variable type annotations")
    if re.search(r"\([^)]*\b\w+\s*:\s*[\w<>{}\[\]|'\" ]+", code):
        add("typescript", 40, "function parameter type annotations")
    if re.search(r"^\s*(?:private|public|protected|readonly)\s+\w+\s*:\s*[\w<>{}\[\]|'\" ]+", code, re.MULTILINE):
        add("typescript", 40, "property type annotations")
    if re.search(r":\s*(?:string|number|boolean|unknown|any|void|never|Record<|Array<|\w+\[\])", code):
        add("typescript", 35, "primitive or array type annotations")
    if re.search(r"['\"][^'\"]+['\"]\s*\|\s*['\"][^'\"]+['\"]", code):
        add("typescript", 32, "union literal types")
    if "{" in code and ";" in code:
        add("javascript", 14, "Found braces and semicolons.")

    if re.search(r"\bpublic\s+class\s+\w+", code):
        add("java", 42, "Found a Java public class declaration.")
        add("csharp", 20, "Found a public class declaration.")
    if re.search(r"\bpublic\s+static\s+void\s+main\s*\(", code):
        add("java", 42, "Found a Java main method.")
    if "System.out.println" in code:
        add("java", 45, "Found System.out.println.")
    if re.search(r"^\s*package\s+[\w.]+;", code, re.MULTILINE):
        add("java", 26, "Found a Java package declaration.")
    if re.search(r"^\s*import\s+java\.", code, re.MULTILINE):
        add("java", 32, "Found java.* imports.")

    if re.search(r"^\s*#include\s*[<\"]", code, re.MULTILINE):
        add("c", 30, "Found C/C++ include directives.")
        add("cpp", 36, "Found C/C++ include directives.")
    if "std::" in code:
        add("cpp", 45, "Found std:: namespace usage.")
    if re.search(r"\b(cout|cin)\b", code):
        add("cpp", 32, "Found C++ stream usage.")
    if "using namespace std" in code:
        add("cpp", 40, "Found using namespace std.")
    if re.search(r"\bint\s+main\s*\(", code):
        add("c", 28, "Found int main.")
        add("cpp", 28, "Found int main.")
    if re.search(r"\bprintf\s*\(", code):
        add("c", 22, "Found C-style printf.")

    if re.search(r"^\s*using\s+System\b", code, re.MULTILINE):
        add("csharp", 42, "Found using System.")
    if re.search(r"^\s*namespace\s+\w+", code, re.MULTILINE):
        add("csharp", 24, "Found a C# namespace declaration.")
    if "Console.WriteLine" in code:
        add("csharp", 45, "Found Console.WriteLine.")
    if re.search(r"\bstatic\s+void\s+Main\s*\(", code):
        add("csharp", 36, "Found C# Main method.")

    tag_matches = re.findall(r"</?[A-Za-z][\w:.-]*(?:\s[^>]*)?>", code)
    closing_tag_count = len(re.findall(r"</[A-Za-z][\w:.-]*\s*>", code))
    html_tags = {"html", "body", "div", "main", "section", "span", "p", "h1", "head", "script", "style"}
    if stripped.startswith("<?xml"):
        add("xml", 75, "Found an XML declaration.")
    if tag_matches:
        tag_names = {match.strip("<>/ ").split()[0].split(":")[-1].lower() for match in tag_matches}
        if tag_names & html_tags:
            add("html", 58, "Found common HTML tags.")
        else:
            add("xml", 44, "Found repeated XML-like tags.")
        if closing_tag_count:
            add("html", 16, "Found closing tags.")
            add("xml", 16, "Found closing tags.")
    if re.search(r"<!doctype\s+html|<html\b|<body\b", code, re.IGNORECASE):
        add("html", 70, "Found HTML document structure.")

    priority = ["json", "html", "xml", "typescript", "javascript", "csharp", "java", "cpp", "c", "python"]
    language = max(priority, key=lambda item: (scores[item], -priority.index(item)))
    raw_score = scores[language]

    if raw_score < 40:
        return LanguageDetection(
            language="plain",
            confidence=max(15, min(39, raw_score)),
            reason="No strong language indicators found.",
            uncertain=True,
        )

    confidence = min(98, 45 + raw_score)
    if language == "typescript":
        reason = format_typescript_detection_reason(reasons[language])
    else:
        reason = "; ".join(reasons[language][:3])
    return LanguageDetection(language, confidence, reason, False)


def format_typescript_detection_reason(reasons: list[str]) -> str:
    if not reasons:
        return "Detected TypeScript from TypeScript-specific syntax."
    specific_reasons = [reason for reason in reasons if not reason.startswith("Found ES module")]
    indicators = ", ".join((specific_reasons or reasons)[:3])
    return f"Detected TypeScript from {indicators}."


def detect_indentation(code: str, language: str) -> IndentationDetection:
    tab_lines = 0
    space_widths: list[int] = []

    for line in code.splitlines():
        if not line.strip():
            continue
        leading = leading_whitespace(line)
        if not leading:
            continue
        if leading.startswith("\t"):
            tab_lines += 1
        if leading.startswith(" "):
            space_count = len(leading) - len(leading.lstrip(" "))
            if space_count:
                space_widths.append(space_count)

    evidence_count = tab_lines + len(space_widths)
    if evidence_count and tab_lines > len(space_widths):
        confidence = min(95, 60 + tab_lines * 8)
        return IndentationDetection("tabs", 1, confidence, "Most indented lines start with tabs.")

    if space_widths:
        common_width = reduce(gcd, space_widths)
        if common_width in {2, 4}:
            indent_size = common_width
        else:
            votes_2 = sum(1 for width in space_widths if width % 2 == 0)
            votes_4 = sum(1 for width in space_widths if width % 4 == 0)
            indent_size = 4 if votes_4 and votes_4 >= max(1, int(votes_2 * 0.75)) else 2
        confidence = min(95, 58 + len(space_widths) * 7)
        return IndentationDetection(
            "spaces",
            indent_size,
            confidence,
            f"Detected common leading-space indentation around {indent_size} spaces.",
        )

    if language == "python":
        return IndentationDetection("spaces", 4, 45, "No existing indentation found; defaulted to 4 spaces for Python.")
    if language in {"json", "html", "xml", "javascript", "typescript"}:
        return IndentationDetection("spaces", 2, 45, "No existing indentation found; defaulted to 2 spaces for this language.")
    return IndentationDetection("spaces", 4, 40, "No existing indentation found; defaulted to 4 spaces.")


def repair_code(
    code: str,
    language: str,
    indent_style: str,
    indent_size: int,
    language_confidence: int = 100,
    language_detection_reason: str = "Manual language override.",
    indentation_confidence: int = 100,
    indentation_detection_reason: str = "Manual indentation override.",
    extra_warnings: list[str] | None = None,
) -> RepairResult:
    context = RepairContext(language=language, indent_style=indent_style, indent_size=indent_size)
    has_tabs, has_spaces, mixed_inline = detect_mixed_indentation(code)

    if language == "python":
        repaired, warnings, summary, confidence, ambiguous = repair_python(code, context)
    elif language in BRACE_LANGUAGES:
        repaired, warnings, summary, confidence, ambiguous = repair_braces(code, context)
    elif language in MARKUP_LANGUAGES:
        repaired, warnings, summary, confidence, ambiguous = repair_markup(code, context)
    elif language == "json":
        repaired, warnings, summary, confidence, ambiguous = repair_json(code, context)
    elif language == "plain":
        repaired, warnings, summary, confidence, ambiguous = repair_plain(code, context)
    else:
        raise ValueError("Unsupported language.")

    for warning in extra_warnings or []:
        add_unique(warnings, warning)
    if mixed_inline or (has_tabs and has_spaces):
        add_unique(warnings, "Mixed tabs and spaces detected.")
    if has_tabs and indent_style == "spaces":
        add_unique(summary, "Converted tabs to spaces")
    add_unique(summary, "Removed trailing whitespace")

    original_lines = code.splitlines()
    repaired_lines = repaired.splitlines()
    lines_changed = count_changed_lines(original_lines, repaired_lines)

    if warnings:
        confidence = min(confidence, max(0, 96 - len(warnings) * 8 - ambiguous * 4))

    return RepairResult(
        language=language,
        detected_language=language,
        language_confidence=max(0, min(100, language_confidence)),
        language_detection_reason=language_detection_reason,
        indent_style=indent_style,
        indent_size=indent_size,
        indentation_confidence=max(0, min(100, indentation_confidence)),
        indentation_detection_reason=indentation_detection_reason,
        original_line_count=len(original_lines),
        repaired_line_count=len(repaired_lines),
        lines_changed=lines_changed,
        confidence=max(0, min(100, confidence)),
        ambiguous_blocks=ambiguous,
        warnings=warnings,
        summary=summary,
        repaired_code=repaired,
    )


def repair_plain(code: str, context: RepairContext) -> tuple[str, list[str], list[str], int, int]:
    if "{" in code or "}" in code:
        repaired, warnings, summary, _, ambiguous = repair_braces(code, context)
        summary = ["Applied generic braces indentation repair", *summary[1:]]
        return repaired, warnings, summary, 62, ambiguous

    repaired = "\n".join(line.rstrip() for line in code.splitlines())
    return repaired, [], ["Applied safe whitespace cleanup only"], 45, 0


def detect_mixed_indentation(code: str) -> tuple[bool, bool, bool]:
    has_tabs = False
    has_spaces = False
    mixed_inline = False

    for line in code.splitlines():
        leading = line[: len(line) - len(line.lstrip(" \t"))]
        if "\t" in leading:
            has_tabs = True
        if " " in leading:
            has_spaces = True
        if "\t" in leading and " " in leading:
            mixed_inline = True

    return has_tabs, has_spaces, mixed_inline


def count_changed_lines(original_lines: list[str], repaired_lines: list[str]) -> int:
    max_len = max(len(original_lines), len(repaired_lines))
    changed = 0
    for index in range(max_len):
        before = original_lines[index] if index < len(original_lines) else None
        after = repaired_lines[index] if index < len(repaired_lines) else None
        if before != after:
            changed += 1
    return changed


def add_unique(items: list[str], value: str) -> None:
    if value not in items:
        items.append(value)


def leading_whitespace(line: str) -> str:
    return line[: len(line) - len(line.lstrip(" \t"))]


def repair_python(code: str, context: RepairContext) -> tuple[str, list[str], list[str], int, int]:
    warnings: list[str] = []
    summary = ["Repaired indentation after block openers"]
    repaired_lines: list[str] = []
    level = 0
    ambiguous_blocks = 0
    previous_opened_block = False

    for raw_line in code.splitlines():
        line_without_trailing = raw_line.rstrip()
        stripped = line_without_trailing.strip()

        if not stripped:
            repaired_lines.append("")
            continue

        original_leading = leading_whitespace(raw_line)
        was_flat = original_leading == ""
        dedent_line = bool(PYTHON_DEDENT_RE.match(stripped))

        if dedent_line:
            level = max(level - 1, 0)

        if previous_opened_block and was_flat and not dedent_line and not stripped.startswith("#"):
            ambiguous_blocks += 1

        if level > 0 and was_flat and not dedent_line and not stripped.startswith("#"):
            ambiguous_blocks += 1

        repaired_lines.append(f"{context.indent_unit * level}{stripped}")

        previous_opened_block = python_opens_block(stripped)
        if previous_opened_block:
            level += 1

    if ambiguous_blocks:
        add_unique(summary, "Detected ambiguous Python block structure")
        add_unique(
            warnings,
            "Python indentation is semantic. CodeAlign repaired common indentation damage, but ambiguous blocks may require manual review.",
        )

    confidence = 88 - min(40, ambiguous_blocks * 5)
    return "\n".join(repaired_lines), warnings, summary, confidence, ambiguous_blocks


def python_opens_block(stripped_line: str) -> bool:
    code_part = strip_python_inline_comment(stripped_line).rstrip()
    return code_part.endswith(":")


def strip_python_inline_comment(line: str) -> str:
    quote: str | None = None
    triple_quote: str | None = None
    escaped = False
    index = 0

    while index < len(line):
        char = line[index]
        next_three = line[index : index + 3]

        if triple_quote:
            if next_three == triple_quote:
                triple_quote = None
                index += 3
                continue
            index += 1
            continue

        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            index += 1
            continue

        if next_three in {'"""', "'''"}:
            triple_quote = next_three
            index += 3
            continue
        if char in {'"', "'"}:
            quote = char
            index += 1
            continue
        if char == "#":
            return line[:index]
        index += 1

    return line


def repair_braces(code: str, context: RepairContext) -> tuple[str, list[str], list[str], int, int]:
    warnings: list[str] = []
    summary = ["Applied braces-based indentation repair"]
    repaired_lines: list[str] = []
    level = 0
    in_block_comment = False
    in_case_body = False
    in_template_literal = False
    template_closing_prefix = ""
    repaired_template_literal = False

    for raw_line in code.splitlines():
        stripped = raw_line.rstrip().strip()
        if not stripped:
            repaired_lines.append("")
            continue

        if in_template_literal:
            if has_unclosed_template_literal(stripped):
                repaired_lines.append(f"{template_closing_prefix}{stripped}")
                in_template_literal = False
            else:
                repaired_lines.append(f"{context.indent_unit}{stripped}")
            repaired_template_literal = True
            continue

        if in_case_body and stripped.startswith("}"):
            level = max(level - 1, 0)
            in_case_body = False

        leading_closes = count_leading_closing_braces(stripped)
        if leading_closes:
            level = max(level - leading_closes, 0)

        case_line = bool(CASE_RE.match(stripped))
        if case_line:
            if in_case_body:
                level = max(level - 1, 0)
            line_level = level
            in_case_body = True
        else:
            line_level = level

        repaired_lines.append(f"{context.indent_unit * line_level}{stripped}")

        opens, closes, in_block_comment = count_braces_outside_literals(stripped, in_block_comment)
        net_change = opens - closes
        if leading_closes:
            net_change += leading_closes
        level = max(level + net_change, 0)

        if case_line:
            level = line_level + 1

        if context.language in {"javascript", "typescript"} and has_unclosed_template_literal(stripped):
            in_template_literal = True
            template_closing_prefix = context.indent_unit * line_level

    if repaired_template_literal:
        summary.append("Preserved multiline template literal indentation")

    return "\n".join(repaired_lines), warnings, summary, 94, 0


def count_leading_closing_braces(stripped: str) -> int:
    count = 0
    for char in stripped:
        if char == "}":
            count += 1
        elif char.isspace():
            continue
        else:
            break
    return count


def has_unclosed_template_literal(line: str) -> bool:
    count = 0
    escaped = False
    for char in line:
        if escaped:
            escaped = False
            continue
        if char == "\\":
            escaped = True
            continue
        if char == "`":
            count += 1
    return count % 2 == 1


def count_braces_outside_literals(line: str, in_block_comment: bool) -> tuple[int, int, bool]:
    opens = 0
    closes = 0
    quote: str | None = None
    escaped = False
    index = 0

    while index < len(line):
        char = line[index]
        pair = line[index : index + 2]

        if in_block_comment:
            if pair == "*/":
                in_block_comment = False
                index += 2
            else:
                index += 1
            continue

        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            index += 1
            continue

        if pair == "//":
            break
        if pair == "/*":
            in_block_comment = True
            index += 2
            continue
        if char in {'"', "'", "`"}:
            quote = char
            index += 1
            continue
        if char == "{":
            opens += 1
        elif char == "}":
            closes += 1
        index += 1

    return opens, closes, in_block_comment


def repair_markup(code: str, context: RepairContext) -> tuple[str, list[str], list[str], int, int]:
    warnings: list[str] = []
    summary = ["Applied HTML/XML nesting indentation"]
    repaired_lines: list[str] = []
    level = 0
    language = context.language

    for token in MARKUP_TOKEN_RE.findall(code):
        parts = token.splitlines() if "\n" in token and not token.lstrip().startswith("<") else [token]
        for part in parts:
            stripped = part.strip()
            if not stripped:
                continue

            if is_markup_closing_tag(stripped):
                level = max(level - 1, 0)
                repaired_lines.append(f"{context.indent_unit * level}{stripped}")
                continue

            repaired_lines.append(f"{context.indent_unit * level}{stripped}")

            if is_markup_opening_tag(stripped, language):
                level += 1

    return "\n".join(repaired_lines), warnings, summary, 92, 0


def is_markup_closing_tag(token: str) -> bool:
    return token.startswith("</")


def is_markup_opening_tag(token: str, language: str) -> bool:
    if not token.startswith("<"):
        return False
    if token.startswith(("</", "<!", "<?", "<!--")):
        return False
    if token.endswith("/>"):
        return False

    match = TAG_RE.match(token)
    if not match:
        return False
    tag_name = match.group(1).lower()
    if language == "html" and tag_name in HTML_VOID_ELEMENTS:
        return False
    return True


def repair_json(code: str, context: RepairContext) -> tuple[str, list[str], list[str], int, int]:
    try:
        parsed = json.loads(code)
    except json.JSONDecodeError:
        return (
            code.rstrip(),
            ["Invalid JSON. CodeAlign cannot repair invalid JSON structure safely."],
            ["Invalid JSON structure; repair skipped"],
            0,
            0,
        )

    indent: int | str = "\t" if context.indent_style == "tabs" else context.indent_size
    repaired = json.dumps(parsed, ensure_ascii=False, indent=indent)
    return repaired, [], ["Valid JSON formatted successfully"], 98, 0
