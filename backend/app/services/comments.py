
import hashlib
import json
import requests
from app.services.sanitizer import sanitize_remark
from threading import Lock

publication_lock = Lock()

from app.services.github_client import (
    GITHUB_API_URL,
    get_headers
)


# ---------- Recuperer le commit de la PR ----------

def get_pr_head_sha(owner, repo, pr_number):

    url = (
        f"{GITHUB_API_URL}/repos/{owner}/{repo}"
        f"/pulls/{pr_number}"
    )

    response = requests.get(
        url,
        headers=get_headers(),
        timeout=30
    )

    response.raise_for_status()

    return response.json()["head"]["sha"]


def is_commit_current(owner, repo, pr_number, commit_sha):

    current_sha = get_pr_head_sha(
        owner,
        repo,
        pr_number
    )

    return current_sha == commit_sha


# ---------- Generer une empreinte unique ----------

def generate_fingerprint(commit_sha, remark):

    data = {
        "commit": commit_sha,
        "fichier": remark["fichier"],
        "ligne": remark["ligne"],
        "agent": remark["agent"],
        "message": remark["message"]
    }

    raw = json.dumps(
        data,
        sort_keys=True,
        ensure_ascii=False
    )

    return hashlib.sha256(
        raw.encode("utf-8")
    ).hexdigest()


# ---------- Recuperer les commentaires existants ----------

def get_existing_comments(owner, repo, pr_number):

    url = (
        f"{GITHUB_API_URL}/repos/{owner}/{repo}"
        f"/pulls/{pr_number}/comments?per_page=100"
    )

    comments = []

    while url:

        response = requests.get(
            url,
            headers=get_headers(),
            timeout=30
        )

        response.raise_for_status()

        comments.extend(response.json())

        url = response.links.get(
            "next", {}
        ).get("url")

    return comments


# ---------- Verifier si le commentaire existe ----------

def comment_exists(
    owner,
    repo,
    pr_number,
    fingerprint
):

    marker = f"<!-- reviewly:{fingerprint} -->"

    comments = get_existing_comments(
        owner,
        repo,
        pr_number
    )

    for comment in comments:

        if marker in comment.get("body", ""):
            return True

    return False


# ---------- Construire le commentaire ----------

def format_comment(remark):

    severity_labels = {
        "critique": "🔴 Critique",
        "eleve": "🟠 Élevée",
        "moyen": "🟡 Moyenne",
        "faible": "🔵 Faible"
    }

    agent_labels = {
        "securite": "Sécurité",
        "qualite": "Qualité",
        "performance": "Performance",
        "tests": "Tests"
    }

    severity = severity_labels.get(
        remark["severite"],
        remark["severite"]
    )

    agent = agent_labels.get(
        remark["agent"],
        remark["agent"]
    )

    tools = ", ".join(remark["detecte_par"])

    return (
        "### 🤖 Reviewly - Revue de code\n\n"
        f"**Sévérité :** {severity}\n\n"
        f"**Agent :** {agent}\n\n"
        f"**Problème :** {remark['message']}\n\n"
        f"**Suggestion :** {remark['suggestion']}\n\n"
        f"**Détecté par :** {tools}"
    )


# ---------- Publier sans doublon ----------

def _publish_comment(
    owner,
    repo,
    pr_number,
    commit_sha,
    remark
):

    # Verifier que le commit analyse est toujours actuel
    if not is_commit_current(
        owner,
        repo,
        pr_number,
        commit_sha
    ):

        print(
            "[GitHub] Publication ignoree : "
            "le commit a change"
        )

        return {
            "status": "skipped",
            "reason": "outdated_commit"
        }

    # 1. Masquer les informations sensibles
    remark = sanitize_remark(remark)

    # 2. Generer l'empreinte apres nettoyage
    fingerprint = generate_fingerprint(
        commit_sha,
        remark
    )

    # 3. Verifier les doublons
    if comment_exists(
        owner,
        repo,
        pr_number,
        fingerprint
    ):

        print(
            f"[GitHub] Doublon ignore : "
            f"{remark['fichier']}:{remark['ligne']}"
        )

        return {
            "status": "skipped",
            "reason": "duplicate"
        }

    # 4. Construire le commentaire nettoye
    body = format_comment(remark)

    body += f"\n\n<!-- reviewly:{fingerprint} -->"

    url = (
        f"{GITHUB_API_URL}/repos/{owner}/{repo}"
        f"/pulls/{pr_number}/comments"
    )

    payload = {
        "body": body,
        "commit_id": commit_sha,
        "path": remark["fichier"],
        "line": remark["ligne"],
        "side": "RIGHT"
    }

    # 5. Publier sur GitHub
    response = requests.post(
        url,
        headers=get_headers(),
        json=payload,
        timeout=30
    )

    response.raise_for_status()

    result = response.json()

    print(
        f"[GitHub] Commentaire publie : "
        f"{remark['fichier']}:{remark['ligne']}"
    )

    return {
        "status": "published",
        "comment_id": result["id"],
        "html_url": result["html_url"]
    }


def publish_comment(
    owner,
    repo,
    pr_number,
    commit_sha,
    remark
):

    with publication_lock:

        return _publish_comment(
            owner,
            repo,
            pr_number,
            commit_sha,
            remark
        )