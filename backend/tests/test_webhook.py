
import json
import hmac
import hashlib
import pytest

from unittest.mock import patch
from fastapi.testclient import TestClient

from app.main import app, process_pull_request


client = TestClient(app)

TEST_SECRET = "reviewly_test_secret"
TEST_SHA = "a" * 40


# Utiliser un secret fictif pour tous les tests
@pytest.fixture(autouse=True)
def webhook_secret():

    with patch(
        "app.main.WEBHOOK_SECRET",
        TEST_SECRET
    ), patch(
        "app.main.ALLOWED_REPOS",
        {"test-owner/reviewly-demo"}
    ):
        yield


# Creer un payload GitHub fictif
def make_payload(action="opened"):

    return {
        "action": action,
        "number": 1,
        "repository": {
            "name": "reviewly-demo",
            "owner": {
                "login": "test-owner"
            }
        },
        "pull_request": {
            "head": {
                "sha": TEST_SHA
            }
        }
    }


# Generer une signature HMAC valide
def make_signature(body, secret=TEST_SECRET):

    return "sha256=" + hmac.new(
        secret.encode(),
        body,
        hashlib.sha256
    ).hexdigest()


# Envoyer un evenement GitHub simule
def send_event(
    payload,
    event="pull_request",
    secret=TEST_SECRET
):

    body = json.dumps(payload).encode("utf-8")

    headers = {
        "Content-Type": "application/json",
        "X-GitHub-Event": event,
        "X-Hub-Signature-256": make_signature(
            body, secret
        )
    }

    return client.post(
        "/webhook",
        content=body,
        headers=headers
    )


# Test 1 : Signature manquante
@patch("app.main.process_pull_request")
def test_missing_signature(mock_process):

    response = client.post(
        "/webhook",
        json=make_payload(),
        headers={
            "X-GitHub-Event": "pull_request"
        }
    )

    assert response.status_code == 400

    assert response.json()["detail"] == (
        "Signature manquante"
    )

    mock_process.assert_not_called()


# Test 2 : Signature invalide
@patch("app.main.process_pull_request")
def test_invalid_signature(mock_process):

    response = send_event(
        make_payload(),
        secret="wrong_secret"
    )

    assert response.status_code == 403

    assert response.json()["detail"] == (
        "Signature invalide"
    )

    mock_process.assert_not_called()


# Test 3 : Secret serveur manquant
@patch("app.main.process_pull_request")
def test_missing_webhook_secret(mock_process):

    with patch("app.main.WEBHOOK_SECRET", None):

        response = send_event(make_payload())

    assert response.status_code == 500

    mock_process.assert_not_called()


# Test 4 : Evenement ping
@patch("app.main.process_pull_request")
def test_ping_event(mock_process):

    response = send_event(
        {"zen": "Reviewly test"},
        event="ping"
    )

    assert response.status_code == 200
    assert response.json()["status"] == "success"

    mock_process.assert_not_called()


# Test 5 : Ouverture d'une PR
@patch("app.main.process_pull_request")
def test_pull_request_opened(mock_process):

    response = send_event(
        make_payload("opened")
    )

    assert response.status_code == 200
    assert response.json()["status"] == "accepted"
    assert response.json()["pull_request"] == 1

    mock_process.assert_called_once_with(
        "test-owner",
        "reviewly-demo",
        1,
        TEST_SHA
    )


# Test 6 : Mise a jour d'une PR
@patch("app.main.process_pull_request")
def test_pull_request_synchronize(mock_process):

    response = send_event(
        make_payload("synchronize")
    )

    assert response.status_code == 200
    assert response.json()["status"] == "accepted"

    mock_process.assert_called_once_with(
        "test-owner",
        "reviewly-demo",
        1,
        TEST_SHA
    )


# Test 7 : Reouverture d'une PR
@patch("app.main.process_pull_request")
def test_pull_request_reopened(mock_process):

    response = send_event(
        make_payload("reopened")
    )

    assert response.status_code == 200
    assert response.json()["status"] == "accepted"

    mock_process.assert_called_once_with(
        "test-owner",
        "reviewly-demo",
        1,
        TEST_SHA
    )


# Test 8 : Fermeture d'une PR
@patch("app.main.process_pull_request")
def test_pull_request_closed(mock_process):

    response = send_event(
        make_payload("closed")
    )

    assert response.status_code == 200
    assert response.json()["status"] == "success"

    mock_process.assert_not_called()


# Test 9 : Evenement non pris en charge
@patch("app.main.process_pull_request")
def test_unsupported_event(mock_process):

    response = send_event(
        make_payload(),
        event="push"
    )

    assert response.status_code == 200
    assert response.json()["status"] == "success"

    mock_process.assert_not_called()


# Test 10 : Payload modifie apres signature
@patch("app.main.process_pull_request")
def test_tampered_payload(mock_process):

    original_body = json.dumps(
        make_payload()
    ).encode("utf-8")

    signature = make_signature(original_body)

    modified_payload = make_payload()
    modified_payload["number"] = 999

    modified_body = json.dumps(
        modified_payload
    ).encode("utf-8")

    response = client.post(
        "/webhook",
        content=modified_body,
        headers={
            "Content-Type": "application/json",
            "X-GitHub-Event": "pull_request",
            "X-Hub-Signature-256": signature
        }
    )

    assert response.status_code == 403

    mock_process.assert_not_called()


# Test 11 : Methode GET interdite
def test_get_webhook_not_allowed():

    response = client.get("/webhook")

    assert response.status_code == 405


# Test 12 : Depot non autorise
@patch("app.main.process_pull_request")
def test_unauthorized_repository(mock_process):

    payload = make_payload()
    payload["repository"]["name"] = "unknown-repo"

    response = send_event(payload)

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "Depot non autorise"
    )

    mock_process.assert_not_called()


# Test 13 : JSON invalide
@patch("app.main.process_pull_request")
def test_invalid_json(mock_process):

    body = b'{"action": invalid}'

    response = client.post(
        "/webhook",
        content=body,
        headers={
            "Content-Type": "application/json",
            "X-GitHub-Event": "pull_request",
            "X-Hub-Signature-256": make_signature(body)
        }
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "JSON invalide"

    mock_process.assert_not_called()


# Test 14 : Payload incomplet
@patch("app.main.process_pull_request")
def test_incomplete_payload(mock_process):

    response = send_event({
        "action": "opened",
        "number": 1
    })

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Payload incomplet"
    )

    mock_process.assert_not_called()


# Test 15 : Numero de PR invalide
@patch("app.main.process_pull_request")
def test_invalid_pr_number(mock_process):

    payload = make_payload()
    payload["number"] = -1

    response = send_event(payload)

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Informations PR invalides"
    )

    mock_process.assert_not_called()


# Test 16 : Payload non objet
@patch("app.main.process_pull_request")
def test_invalid_payload_type(mock_process):

    response = send_event(["invalid"])

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Payload invalide"
    )

    mock_process.assert_not_called()


# Test 17 : Aucun depot autorise
@patch("app.main.process_pull_request")
def test_empty_allowed_repositories(mock_process):

    with patch("app.main.ALLOWED_REPOS", set()):

        response = send_event(make_payload())

    assert response.status_code == 403

    mock_process.assert_not_called()


# Test 18 : SHA manquant
@patch("app.main.process_pull_request")
def test_missing_sha(mock_process):

    payload = make_payload()

    del payload["pull_request"]["head"]["sha"]

    response = send_event(payload)

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "Payload incomplet"
    )

    mock_process.assert_not_called()


# Test 19 : SHA invalide
@patch("app.main.process_pull_request")
def test_invalid_sha(mock_process):

    payload = make_payload()

    payload["pull_request"]["head"]["sha"] = "invalid"

    response = send_event(payload)

    assert response.status_code == 400
    assert response.json()["detail"] == "SHA invalide"

    mock_process.assert_not_called()


# Test 20 : SHA de type incorrect
@patch("app.main.process_pull_request")
def test_invalid_sha_type(mock_process):

    payload = make_payload()

    payload["pull_request"]["head"]["sha"] = 123

    response = send_event(payload)

    assert response.status_code == 400
    assert response.json()["detail"] == "SHA invalide"

    mock_process.assert_not_called()


# Test 21 : Webhook obsolete
@patch("app.main.publish_remarks")
@patch("app.main.run_static_analysis")
@patch("app.main.get_pr_code")
@patch("app.main.get_pr_head_sha")
def test_outdated_webhook(
    mock_head,
    mock_get_code,
    mock_analysis,
    mock_publish
):

    # Le commit actuel est different du SHA du webhook
    mock_head.return_value = "b" * 40

    process_pull_request(
        "test-owner",
        "reviewly-demo",
        1,
        TEST_SHA
    )

    mock_head.assert_called_once_with(
        "test-owner",
        "reviewly-demo",
        1
    )

    mock_get_code.assert_not_called()
    mock_analysis.assert_not_called()
    mock_publish.assert_not_called()
