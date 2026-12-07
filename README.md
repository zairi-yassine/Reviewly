# Plateforme de revue de code assistée par agents LLM

## Structure du projet
- `backend/` : API FastAPI (Webhooks, GitHub API, Base de données)
- `orchestrator/` : Orchestration LangGraph et agents LLM
- `frontend/` : Interface Next.js
- `tests/data/` : Jeu de données (PRs de test)

## Installation
1. Copier `.env.example` vers `.env` et remplir les variables.
2. Lancer la base de données : `docker-compose up -d db`
3. Backend : `cd backend && pip install -r requirements.txt && uvicorn app.main:app --reload`
4. Frontend : `cd frontend && npm install && npm run dev`

## Documentation technique

- [Lot 2 - Intégration GitHub, analyse statique et publication des commentaires](docs/LOT2_GITHUB_INTEGRATION.md)
