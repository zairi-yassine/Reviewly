
import base64
import pytest
import requests

from unittest.mock import patch, Mock

from app.services.github_client import (
    get_headers,
    get_pr_files,
    get_file_content,
    get_pr_code
)

from app.services.diff_parser import (
    count_diff_changes,
    validate_patch,
    IncompleteDiffError
)


# Donnees de test
def make_file(filename, status="added"):

    return {
        "filename": filename,
        "status": status,
        "additions": 1,
        "deletions": 0,
        "patch": "@@ -0,0 +1 @@\n+print('Hello')",
        "contents_url": "https://api.github.com/test"
    }


# Test 1 : Token disponible
def test_get_headers(monkeypatch):

    monkeypatch.setenv(
        "GITHUB_TOKEN", "fake_test_token"
    )

    headers = get_headers()

    assert headers["Authorization"] == (
        "Bearer fake_test_token"
    )

    assert headers["Accept"] == (
        "application/vnd.github+json"
    )


# Test 2 : Token manquant
def test_missing_token(monkeypatch):

    monkeypatch.delenv(
        "GITHUB_TOKEN", raising=False
    )

    with pytest.raises(RuntimeError):

        get_headers()


# Test 3 : Filtrer les fichiers Python
@patch("app.services.github_client.get_headers")
@patch("app.services.github_client.requests.get")
def test_python_files_only(mock_get, mock_headers):

    mock_headers.return_value = {}

    mock_get.return_value.json.return_value = [
        make_file("app.py"),
        make_file("README.md"),
        make_file("index.js"),
        make_file("utils.py")
    ]

    mock_get.return_value.links = {}

    files = get_pr_files("owner", "repo", 1)

    assert len(files) == 2

    assert files[0]["filename"] == "app.py"
    assert files[1]["filename"] == "utils.py"


# Test 4 : Ignorer les fichiers supprimes
@patch("app.services.github_client.get_headers")
@patch("app.services.github_client.requests.get")
def test_ignore_deleted_files(mock_get, mock_headers):

    mock_headers.return_value = {}

    mock_get.return_value.json.return_value = [
        make_file("app.py", "modified"),
        make_file("old.py", "removed")
    ]

    mock_get.return_value.links = {}

    files = get_pr_files("owner", "repo", 1)

    assert len(files) == 1
    assert files[0]["filename"] == "app.py"


# Test 5 : Aucun fichier Python
@patch("app.services.github_client.get_headers")
@patch("app.services.github_client.requests.get")
def test_no_python_files(mock_get, mock_headers):

    mock_headers.return_value = {}

    mock_get.return_value.json.return_value = [
        make_file("README.md"),
        make_file("style.css")
    ]

    mock_get.return_value.links = {}

    assert get_pr_files("owner", "repo", 1) == []


# Test 6 : Pagination GitHub
@patch("app.services.github_client.get_headers")
@patch("app.services.github_client.requests.get")
def test_pagination(mock_get, mock_headers):

    mock_headers.return_value = {}

    page1 = Mock()

    page1.json.return_value = [
        make_file("app.py")
    ]

    page1.links = {
        "next": {
            "url": "https://api.github.com/test?page=2"
        }
    }

    page2 = Mock()

    page2.json.return_value = [
        make_file("utils.py")
    ]

    page2.links = {}

    mock_get.side_effect = [page1, page2]

    files = get_pr_files("owner", "repo", 1)

    assert len(files) == 2
    assert mock_get.call_count == 2


# Test 7 : Decoder le contenu Base64
@patch("app.services.github_client.get_headers")
@patch("app.services.github_client.requests.get")
def test_decode_file_content(mock_get, mock_headers):

    mock_headers.return_value = {}

    source = "print('Hello Reviewly')"

    encoded = base64.b64encode(
        source.encode("utf-8")
    ).decode("utf-8")

    mock_get.return_value.json.return_value = {
        "encoding": "base64",
        "content": encoded
    }

    result = get_file_content(
        "https://api.github.com/test"
    )

    assert result == source


# Test 8 : Encodage non pris en charge
@patch("app.services.github_client.get_headers")
@patch("app.services.github_client.requests.get")
def test_invalid_encoding(mock_get, mock_headers):

    mock_headers.return_value = {}

    mock_get.return_value.json.return_value = {
        "encoding": "unknown",
        "content": "test"
    }

    with pytest.raises(ValueError):

        get_file_content(
            "https://api.github.com/test"
        )


# Test 9 : Erreur API GitHub
@patch("app.services.github_client.get_headers")
@patch("app.services.github_client.requests.get")
def test_github_api_error(mock_get, mock_headers):

    mock_headers.return_value = {}

    mock_get.return_value.raise_for_status.side_effect = (
        requests.exceptions.HTTPError("403 Forbidden")
    )

    with pytest.raises(requests.exceptions.HTTPError):

        get_pr_files("owner", "repo", 1)


# Test 10 : Recuperation complete du code
@patch("app.services.github_client.get_file_content")
@patch("app.services.github_client.get_pr_files")
def test_get_pr_code(mock_files, mock_content):

    mock_files.return_value = [
        make_file("app.py")
    ]

    mock_content.return_value = "print('Hello')"

    files = get_pr_code("owner", "repo", 1)

    assert len(files) == 1
    assert files[0]["filename"] == "app.py"
    assert files[0]["content"] == "print('Hello')"

    mock_content.assert_called_once_with(
        "https://api.github.com/test"
    )


# Test 11 : PR sans fichier Python
@patch("app.services.github_client.get_file_content")
@patch("app.services.github_client.get_pr_files")
def test_get_pr_code_empty(mock_files, mock_content):

    mock_files.return_value = []

    result = get_pr_code("owner", "repo", 1)

    assert result == []

    mock_content.assert_not_called()


# Test 12 : Compter les modifications
def test_count_diff_changes():

    diff = (
        "@@ -1,2 +1,3 @@\n"
        "-old_value = 1\n"
        "+new_value = 2\n"
        "+print(new_value)\n"
        " print('Hello')"
    )

    additions, deletions = count_diff_changes(diff)

    assert additions == 2
    assert deletions == 1


# Test 13 : Diff complet
def test_valid_patch():

    diff = "@@ -0,0 +1 @@\n+print('Hello')"

    assert validate_patch(diff, 1, 0) is True


# Test 14 : Diff absent
def test_missing_patch():

    with pytest.raises(IncompleteDiffError):

        validate_patch("", 3, 0)


# Test 15 : Diff incomplet
def test_truncated_patch():

    diff = "@@ -0,0 +1,3 @@\n+print('Hello')"

    with pytest.raises(IncompleteDiffError):

        validate_patch(diff, 3, 0)


# Test 16 : Suppressions incoherentes
def test_incomplete_deletions():

    diff = (
        "@@ -1,2 +1 @@\n"
        "-old_value = 1\n"
        "+new_value = 2"
    )

    with pytest.raises(IncompleteDiffError):

        validate_patch(diff, 1, 2)


# Test 17 : Fichier sans modification
def test_no_content_changes():

    assert validate_patch("", 0, 0) is True


# Test 18 : GitHub retourne un diff incomplet
@patch("app.services.github_client.get_headers")
@patch("app.services.github_client.requests.get")
def test_github_incomplete_diff(
    mock_get,
    mock_headers
):

    mock_headers.return_value = {}

    file = make_file("app.py")

    file["additions"] = 10

    mock_get.return_value.json.return_value = [
        file
    ]

    mock_get.return_value.links = {}

    with pytest.raises(
        IncompleteDiffError,
        match="app.py"
    ):

        get_pr_files("owner", "repo", 1)
