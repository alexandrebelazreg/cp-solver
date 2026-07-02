"""Tests du solveur CP — 3 scénarios clés de la spec."""

from solver import solve_cp


def _emp(k, poste, nb, v1, v2=None, v3=None, priority=0, anc=None, hist=0):
    return {"cpKey": k, "nom": k, "poste": poste, "nb_semaines": nb,
            "voeu1": v1, "voeu2": v2 or [], "voeu3": v3 or [],
            "priority": priority, "anciennete": anc, "historique": hist}


def test_nominal_tout_voeu1():
    """Assez de couverture : tout le monde obtient son vœu 1."""
    emps = [
        _emp("caisse-1", "caisse", 2, [30, 31]),
        _emp("caisse-2", "caisse", 2, [32, 33]),
        _emp("caisse-3", "caisse", 2, [34, 35]),
    ]
    mins = {"caisse": {str(w): {"min": 1, "marge": 2} for w in range(30, 36)}}
    res = solve_cp({"semaines": list(range(30, 36)), "postes": ["caisse"],
                    "employes": emps, "minimums": mins})
    assert res["status"] == "OPTIMAL"
    assert res["planning"]["caisse-1"] == [30, 31]
    assert res["planning"]["caisse-2"] == [32, 33]
    assert res["rapport"] == []  # aucun compromis


def test_semaine_saturee_borne_le_deficit():
    """3 caissières veulent la même semaine 30, mais la couverture n'autorise
    qu'un seul départ ce jour-là (min 2 sur 3, marge 0) : le déficit est borné,
    donc au plus 1 part en semaine 30 et les autres sont décalés."""
    emps = [
        _emp("caisse-1", "caisse", 1, [30], [40]),
        _emp("caisse-2", "caisse", 1, [30], [41]),
        _emp("caisse-3", "caisse", 1, [30], [42]),
    ]
    mins = {"caisse": {str(w): {"min": 2, "marge": 0} for w in range(30, 43)}}
    res = solve_cp({"semaines": list(range(30, 43)), "postes": ["caisse"],
                    "employes": emps, "minimums": mins})
    assert res["status"] == "OPTIMAL"
    # Au plus 1 personne absente la semaine 30 (3 employés, min 2, marge 0)
    off_30 = sum(1 for k, sems in res["planning"].items() if 30 in sems)
    assert off_30 <= 1
    # Les deux autres sont décalés sur leur vœu 2 → signalés au rapport
    assert len([r for r in res["rapport"] if r["rang"] != "voeu1"]) == 2


def test_conflit_prioritaires_departage_anciennete():
    """Deux prioritaires veulent la même unique semaine libre ; le plus ancien
    garde son vœu 1, l'autre est dégradé ET signalé."""
    emps = [
        _emp("caisse-1", "caisse", 1, [30], [40], priority=1, anc="2010-01-01"),
        _emp("caisse-2", "caisse", 1, [30], [41], priority=1, anc="2020-01-01"),
    ]
    # min 1 sur 2, marge 0 => un seul départ possible par semaine
    mins = {"caisse": {str(w): {"min": 1, "marge": 0} for w in range(30, 42)}}
    res = solve_cp({"semaines": list(range(30, 42)), "postes": ["caisse"],
                    "employes": emps, "minimums": mins})
    assert res["status"] == "OPTIMAL"
    # Le plus ancien (caisse-1) garde la semaine 30
    assert res["planning"]["caisse-1"] == [30]
    assert res["planning"]["caisse-2"] == [41]
    # caisse-2 est signalé comme prioritaire dégradé
    deg = [r for r in res["rapport"] if r["cpKey"] == "caisse-2"]
    assert deg and deg[0]["degrade_prioritaire"] is True


def test_nb_semaines_toujours_respecte():
    """Le nombre de semaines demandé n'est jamais réduit."""
    emps = [_emp("caisse-1", "caisse", 3, [30, 31, 32], [40, 41, 42])]
    mins = {"caisse": {str(w): {"min": 0, "marge": 5} for w in range(30, 43)}}
    res = solve_cp({"semaines": list(range(30, 43)), "postes": ["caisse"],
                    "employes": emps, "minimums": mins})
    assert res["status"] == "OPTIMAL"
    assert len(res["planning"]["caisse-1"]) == 3
