
import pytest

from unittest.mock import patch

from app.services.static_analysis import run_static_analysis


# Fichier Python fictif
@pytest.fixture
def python_file():

    return {
        "filename": "app.py",
        "status": "added",
        "additions": 3,
        "deletions": 0,
        "patch": "@@ -0,0 +1 @@\n+print('Hello')",
        "content": "print('Hello')"
    }


# Creer une remarque fictive
def make_remark(filename, line, tool):

    return {
        "fichier": filename,
        "ligne": line,
        "agent": "securite",
        "severite": "moyen",
        "message": f"Probleme detecte par {tool}",
        "suggestion": "Corriger le code",
        "detecte_par": [tool]
    }


# Test 1 : Analyse reussie avec les deux outils
@patch("app.services.static_analysis.analyze_with_semgrep")
@patch("app.services.static_analysis.analyze_with_bandit")
def test_successful_analysis(
    mock_bandit, mock_semgrep, python_file
):

    mock_bandit.return_value = [
        make_remark("app.py", 1, "bandit")
    ]

    mock_semgrep.return_value = [
        make_remark("app.py", 1, "semgrep")
    ]

    result = run_static_analysis([python_file])

    assert len(result["remarques"]) == 2
    assert result["erreurs"] == []

    mock_bandit.assert_called_once_with(python_file)
    mock_semgrep.assert_called_once_with(python_file)


# Test 2 : Aucune vulnerabilite detectee
@patch("app.services.static_analysis.analyze_with_semgrep")
@patch("app.services.static_analysis.analyze_with_bandit")
def test_no_findings(
    mock_bandit, mock_semgrep, python_file
):

    mock_bandit.return_value = []
    mock_semgrep.return_value = []

    result = run_static_analysis([python_file])

    assert result["remarques"] == []
    assert result["erreurs"] == []


# Test 3 : Aucun fichier Python
@patch("app.services.static_analysis.analyze_with_semgrep")
@patch("app.services.static_analysis.analyze_with_bandit")
def test_empty_files(mock_bandit, mock_semgrep):

    result = run_static_analysis([])

    assert result["remarques"] == []
    assert result["erreurs"] == []

    mock_bandit.assert_not_called()
    mock_semgrep.assert_not_called()


# Test 4 : Erreur Bandit
@patch("app.services.static_analysis.analyze_with_semgrep")
@patch("app.services.static_analysis.analyze_with_bandit")
def test_bandit_error(
    mock_bandit, mock_semgrep, python_file
):

    mock_bandit.side_effect = RuntimeError(
        "Bandit failed"
    )

    mock_semgrep.return_value = [
        make_remark("app.py", 1, "semgrep")
    ]

    result = run_static_analysis([python_file])

    assert len(result["remarques"]) == 1
    assert len(result["erreurs"]) == 1

    assert result["erreurs"][0]["outil"] == "bandit"
    assert result["erreurs"][0]["fichier"] == "app.py"
    assert result["erreurs"][0]["erreur"] == "RuntimeError"

    mock_semgrep.assert_called_once()


# Test 5 : Erreur Semgrep
@patch("app.services.static_analysis.analyze_with_semgrep")
@patch("app.services.static_analysis.analyze_with_bandit")
def test_semgrep_error(
    mock_bandit, mock_semgrep, python_file
):

    mock_bandit.return_value = [
        make_remark("app.py", 1, "bandit")
    ]

    mock_semgrep.side_effect = RuntimeError(
        "Semgrep failed"
    )

    result = run_static_analysis([python_file])

    assert len(result["remarques"]) == 1
    assert len(result["erreurs"]) == 1

    assert result["erreurs"][0]["outil"] == "semgrep"


# Test 6 : Les deux outils echouent
@patch("app.services.static_analysis.analyze_with_semgrep")
@patch("app.services.static_analysis.analyze_with_bandit")
def test_both_tools_fail(
    mock_bandit, mock_semgrep, python_file
):

    mock_bandit.side_effect = RuntimeError(
        "Bandit failed"
    )

    mock_semgrep.side_effect = RuntimeError(
        "Semgrep failed"
    )

    result = run_static_analysis([python_file])

    assert result["remarques"] == []
    assert len(result["erreurs"]) == 2

    tools = {
        error["outil"]
        for error in result["erreurs"]
    }

    assert tools == {"bandit", "semgrep"}


# Test 7 : Analyse de plusieurs fichiers
@patch("app.services.static_analysis.analyze_with_semgrep")
@patch("app.services.static_analysis.analyze_with_bandit")
def test_multiple_files(
    mock_bandit, mock_semgrep, python_file
):

    second_file = {
        **python_file,
        "filename": "utils.py"
    }

    mock_bandit.side_effect = lambda file: [
        make_remark(file["filename"], 1, "bandit")
    ]

    mock_semgrep.side_effect = lambda file: [
        make_remark(file["filename"], 1, "semgrep")
    ]

    result = run_static_analysis([
        python_file,
        second_file
    ])

    assert len(result["remarques"]) == 4
    assert result["erreurs"] == []

    assert mock_bandit.call_count == 2
    assert mock_semgrep.call_count == 2


# Test 8 : Tri des remarques par ligne
@patch("app.services.static_analysis.analyze_with_semgrep")
@patch("app.services.static_analysis.analyze_with_bandit")
def test_sorted_remarks(
    mock_bandit, mock_semgrep, python_file
):

    mock_bandit.return_value = [
        make_remark("app.py", 21, "bandit"),
        make_remark("app.py", 6, "bandit")
    ]

    mock_semgrep.return_value = [
        make_remark("app.py", 10, "semgrep")
    ]

    result = run_static_analysis([python_file])

    lines = [
        remark["ligne"]
        for remark in result["remarques"]
    ]

    assert lines == [6, 10, 21]


# Test 9 : Conserver les remarques sur la meme ligne
@patch("app.services.static_analysis.analyze_with_semgrep")
@patch("app.services.static_analysis.analyze_with_bandit")
def test_preserve_same_line_findings(
    mock_bandit, mock_semgrep, python_file
):

    mock_bandit.return_value = [
        make_remark("app.py", 10, "bandit")
    ]

    mock_semgrep.return_value = [
        make_remark("app.py", 10, "semgrep")
    ]

    result = run_static_analysis([python_file])

    assert len(result["remarques"]) == 2

    assert result["remarques"][0]["ligne"] == 10
    assert result["remarques"][1]["ligne"] == 10


# Test 10 : Continuer apres une erreur sur un fichier
@patch("app.services.static_analysis.analyze_with_semgrep")
@patch("app.services.static_analysis.analyze_with_bandit")
def test_continue_after_file_error(
    mock_bandit, mock_semgrep, python_file
):

    second_file = {
        **python_file,
        "filename": "utils.py"
    }

    mock_bandit.side_effect = [
        RuntimeError("Analysis failed"),
        [make_remark("utils.py", 1, "bandit")]
    ]

    mock_semgrep.return_value = []

    result = run_static_analysis([
        python_file,
        second_file
    ])

    assert len(result["erreurs"]) == 1
    assert len(result["remarques"]) == 1

    assert result["remarques"][0]["fichier"] == "utils.py"

    assert mock_bandit.call_count == 2
    assert mock_semgrep.call_count == 2
