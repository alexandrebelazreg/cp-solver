# cp-solver — Solveur de congés payés Optimacaisse

Service HTTP qui résout l'attribution des congés payés par **OR-Tools CP-SAT**
(solveur de contraintes exact, optimalité globale garantie). Appelé par l'app
Optimacaisse depuis le navigateur.

## Contenu

- `solver.py` — cœur du solveur (logique pure, testable). Modèle CP-SAT +
  optimisation lexicographique en 7 passes.
- `app.py` — endpoint FastAPI `POST /solve-cp` (+ `GET /health`), protégé par
  un token Bearer, CORS ouvert.
- `test_solver.py`, `test_api.py` — tests (`pytest`).
- `sample_payload.json` — exemple de requête.
- `Dockerfile`, `requirements.txt` — packaging.

## Lancer en local

```bash
pip install -r requirements.txt
export CP_SOLVER_TOKEN=un-secret-de-votre-choix   # Windows: set CP_SOLVER_TOKEN=...
uvicorn app:app --port 8080
# test :
curl -X POST http://127.0.0.1:8080/solve-cp \
  -H "Authorization: Bearer un-secret-de-votre-choix" \
  -H "Content-Type: application/json" \
  --data @sample_payload.json
```

## Tests

```bash
pip install -r requirements.txt pytest
pytest -v
```

## Déploiement (Render — recommandé, free tier)

1. Pousser ce dossier `cp-solver/` dans un dépôt Git (GitHub).
2. Sur [render.com](https://render.com) → **New → Web Service** → connecter le
   dépôt, racine = `cp-solver/`, runtime **Docker** (le `Dockerfile` est détecté).
3. **Environment → Add** : `CP_SOLVER_TOKEN` = un secret long et aléatoire.
4. Déployer. Render fournit une URL type `https://cp-solver-xxxx.onrender.com`.
5. Dans l'app Optimacaisse, renseigner cette URL dans `CP_SOLVER_URL` et le même
   token (voir la config de l'app).

> Note : le free tier Render met le service en veille après inactivité ; le
> premier appel de la journée prend ~30 s à réveiller le service. Le calcul CP
> étant une opération ponctuelle (1-2×/an), c'est sans conséquence.

Alternatives équivalentes : **Fly.io** (`fly launch` détecte le Dockerfile) ou
**Google Cloud Run** (`gcloud run deploy --source .`).

## Contrat de l'API

`POST /solve-cp` — corps JSON : voir `sample_payload.json`.
Réponse : `{ "status": "OPTIMAL" | ..., "planning": {cpKey: [semaines]},
"rapport": [{cpKey, nom, poste, rang, degrade_prioritaire, semaines, raison}] }`.

L'app doit **exiger `status == "OPTIMAL"`** avant d'appliquer le planning ; tout
autre statut (INFEASIBLE, FEASIBLE non prouvé, INFEASIBLE_INPUT) est une alerte,
jamais un planning silencieusement accepté.
