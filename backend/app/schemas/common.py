"""Common Pydantic types, validators, and sanitization schemas for VoiceDine."""
import re
from typing import Annotated
from pydantic import BeforeValidator

# Regex patterns for HTML/XSS sanitization
DANGEROUS_BLOCKS_PATTERN = re.compile(
    r"<\s*(script|style|iframe|object|embed|applet)[^>]*>.*?<\s*/\s*\1\s*>",
    re.IGNORECASE | re.DOTALL,
)
HTML_TAGS_PATTERN = re.compile(
    r"</?[a-zA-Z!][^>]*>",
    re.IGNORECASE,
)
EVENT_HANDLERS_PATTERN = re.compile(
    r"\bon[a-zA-Z]+\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+)",
    re.IGNORECASE,
)
JS_PROTOCOLS_PATTERN = re.compile(
    r"(?:javascript|vbscript|data):",
    re.IGNORECASE,
)


def sanitize_html(v: str) -> str:
    """Sanitize input string by removing dangerous HTML/JS tags, scripts, and event handlers
    while preserving normal text, math operators, ampersands, and Unicode text."""
    if not isinstance(v, str):
        return v
    # 1. Strip dangerous tags and their enclosed contents (e.g. <script>...</script>)
    cleaned = DANGEROUS_BLOCKS_PATTERN.sub("", v)
    # 2. Strip remaining HTML tags (e.g. <b>, </b>, <img ...>, <svg ...>)
    cleaned = HTML_TAGS_PATTERN.sub("", cleaned)
    # 3. Strip inline event handlers (e.g. onerror=..., onload=...)
    cleaned = EVENT_HANDLERS_PATTERN.sub("", cleaned)
    # 4. Strip dangerous pseudo-protocols (e.g. javascript:...)
    cleaned = JS_PROTOCOLS_PATTERN.sub("", cleaned)
    return cleaned.strip()


# SanitizedStr: Pydantic v2 annotated string type that automatically strips XSS vectors
# Using BeforeValidator ensures HTML tags are stripped BEFORE Pydantic core constraints (e.g. min_length=1)
# are evaluated, preventing pure tag inputs from bypassing minimum length requirements.
SanitizedStr = Annotated[str, BeforeValidator(sanitize_html)]
