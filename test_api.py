"""Test de l'endpoint HTTP (auth + résolution) via TestClient, sans serveur."""
import json, os, pathlib
os.environ["CP_SOLVER_TOKEN"] = "test-token"

from fastapi.testclient import TestClient
from app import app

client = TestClient(app)


def test_health():
    assert client.get("/health").json()["status"] == "ok"


def test_auth_refuse_sans_token():
    r = client.post("/solve-cp", json={"semaines": [30], "employes": []})
    assert r.status_code == 401


def test_solve_avec_sample_payload():
    payload = json.loads(pathlib.Path(__file__).with_name("sample_payload.json").read_text(encoding="utf-8"))
    r = client.post("/solve-cp", json=payload, headers={"Authorization": "Bearer test-token"})
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "OPTIMAL"
    # Maria est prioritaire (anc. 2012) → doit obtenir son vœu 1 [30,31]
    assert data["planning"]["caisse-1"] == [30, 31]
    # chaque employé a bien son nb de semaines
    for k in ("caisse-1", "caisse-2", "caisse-3", "accueil-12"):
        assert len(data["planning"][k]) == 2
