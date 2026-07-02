"""
Service de résolution des congés payés — Optimacaisse.

Solveur de contraintes exact (OR-Tools CP-SAT) qui attribue les semaines de CP
à l'équipe (caisse / accueil / drive) en maximisant le respect des vœux sous
contraintes dures (nb de semaines exact, couverture magasin plafonnée, priorité
familiale L.3141-16), par optimisation lexicographique globale.

Exposé en HTTP pour être appelé depuis l'app Optimacaisse (navigateur).
Voir README.md pour le déploiement.
"""

import os
from typing import Optional

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from solver import solve_cp  # logique pure, testable sans le serveur

API_TOKEN = os.environ.get("CP_SOLVER_TOKEN", "")

app = FastAPI(title="Optimacaisse — Solveur CP", version="1.0")

# L'app est servie depuis un fichier statique / Netlify / localhost : on autorise
# toutes les origines mais on protège l'accès par un token Bearer.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["POST", "GET", "OPTIONS"],
    allow_headers=["*"],
)


class Employe(BaseModel):
    cpKey: str
    nom: str
    poste: str
    nb_semaines: int = 0
    heures: float = 0.0  # heures de contrat/sem (pèsent dans la couverture)
    voeu1: list[int] = Field(default_factory=list)
    voeu2: list[int] = Field(default_factory=list)
    voeu3: list[int] = Field(default_factory=list)
    priority: int = 0
    anciennete: Optional[str] = None  # 'YYYY-MM-DD'
    historique: int = 0


class SeuilSemaine(BaseModel):
    min: float = 0.0    # heures minimales présentes
    marge: float = 0.0  # heures de déficit tolérées


class SolveRequest(BaseModel):
    semaines: list[int]
    postes: list[str] = Field(default_factory=lambda: ["caisse", "accueil", "drive"])
    employes: list[Employe]
    # minimums[poste][str(semaine)] = {min, marge}
    minimums: dict[str, dict[str, SeuilSemaine]] = Field(default_factory=dict)
    max_seconds: float = 20.0


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/solve-cp")
def solve_cp_endpoint(req: SolveRequest, authorization: str = Header(default="")):
    if API_TOKEN:
        expected = f"Bearer {API_TOKEN}"
        if authorization != expected:
            raise HTTPException(status_code=401, detail="Token invalide")

    payload = req.model_dump()
    result = solve_cp(payload)
    if result["status"] not in ("OPTIMAL",):
        # On ne renvoie jamais un planning non prouvé optimal comme s'il l'était :
        # le statut est transmis tel quel, l'app décidera d'alerter.
        return result
    return result
