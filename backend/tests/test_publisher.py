
import pytest

from unittest.mock import patch

from app.services.publisher import publish_remarks


OWNER = "test-owner"
REPO = "reviewly-demo"
PR_NUMBER = 1
COMMIT_SHA = "a" * 40


# Remarque fictive
@pytest.fixture
def remark():

    return {
        "fichier": "app.py",
        "ligne": 10,
        "agent": "securite",
        "severite": "eleve",
        "message": "Utilisation de MD5",
        "suggestion": "Utiliser bcrypt",
        "detecte_par": ["bandit"]
    }


# Fonction pour simplifier les tests
def run_publish(remarks):

    return publish_remarks(
        OWNER,
        REPO,
        PR_NUMBER,
        COMMIT_SHA,
        remarks
    )


# Test 1 : Publication reussie
@patch("app.services.publisher.publish_comment")
@patch("app.services.publisher.is_commit_current")
def test_successful_publication(
    mock_current, mock_publish, remark
):

    mock_current.return_value = True

    mock_publish.return_value = {
        "status": "published",
        "comment_id": 123
    }

    result = run_publish([remark])

    assert result == {
        "total": 1,
        "published": 1,
        "skipped": 0,
        "errors": 0,
        "unprocessed": 0,
        "status": "completed"
    }

    mock_publish.assert_called_once()


# Test 2 : Aucune remarque
@patch("app.services.publisher.publish_comment")
@patch("app.services.publisher.is_commit_current")
def test_empty_remarks(mock_current, mock_publish):

    result = run_publish([])

    assert result == {
        "total": 0,
        "published": 0,
        "skipped": 0,
        "errors": 0,
        "unprocessed": 0,
        "status": "completed"
    }

    mock_publish.assert_not_called()
    mock_current.assert_not_called()


# Test 3 : Commentaire deja existant
@patch("app.services.publisher.publish_comment")
@patch("app.services.publisher.is_commit_current")
def test_duplicate_comment(
    mock_current, mock_publish, remark
):

    mock_current.return_value = True

    mock_publish.return_value = {
        "status": "skipped",
        "reason": "duplicate"
    }

    result = run_publish([remark])

    assert result == {
        "total": 1,
        "published": 0,
        "skipped": 1,
        "errors": 0,
        "unprocessed": 0,
        "status": "completed"
    }


# Test 4 : Commit obsolete avant publication
@patch("app.services.publisher.publish_comment")
@patch("app.services.publisher.is_commit_current")
def test_outdated_commit(
    mock_current, mock_publish, remark
):

    mock_current.return_value = False

    result = run_publish([remark])

    assert result == {
        "total": 1,
        "published": 0,
        "skipped": 0,
        "errors": 0,
        "unprocessed": 1,
        "status": "outdated"
    }

    mock_publish.assert_not_called()


# Test 5 : Commit obsolete pendant publication
@patch("app.services.publisher.publish_comment")
@patch("app.services.publisher.is_commit_current")
def test_commit_changes_during_publication(
    mock_current, mock_publish, remark
):

    mock_current.side_effect = [True, False]

    mock_publish.return_value = {
        "status": "published"
    }

    second_remark = {
        **remark,
        "ligne": 20
    }

    result = run_publish([
        remark,
        second_remark
    ])

    assert result == {
        "total": 2,
        "published": 1,
        "skipped": 0,
        "errors": 0,
        "unprocessed": 1,
        "status": "outdated"
    }

    mock_publish.assert_called_once()


# Test 6 : Erreur de publication
@patch("app.services.publisher.publish_comment")
@patch("app.services.publisher.is_commit_current")
def test_publication_error(
    mock_current, mock_publish, remark
):

    mock_current.return_value = True

    mock_publish.side_effect = RuntimeError(
        "Publication failed"
    )

    result = run_publish([remark])

    assert result == {
        "total": 1,
        "published": 0,
        "skipped": 0,
        "errors": 1,
        "unprocessed": 0,
        "status": "completed_with_errors"
    }


# Test 7 : Continuer apres une erreur
@patch("app.services.publisher.publish_comment")
@patch("app.services.publisher.is_commit_current")
def test_continue_after_error(
    mock_current, mock_publish, remark
):

    mock_current.return_value = True

    mock_publish.side_effect = [
        RuntimeError("Publication failed"),
        {"status": "published"}
    ]

    second_remark = {
        **remark,
        "ligne": 20
    }

    result = run_publish([
        remark,
        second_remark
    ])

    assert result == {
        "total": 2,
        "published": 1,
        "skipped": 0,
        "errors": 1,
        "unprocessed": 0,
        "status": "completed_with_errors"
    }

    assert mock_publish.call_count == 2


# Test 8 : Plusieurs resultats differents
@patch("app.services.publisher.publish_comment")
@patch("app.services.publisher.is_commit_current")
def test_mixed_results(
    mock_current, mock_publish, remark
):

    mock_current.return_value = True

    mock_publish.side_effect = [
        {"status": "published"},
        {
            "status": "skipped",
            "reason": "duplicate"
        },
        RuntimeError("API error")
    ]

    remarks = [
        {**remark, "ligne": 10},
        {**remark, "ligne": 20},
        {**remark, "ligne": 30}
    ]

    result = run_publish(remarks)

    assert result == {
        "total": 3,
        "published": 1,
        "skipped": 1,
        "errors": 1,
        "unprocessed": 0,
        "status": "completed_with_errors"
    }


# Test 9 : Masquer les secrets avant publication
@patch("app.services.publisher.publish_comment")
@patch("app.services.publisher.is_commit_current")
def test_sanitize_before_publication(
    mock_current, mock_publish, remark
):

    mock_current.return_value = True

    mock_publish.return_value = {
        "status": "published"
    }

    sensitive_remark = {
        **remark,
        "message": "Possible hardcoded password: 'admin123'",
        "suggestion": 'password = "secret123"'
    }

    run_publish([sensitive_remark])

    published_remark = mock_publish.call_args.args[4]

    assert "admin123" not in published_remark["message"]

    assert "secret123" not in published_remark["suggestion"]

    assert "[REDACTED]" in published_remark["message"]


# Test 10 : Arreter si GitHub signale un commit obsolete
@patch("app.services.publisher.publish_comment")
@patch("app.services.publisher.is_commit_current")
def test_stop_on_outdated_result(
    mock_current, mock_publish, remark
):

    mock_current.return_value = True

    mock_publish.return_value = {
        "status": "skipped",
        "reason": "outdated_commit"
    }

    remarks = [
        {**remark, "ligne": 10},
        {**remark, "ligne": 20}
    ]

    result = run_publish(remarks)

    assert result == {
        "total": 2,
        "published": 0,
        "skipped": 1,
        "errors": 0,
        "unprocessed": 1,
        "status": "outdated"
    }

    mock_publish.assert_called_once()


# Test 11 : Coherence des compteurs
@patch("app.services.publisher.publish_comment")
@patch("app.services.publisher.is_commit_current")
def test_summary_consistency(
    mock_current, mock_publish, remark
):

    mock_current.side_effect = [
        True,
        True,
        True,
        False
    ]

    mock_publish.side_effect = [
        {"status": "published"},
        {
            "status": "skipped",
            "reason": "duplicate"
        },
        RuntimeError("API error")
    ]

    remarks = [
        {**remark, "ligne": i}
        for i in range(1, 7)
    ]

    result = run_publish(remarks)

    assert result["total"] == 6
    assert result["published"] == 1
    assert result["skipped"] == 1
    assert result["errors"] == 1
    assert result["unprocessed"] == 3
    assert result["status"] == "outdated"

    assert result["total"] == (
        result["published"]
        + result["skipped"]
        + result["errors"]
        + result["unprocessed"]
    )


# Test 12 : Statut inconnu
@patch("app.services.publisher.publish_comment")
@patch("app.services.publisher.is_commit_current")
def test_unknown_publication_status(
    mock_current, mock_publish, remark
):

    mock_current.return_value = True

    mock_publish.return_value = {
        "status": "unknown"
    }

    result = run_publish([remark])

    assert result["errors"] == 1
    assert result["unprocessed"] == 0
    assert result["status"] == "completed_with_errors"


# Test 13 : Toutes les remarques sont des doublons
@patch("app.services.publisher.publish_comment")
@patch("app.services.publisher.is_commit_current")
def test_all_duplicates(
    mock_current, mock_publish, remark
):

    mock_current.return_value = True

    mock_publish.return_value = {
        "status": "skipped",
        "reason": "duplicate"
    }

    remarks = [
        {**remark, "ligne": 10},
        {**remark, "ligne": 20},
        {**remark, "ligne": 30}
    ]

    result = run_publish(remarks)

    assert result == {
        "total": 3,
        "published": 0,
        "skipped": 3,
        "errors": 0,
        "unprocessed": 0,
        "status": "completed"
    }

    assert mock_publish.call_count == 3
