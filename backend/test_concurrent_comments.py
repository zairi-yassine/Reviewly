
from concurrent.futures import ThreadPoolExecutor

from app.services.comments import (
    get_pr_head_sha,
    publish_comment
)

owner = "Maryem-M-c"
repo = "reviewly-demo"
pr_number = 1

sha = get_pr_head_sha(owner, repo, pr_number)

remark = {
    "fichier": "app.py",
    "ligne": 16,
    "agent": "securite",
    "severite": "faible",
    "message": "Test concurrence : exception ignoree.",
    "suggestion": "Gerer explicitement les exceptions.",
    "detecte_par": ["bandit"]
}


def test_publication(number):

    result = publish_comment(
        owner,
        repo,
        pr_number,
        sha,
        remark
    )

    print(f"TEST {number}: {result}")

    return result


with ThreadPoolExecutor(max_workers=3) as executor:

    results = list(
        executor.map(test_publication, [1, 2, 3])
    )


published = sum(
    r["status"] == "published"
    for r in results
)

skipped = sum(
    r["status"] == "skipped"
    and r.get("reason") == "duplicate"
    for r in results
)

print("\n--- RESULTAT FINAL ---")
print("Commentaires publies :", published)
print("Doublons ignores :", skipped)

assert published == 1
assert skipped == 2

print("TEST REUSSI")
