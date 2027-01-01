# Je garde ce dossier pour la structure initiale du projet, mais le graphe
# LangGraph réel vit dans backend/app/services/orchestrator.py : le
# Dockerfile du backend ne copie que backend/, donc un orchestrateur placé
# ici n'existerait pas dans le conteneur qui reçoit les webhooks.
print("Orchestrateur : voir backend/app/services/orchestrator.py")
