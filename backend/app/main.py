from fastapi import FastAPI

app = FastAPI(title="Code Review Agents API")

@app.get("/")
def read_root():
    return {"message": "Bienvenue sur l'API de revue de code"}
