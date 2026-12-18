
import os
import base64
import requests

from app.services.diff_parser import (
    validate_patch,
    IncompleteDiffError
)


GITHUB_API_URL = "https://api.github.com"


# 1. Configuration de l'authentification
def get_headers():

    token = os.getenv("GITHUB_TOKEN")

    if not token:
        raise RuntimeError("GITHUB_TOKEN manquant")

    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json"
    }


# 2. Recuperation des fichiers Python de la PR
def get_pr_files(owner, repo, pr_number):

    url = (
        f"{GITHUB_API_URL}/repos/"
        f"{owner}/{repo}/pulls/{pr_number}/files"
    )

    python_files = []

    while url:

        response = requests.get(
            url,
            headers=get_headers(),
            timeout=30
        )

        response.raise_for_status()

        for file in response.json():

            if (
                file["filename"].endswith(".py")
                and file["status"] != "removed"
            ):

                filename = file["filename"]
                additions = file["additions"]
                deletions = file["deletions"]
                patch = file.get("patch") or ""

                # Verification du diff
                try:

                    validate_patch(
                        patch,
                        additions,
                        deletions
                    )

                except IncompleteDiffError as e:

                    print(
                        f"[GitHub] Diff incomplet : "
                        f"{filename}"
                    )

                    raise IncompleteDiffError(
                        f"{filename} : {e}"
                    ) from e

                python_files.append({
                    "filename": filename,
                    "status": file["status"],
                    "additions": additions,
                    "deletions": deletions,
                    "patch": patch,
                    "contents_url": file["contents_url"]
                })

        url = response.links.get(
            "next", {}
        ).get("url")

    return python_files


# 3. Recuperation du contenu complet
def get_file_content(contents_url):

    response = requests.get(
        contents_url,
        headers=get_headers(),
        timeout=30
    )

    response.raise_for_status()

    data = response.json()

    if data.get("encoding") != "base64":

        raise ValueError(
            "Encodage non pris en charge"
        )

    content = base64.b64decode(
        data["content"]
    )

    return content.decode("utf-8")


# 4. Recuperation des fichiers avec leur code
def get_pr_code(owner, repo, pr_number):

    files = get_pr_files(
        owner, repo, pr_number
    )

    for file in files:

        file["content"] = get_file_content(
            file["contents_url"]
        )

    return files
