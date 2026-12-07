
import pytest

from unittest.mock import patch

from app.services.comments import (
    generate_fingerprint,
    format_comment,
    comment_exists,
    is_commit_current,
    publish_comment
)


COMMIT_SHA = "a" * 40


@pytest.fixture
def remark():

    return {
        "fichier": "app.py",
        "ligne": 10,
        "agent": "securite",
        "severite": "eleve",
        "message": "Utilisation de MD5",
        "suggestion": "Utiliser bcrypt",
        "detecte_par": ["bandit", "semgrep"]
    }


# Test 1 : Meme remarque, meme empreinte
def test_same_fingerprint(remark):

    first = generate_fingerprint(COMMIT_SHA, remark)
    second = generate_fingerprint(COMMIT_SHA, remark)

    assert first == second


# Test 2 : Longueur SHA-256
def test_fingerprint_length(remark):

    fingerprint = generate_fingerprint(
        COMMIT_SHA, remark
    )

    assert len(fingerprint) == 64


# Test 3 : Ligne differente
def test_different_line(remark):

    modified = {**remark, "ligne": 20}

    assert generate_fingerprint(
        COMMIT_SHA, remark
    ) != generate_fingerprint(
        COMMIT_SHA, modified
    )


# Test 4 : Message different
def test_different_message(remark):

    modified = {
        **remark,
        "message": "Exception ignoree"
    }

    assert generate_fingerprint(
        COMMIT_SHA, remark
    ) != generate_fingerprint(
        COMMIT_SHA, modified
    )


# Test 5 : Commit different
def test_different_commit(remark):

    assert generate_fingerprint(
        "a" * 40, remark
    ) != generate_fingerprint(
        "b" * 40, remark
    )


# Test 6 : Format du commentaire
def test_format_comment(remark):

    result = format_comment(remark)

    assert "Reviewly" in result
    assert "Élevée" in result
    assert "Sécurité" in result
    assert "Utilisation de MD5" in result
    assert "Utiliser bcrypt" in result
    assert "bandit, semgrep" in result


# Test 7 : Commentaire deja existant
@patch(
    "app.services.comments.get_existing_comments"
)
def test_comment_exists(mock_comments, remark):

    fingerprint = generate_fingerprint(
        COMMIT_SHA, remark
    )

    mock_comments.return_value = [
        {
            "body": f"<!-- reviewly:{fingerprint} -->"
        }
    ]

    assert comment_exists(
        "owner", "repo", 1, fingerprint
    ) is True


# Test 8 : Aucun commentaire existant
@patch(
    "app.services.comments.get_existing_comments"
)
def test_comment_not_exists(mock_comments, remark):

    mock_comments.return_value = []

    fingerprint = generate_fingerprint(
        COMMIT_SHA, remark
    )

    assert comment_exists(
        "owner", "repo", 1, fingerprint
    ) is False


# Test 9 : Commit actuel
@patch("app.services.comments.get_pr_head_sha")
def test_current_commit(mock_sha):

    mock_sha.return_value = COMMIT_SHA

    assert is_commit_current(
        "owner", "repo", 1, COMMIT_SHA
    ) is True


# Test 10 : Commit obsolete
@patch("app.services.comments.get_pr_head_sha")
def test_outdated_commit(mock_sha):

    mock_sha.return_value = "b" * 40

    assert is_commit_current(
        "owner", "repo", 1, COMMIT_SHA
    ) is False


# Test 11 : Bloquer une publication obsolete
@patch("app.services.comments.requests.post")
@patch("app.services.comments.is_commit_current")
def test_skip_outdated_commit(
    mock_current, mock_post, remark
):

    mock_current.return_value = False

    result = publish_comment(
        "owner", "repo", 1, COMMIT_SHA, remark
    )

    assert result["status"] == "skipped"
    assert result["reason"] == "outdated_commit"

    mock_post.assert_not_called()


# Test 12 : Bloquer un doublon
@patch("app.services.comments.requests.post")
@patch("app.services.comments.comment_exists")
@patch("app.services.comments.is_commit_current")
def test_skip_duplicate(
    mock_current, mock_exists, mock_post, remark
):

    mock_current.return_value = True
    mock_exists.return_value = True

    result = publish_comment(
        "owner", "repo", 1, COMMIT_SHA, remark
    )

    assert result["status"] == "skipped"
    assert result["reason"] == "duplicate"

    mock_post.assert_not_called()


# Test 13 : Publication reussie
@patch("app.services.comments.get_headers")
@patch("app.services.comments.requests.post")
@patch("app.services.comments.comment_exists")
@patch("app.services.comments.is_commit_current")
def test_successful_publication(
    mock_current,
    mock_exists,
    mock_post,
    mock_headers,
    remark
):

    mock_current.return_value = True
    mock_exists.return_value = False
    mock_headers.return_value = {}

    mock_post.return_value.json.return_value = {
        "id": 12345,
        "html_url": "https://github.com/test/comment"
    }

    result = publish_comment(
        "owner", "repo", 1, COMMIT_SHA, remark
    )

    assert result["status"] == "published"
    assert result["comment_id"] == 12345

    mock_post.assert_called_once()

    payload = mock_post.call_args.kwargs["json"]

    assert payload["path"] == "app.py"
    assert payload["line"] == 10
    assert payload["side"] == "RIGHT"
    assert payload["commit_id"] == COMMIT_SHA
    assert "<!-- reviewly:" in payload["body"]
