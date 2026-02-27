"""
LLM JSON Output Sanitization and Repair Pipeline.
Handles markdown code fences, unicode whitespace, malformed JSON, etc.
Ported from D:\PRISM Code\core\utils\llm_output_sanitizer.py
"""

import json
import re
from typing import Type, TypeVar

from pydantic import BaseModel

try:
    import json_repair
except ImportError:
    json_repair = None

T = TypeVar("T", bound=BaseModel)

_UNICODE_WHITESPACE_RE = re.compile(
    r"[\u00a0\u2009\u200a\u202f\u00ad\u2002\u2003\u2004\u2005\u2006\u2007\u2008]"
)
_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff\u2060\u180e]")
_CODE_FENCE_RE = re.compile(r"```(?:json|JSON)?\s*\n?(.*?)\n?\s*```", re.DOTALL)
_EXCESSIVE_NEWLINES_RE = re.compile(r"\n{3,}")


def sanitize_llm_json(raw: str) -> str:
    """Pre-process raw LLM output to maximize JSON parsing success."""
    if not raw or not raw.strip():
        return raw

    text = raw

    # 1. Strip markdown code fences
    fence_match = _CODE_FENCE_RE.search(text)
    if fence_match:
        text = fence_match.group(1)

    # 2. Replace unicode whitespace
    text = _UNICODE_WHITESPACE_RE.sub(" ", text)

    # 3. Remove zero-width characters
    text = _ZERO_WIDTH_RE.sub("", text)

    # 4. Normalize newlines
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    # 5. Extract JSON block
    text = text.strip()
    text = _extract_json_block(text)

    # 6. Escape control characters inside strings
    text = _escape_control_chars_in_strings(text)

    return text


def _escape_control_chars_in_strings(text: str) -> str:
    """Escapes newlines/tabs only inside double-quoted strings."""
    result = []
    in_string = False
    i = 0
    n = len(text)

    while i < n:
        char = text[i]

        if char == '"':
            if i > 0 and text[i - 1] == "\\":
                bs_count = 0
                j = i - 1
                while j >= 0 and text[j] == "\\":
                    bs_count += 1
                    j -= 1
                if bs_count % 2 == 0:
                    in_string = not in_string
            else:
                in_string = not in_string

        if in_string:
            if char == "\n":
                result.append("\\n")
            elif char == "\t":
                result.append("\\t")
            elif char == "\r":
                pass
            else:
                result.append(char)
        else:
            result.append(char)

        i += 1

    return "".join(result)


def _extract_json_block(text: str) -> str:
    """Extract the outermost JSON object or array from text."""
    start = -1
    open_char = None
    close_char = None
    for i, ch in enumerate(text):
        if ch == "{":
            start = i
            open_char = "{"
            close_char = "}"
            break
        elif ch == "[":
            start = i
            open_char = "["
            close_char = "]"
            break

    if start == -1:
        return text

    depth = 0
    in_string = False
    escape_next = False
    end = len(text)

    for i in range(start, len(text)):
        ch = text[i]

        if escape_next:
            escape_next = False
            continue

        if ch == "\\":
            if in_string:
                escape_next = True
            continue

        if ch == '"':
            in_string = not in_string
            continue

        if in_string:
            continue

        if ch == open_char:
            depth += 1
        elif ch == close_char:
            depth -= 1
            if depth == 0:
                end = i + 1
                break

    return text[start:end]


def parse_llm_json(raw: str, schema: Type[T]) -> T:
    """Parse and validate LLM output against a Pydantic schema with fallbacks."""
    cleaned = sanitize_llm_json(raw)

    # Strategy 1: Standard json.loads
    try:
        parsed = json.loads(cleaned)
        return schema.model_validate(parsed)
    except (json.JSONDecodeError, Exception):
        pass

    # Strategy 2: json_repair
    if json_repair is not None:
        try:
            repaired = json_repair.loads(cleaned)
            if isinstance(repaired, (dict, list)):
                return schema.model_validate(repaired)
        except Exception:
            pass

        try:
            repaired = json_repair.loads(sanitize_llm_json(raw))
            if isinstance(repaired, (dict, list)):
                return schema.model_validate(repaired)
        except Exception:
            pass

    raise ValueError(
        f"Failed to parse LLM output as {schema.__name__}. "
        f"Cleaned output: {cleaned[:500]}"
    )


def normalize_answer_content(text: str) -> str:
    """Post-process answer content to fix formatting artifacts."""
    if not text:
        return text

    result = text
    result = result.replace("\\\\", "\x00BSLASH\x00")
    result = result.replace("\\n", "\n")
    result = result.replace("\\t", "\t")
    result = result.replace('\\"', '"')
    result = result.replace("\\/", "/")
    result = result.replace("\x00BSLASH\x00", "\\")
    result = _EXCESSIVE_NEWLINES_RE.sub("\n\n", result)
    return result
