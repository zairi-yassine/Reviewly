
import re


SECRET_PATTERNS = [

    # Mot de passe detecte par Bandit
    (
        r"(?i)(hardcoded password\s*:\s*).+",
        r"\1[REDACTED]"
    ),

    # Mots de passe, cles API et tokens entre guillemets
    (
        r"""(?i)((?:password|passwd|pwd|api[_-]?key|secret|token)\s*[:=]\s*)(["'])(.*?)\2""",
        r"\1[REDACTED]"
    ),

    # GitHub Tokens
    (
        r"\b(?:ghp_|gho_|ghu_|ghs_|ghr_|github_pat_)[A-Za-z0-9_]+\b",
        "[REDACTED_GITHUB_TOKEN]"
    ),

    # Cles OpenAI
    (
        r"\bsk-[A-Za-z0-9_-]{10,}\b",
        "[REDACTED_API_KEY]"
    ),

    # Cles Groq
    (
        r"\bgsk_[A-Za-z0-9_]+\b",
        "[REDACTED_GROQ_KEY]"
    ),

    # Cles Google API
    (
        r"\bAIza[A-Za-z0-9_-]{35}\b",
        "[REDACTED_GOOGLE_KEY]"
    ),

    # Bearer Token
    (
        r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+",
        "Bearer [REDACTED]"
    )
]


def sanitize_text(text):

    if not isinstance(text, str):
        return text

    for pattern, replacement in SECRET_PATTERNS:

        text = re.sub(
            pattern,
            replacement,
            text
        )

    return text


def sanitize_remark(remark):

    safe_remark = remark.copy()

    safe_remark["message"] = sanitize_text(
        remark.get("message", "")
    )

    safe_remark["suggestion"] = sanitize_text(
        remark.get("suggestion", "")
    )

    return safe_remark


def sanitize_remarks(remarks):

    return [
        sanitize_remark(remark)
        for remark in remarks
    ]
