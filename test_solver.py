"""Tests du solveur CP — 3 scénarios clés de la spec."""

from solver import solve_cp


def _emp(k, poste, nb, v1, v2=None, v3=None, priority=0, anc=None, hist=0, heures=35):
    return {"cpKey": k, "nom": k, "poste": poste, "nb_semaines": nb, "heures": heures,
            "voeu1": v1, "voeu2": v2 or [], "voeu3": v3 or [],
            "priority": priority, "anciennete": anc, "historique": hist}


def test_nominal_tout_voeu1():
    """Assez de couverture : tout le monde obtient son vœu 1."""
    emps = [
        _emp("caisse-1", "caisse", 2, [30, 31]),
        _emp("caisse-2", "caisse", 2, [32, 33]),
        _emp("caisse-3", "caisse", 2, [34, 35]),
    ]
    # 3×35h = 105h ; min 35h, marge 70h => large, tout le monde peut partir
    mins = {"caisse": {str(w): {"min": 35, "marge": 70} for w in range(30, 36)}}
    res = solve_cp({"semaines": list(range(30, 36)), "postes": ["caisse"],
                    "employes": emps, "minimums": mins})
    assert res["status"] == "OPTIMAL"
    assert res["planning"]["caisse-1"] == [30, 31]
    assert res["planning"]["caisse-2"] == [32, 33]
    assert res["rapport"] == []  # aucun compromis


def test_semaine_saturee_borne_le_deficit():
    """3 caissières (35h chacune, total 105h) veulent la semaine 30, mais la
    couverture exige 70h présentes (min 70, marge 0) : au plus 35h peuvent
    partir, donc 1 seule part en semaine 30, les autres sont décalées."""
    emps = [
        _emp("caisse-1", "caisse", 1, [30], [40]),
        _emp("caisse-2", "caisse", 1, [30], [41]),
        _emp("caisse-3", "caisse", 1, [30], [42]),
    ]
    mins = {"caisse": {str(w): {"min": 70, "marge": 0} for w in range(30, 43)}}
    res = solve_cp({"semaines": list(range(30, 43)), "postes": ["caisse"],
                    "employes": emps, "minimums": mins})
    assert res["status"] == "OPTIMAL"
    off_30 = sum(1 for k, sems in res["planning"].items() if 30 in sems)
    assert off_30 <= 1
    assert len([r for r in res["rapport"] if r["rang"] != "voeu1"]) == 2


def test_conflit_prioritaires_departage_anciennete():
    """Deux prioritaires (35h) veulent la même unique semaine libre ; couverture
    min 35h marge 0 sur 70h => un seul départ possible. Le plus ancien garde
    son vœu 1, l'autre est dégradé ET signalé."""
    emps = [
        _emp("caisse-1", "caisse", 1, [30], [40], priority=1, anc="2010-01-01"),
        _emp("caisse-2", "caisse", 1, [30], [41], priority=1, anc="2020-01-01"),
    ]
    mins = {"caisse": {str(w): {"min": 35, "marge": 0} for w in range(30, 42)}}
    res = solve_cp({"semaines": list(range(30, 42)), "postes": ["caisse"],
                    "employes": emps, "minimums": mins})
    assert res["status"] == "OPTIMAL"
    assert res["planning"]["caisse-1"] == [30]
    assert res["planning"]["caisse-2"] == [41]
    deg = [r for r in res["rapport"] if r["cpKey"] == "caisse-2"]
    assert deg and deg[0]["degrade_prioritaire"] is True


def test_heures_fractionnaires():
    """Les heures fractionnaires (36,75h) sont gérées exactement (échelle ×4).
    acc-1 (36,75h, prioritaire) + acc-2 (26h), total 62,75h. min 26h marge 0 =>
    plafond 36,75h : une seule des deux peut partir la semaine 30. La prioritaire
    garde son vœu 1 (30), l'autre est décalée — et le plafond 36,75 n'est
    respecté que si les heures fractionnaires sont exactes."""
    emps = [
        _emp("acc-1", "accueil", 1, [30], [40], priority=1, anc="2010-01-01", heures=36.75),
        _emp("acc-2", "accueil", 1, [30], [41], heures=26),
    ]
    mins = {"accueil": {str(w): {"min": 26, "marge": 0} for w in range(30, 42)}}
    res = solve_cp({"semaines": list(range(30, 42)), "postes": ["accueil"],
                    "employes": emps, "minimums": mins})
    assert res["status"] == "OPTIMAL"
    assert res["planning"]["acc-1"] == [30]   # prioritaire à 36,75h : tient pile sous le plafond
    assert res["planning"]["acc-2"] == [41]   # décalée sur son vœu 2


def test_nb_semaines_toujours_respecte():
    """Le nombre de semaines demandé n'est jamais réduit."""
    emps = [_emp("caisse-1", "caisse", 3, [30, 31, 32], [40, 41, 42])]
    mins = {"caisse": {str(w): {"min": 0, "marge": 200} for w in range(30, 43)}}
    res = solve_cp({"semaines": list(range(30, 43)), "postes": ["caisse"],
                    "employes": emps, "minimums": mins})
    assert res["status"] == "OPTIMAL"
    assert len(res["planning"]["caisse-1"]) == 3
