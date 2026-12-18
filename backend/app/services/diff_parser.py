
import re


# Exception pour les diffs incomplets
class IncompleteDiffError(ValueError):
    pass


# Recuperer les numeros des lignes ajoutees
def get_added_lines(patch):

    added_lines = []
    current_line = 0

    for line in patch.splitlines():

        # Debut d'un bloc de modifications
        if line.startswith("@@"):

            match = re.match(
                r"@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@",
                line
            )

            if match:
                current_line = int(match.group(1))

        # Ligne ajoutee
        elif line.startswith("+"):
            added_lines.append(current_line)
            current_line += 1

        # Ligne supprimee
        elif line.startswith("-"):
            continue

        # Ligne inchangee
        elif line.startswith(" "):
            current_line += 1

    return added_lines


# Compter les lignes ajoutees et supprimees
def count_diff_changes(patch):

    additions = 0
    deletions = 0
    in_hunk = False

    for line in patch.splitlines():

        if line.startswith("@@"):

            in_hunk = bool(re.match(
                r"@@ -\d+(?:,\d+)? \+\d+(?:,\d+)? @@",
                line
            ))

        elif in_hunk:

            if line.startswith("+"):
                additions += 1

            elif line.startswith("-"):
                deletions += 1

    return additions, deletions


# Verifier que le diff est complet
def validate_patch(patch, additions, deletions):

    # Fichier sans modification de contenu
    if additions == 0 and deletions == 0:

        if not patch:
            return True

    # Diff absent alors que le fichier a change
    if not isinstance(patch, str) or not patch.strip():

        raise IncompleteDiffError(
            "Diff manquant"
        )

    actual_additions, actual_deletions = (
        count_diff_changes(patch)
    )

    # Comparer avec les statistiques GitHub
    if (
        actual_additions != additions
        or actual_deletions != deletions
    ):

        raise IncompleteDiffError(
            "Diff incomplet : "
            f"additions {actual_additions}/{additions}, "
            f"deletions {actual_deletions}/{deletions}"
        )

    return True
