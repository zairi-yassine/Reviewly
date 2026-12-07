
from app.services.sanitizer import (
    sanitize_text,
    sanitize_remark,
    sanitize_remarks
)


# Test 1 : Mot de passe detecte par Bandit
def test_bandit_password():

    text = "Possible hardcoded password: 'admin123'"

    result = sanitize_text(text)

    assert "admin123" not in result
    assert "[REDACTED]" in result


# Test 2 : Mot de passe classique
def test_password():

    text = 'password = "test123"'

    result = sanitize_text(text)

    assert "test123" not in result
    assert "[REDACTED]" in result


# Test 3 : GitHub Token
def test_github_token():

    token = "ghp_" + "A" * 36

    result = sanitize_text(token)

    assert token not in result
    assert "[REDACTED_GITHUB_TOKEN]" in result


# Test 4 : OpenAI API Key
def test_openai_key():

    key = "sk-" + "A" * 32

    result = sanitize_text(key)

    assert key not in result
    assert "[REDACTED_API_KEY]" in result


# Test 5 : Groq API Key
def test_groq_key():

    key = "gsk_" + "A" * 32

    result = sanitize_text(key)

    assert key not in result
    assert "[REDACTED_GROQ_KEY]" in result


# Test 6 : Google API Key
def test_google_key():

    key = "AIza" + "A" * 35

    result = sanitize_text(key)

    assert key not in result
    assert "[REDACTED_GOOGLE_KEY]" in result


# Test 7 : Bearer Token
def test_bearer_token():

    text = "Bearer abc123xyz456"

    result = sanitize_text(text)

    assert result == "Bearer [REDACTED]"


# Test 8 : Texte normal
def test_normal_text():

    text = "Utilisation de MD5 non securise."

    assert sanitize_text(text) == text


# Test 9 : Texte vide
def test_empty_text():

    assert sanitize_text("") == ""


# Test 10 : Nettoyage d'une remarque
def test_sanitize_remark():

    remark = {
        "fichier": "app.py",
        "ligne": 6,
        "agent": "securite",
        "severite": "faible",
        "message": "Possible hardcoded password: 'admin123'",
        "suggestion": 'password = "secret123"',
        "detecte_par": ["bandit"]
    }

    result = sanitize_remark(remark)

    assert "admin123" not in result["message"]
    assert "secret123" not in result["suggestion"]

    assert result["fichier"] == "app.py"
    assert result["ligne"] == 6
    assert result["detecte_par"] == ["bandit"]

    # La remarque originale reste intacte
    assert "admin123" in remark["message"]


# Test 11 : Nettoyage de plusieurs remarques
def test_sanitize_remarks():

    remarks = [
        {
            "message": "Possible hardcoded password: 'admin123'",
            "suggestion": "Utiliser une variable environnement"
        },
        {
            "message": "Utilisation de MD5",
            "suggestion": "Utiliser bcrypt"
        }
    ]

    results = sanitize_remarks(remarks)

    assert len(results) == 2
    assert "admin123" not in results[0]["message"]
    assert results[1]["message"] == "Utilisation de MD5"


# Test 12 : Nettoyage repete
def test_sanitize_idempotence():

    text = "Possible hardcoded password: 'admin123'"

    first = sanitize_text(text)
    second = sanitize_text(first)

    assert first == second
