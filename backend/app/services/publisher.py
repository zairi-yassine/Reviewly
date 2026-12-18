
from app.services.comments import (
    publish_comment,
    is_commit_current
)

from app.services.sanitizer import sanitize_remark


def publish_remarks(
    owner,
    repo,
    pr_number,
    commit_sha,
    remarks
):

    summary = {
        "total": len(remarks),
        "published": 0,
        "skipped": 0,
        "errors": 0,
        "unprocessed": 0,
        "status": "completed"
    }

    for remark in remarks:

        try:

            # Verification du commit actuel
            if not is_commit_current(
                owner, repo, pr_number, commit_sha
            ):

                print("[Publication] Commit obsolete")

                summary["status"] = "outdated"

                break

            # Protection des informations sensibles
            safe_remark = sanitize_remark(remark)

            # Publication du commentaire
            result = publish_comment(
                owner,
                repo,
                pr_number,
                commit_sha,
                safe_remark
            )

            if result["status"] == "published":

                summary["published"] += 1

            elif result["status"] == "skipped":

                summary["skipped"] += 1

                if result.get("reason") == "outdated_commit":

                    summary["status"] = "outdated"

                    break

            else:

                raise ValueError(
                    "Statut de publication inconnu"
                )

        except Exception as e:

            summary["errors"] += 1

            print(
                f"[Publication] Erreur : "
                f"{type(e).__name__}"
            )

    # Calcul des remarques non traitees
    summary["unprocessed"] = (
        summary["total"]
        - summary["published"]
        - summary["skipped"]
        - summary["errors"]
    )

    # Determination du statut final
    if summary["status"] != "outdated":

        if summary["errors"] > 0:

            summary["status"] = "completed_with_errors"

        else:

            summary["status"] = "completed"

    print("[Publication] Resume :", summary)

    return summary
