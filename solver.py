"""
Cœur du solveur CP (OR-Tools CP-SAT), logique pure et testable.

Modèle : x[i,w] = employé i en congé la semaine w.
Contraintes dures : nb de semaines exact, un seul statut par employé
(vœu1/2/3 complet ou mélange), couverture par poste/semaine plafonnée par
la marge de déficit, priorité familiale L.3141-16 (avec clause d'échappement
tranchée par ancienneté).
Objectif : optimisation lexicographique en 7 passes (ordre figé par la spec),
chaque optimum étant transformé en contrainte pour la passe suivante.
"""

from ortools.sat.python import cp_model


def _rang_du(assigned: set[int], voeux: list[list[int]]) -> str:
    """Retourne 'voeu1'|'voeu2'|'voeu3' si l'assignation correspond exactement
    à un vœu complet (le plus petit rang gagne), sinon 'mixte'."""
    for r in range(3):
        v = voeux[r]
        if v and assigned == set(v):
            return f"voeu{r + 1}"
    return "mixte"


def solve_cp(payload: dict) -> dict:
    semaines = list(payload["semaines"])
    postes = payload.get("postes") or ["caisse", "accueil", "drive"]
    emps = payload["employes"]
    minimums = payload.get("minimums") or {}
    max_seconds = float(payload.get("max_seconds") or 20.0)

    model = cp_model.CpModel()

    # --- Préparation par employé -------------------------------------------
    for e in emps:
        e["voeux"] = [list(e.get("voeu1") or []), list(e.get("voeu2") or []), list(e.get("voeu3") or [])]
        nb = int(e.get("nb_semaines") or 0)
        if nb <= 0:  # nb obligatoire ; à défaut, on prend la taille du vœu 1
            nb = len(e["voeux"][0])
        e["nb"] = nb
        # Semaines candidates = union des vœux, restreinte à la période
        union = sorted({w for v in e["voeux"] for w in v if w in semaines})
        e["candidates"] = union

    # Signale les employés dont le nb demandé dépasse les semaines proposées
    infeasibles = [e["cpKey"] for e in emps if e["nb"] > len(e["candidates"])]
    if infeasibles:
        return {
            "status": "INFEASIBLE_INPUT",
            "message": "Employé(s) dont le nombre de semaines demandé dépasse "
                       "les semaines proposées dans leurs vœux : " + ", ".join(infeasibles),
            "planning": {},
            "rapport": [],
        }

    # --- Variables ----------------------------------------------------------
    x = {}          # (cpKey, w) -> BoolVar
    satisfied = {}  # (cpKey, r) -> BoolVar   (r in {1,2,3} si vœu r "complet" possible)
    mixed = {}      # cpKey -> BoolVar
    best_overlap = {}  # cpKey -> IntVar (meilleur recouvrement avec un vœu)

    for e in emps:
        k = e["cpKey"]
        for w in e["candidates"]:
            x[(k, w)] = model.NewBoolVar(f"x_{k}_{w}")
        if e["candidates"]:
            model.Add(sum(x[(k, w)] for w in e["candidates"]) == e["nb"])
        else:
            e["nb"] = 0  # rien à placer

        valid_r = []
        for r in range(3):
            v = e["voeux"][r]
            if v and len(v) == e["nb"] and e["nb"] > 0:
                s = model.NewBoolVar(f"sat_{k}_{r+1}")
                satisfied[(k, r + 1)] = s
                valid_r.append(r + 1)
                # s=1  =>  x correspond EXACTEMENT au vœu r
                vset = set(v)
                for w in e["candidates"]:
                    model.Add(x[(k, w)] == (1 if w in vset else 0)).OnlyEnforceIf(s)
        m = model.NewBoolVar(f"mix_{k}")
        mixed[k] = m
        model.Add(sum(satisfied[(k, r)] for r in valid_r) + m == 1)

        # Recouvrement avec chaque vœu (pour mesurer le degré de mélange)
        if e["candidates"]:
            overlaps = []
            for r in range(3):
                v = [w for w in e["voeux"][r] if w in e["candidates"]]
                if v:
                    overlaps.append(sum(x[(k, w)] for w in v))
            bo = model.NewIntVar(0, e["nb"], f"bo_{k}")
            if overlaps:
                model.AddMaxEquality(bo, overlaps)
            else:
                model.Add(bo == 0)
            best_overlap[k] = bo

    # --- Couverture par poste / semaine (en HEURES) ------------------------
    # La couverture est exprimée en heures : chaque employé "pèse" ses heures
    # de contrat. CP-SAT étant entier, on met tout à l'échelle du quart d'heure
    # (×4) pour garder l'exactitude (ex : 36,75 h -> 147).
    SCALE = 4
    def h_int(v):
        return int(round((float(v) if v is not None else 0.0) * SCALE))
    for e in emps:
        e["_h"] = max(0, h_int(e.get("heures")))

    below_min = {}   # (poste, w) -> IntVar (heures sous le minimum, ×SCALE)
    off_count = {}   # (poste, w) -> LinearExpr (heures absentes, ×SCALE)
    max_off = {}     # (poste, w) -> int (plafond dur d'heures absentes, ×SCALE)
    for p in postes:
        total_p = sum(e["_h"] for e in emps if e["poste"] == p)   # heures totales du poste
        pmin = minimums.get(p, {})
        for w in semaines:
            # heures absentes = somme des heures des employés en congé cette semaine
            offs = [(e["_h"], x[(e["cpKey"], w)]) for e in emps
                    if e["poste"] == p and (e["cpKey"], w) in x]
            oc = sum(h * var for h, var in offs) if offs else 0
            seuil = pmin.get(str(w)) or {}
            mn = h_int(seuil.get("min"))
            mg = h_int(seuil.get("marge"))
            normal_slack = max(0, total_p - mn)   # heures qui peuvent partir sans entamer le minimum
            plafond = normal_slack + mg           # + marge de déficit tolérée (en heures)
            off_count[(p, w)] = oc
            max_off[(p, w)] = plafond
            if offs:
                model.Add(oc <= plafond)          # CONTRAINTE DURE
            bm = model.NewIntVar(0, max(0, total_p), f"below_{p}_{w}")
            if offs:
                model.Add(bm >= oc - normal_slack)
            else:
                model.Add(bm == 0)
            below_min[(p, w)] = bm

    # --- Priorité L.3141-16 : poids dominant par ancienneté ----------------
    prio = [e for e in emps if int(e.get("priority") or 0) == 1 and (e["cpKey"], 1) in satisfied]
    # Rang d'ancienneté : le plus ancien (date la plus petite) d'abord
    prio_sorted = sorted(prio, key=lambda e: (e.get("anciennete") or "9999-12-31"))
    n_prio = len(prio_sorted)
    prio_weight = {}
    for rank, e in enumerate(prio_sorted):
        # 2^(n-1-rank) : l'ancienneté domine strictement (aucun cumul de juniors
        # ne peut faire céder un senior)
        prio_weight[e["cpKey"]] = 1 << (n_prio - 1 - rank)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max_seconds
    solver.parameters.num_search_workers = 8

    def optimise(expr, sense):
        """Optimise expr, fige l'optimum comme contrainte, renvoie sa valeur.
        Renvoie None si le solveur n'atteint pas l'optimalité."""
        if sense == "max":
            model.Maximize(expr)
        else:
            model.Minimize(expr)
        st = solver.Solve(model)
        if st != cp_model.OPTIMAL:
            return None, st
        val = round(solver.ObjectiveValue())
        model.Add(expr == val)  # fige l'optimum ; le prochain Maximize/Minimize remplace l'objectif
        return val, st

    BIG = len(emps) + 1  # poids dominant "prioritaire > non-prioritaire"

    # P1 — prioritaires en vœu 1 (départage ancienneté par poids 2^rank)
    if prio_sorted:
        expr = sum(prio_weight[e["cpKey"]] * satisfied[(e["cpKey"], 1)] for e in prio_sorted)
        _, st = optimise(expr, "max")
        if _ is None:
            return {"status": _statename(st), "planning": {}, "rapport": [],
                    "message": "Pas d'optimum prouvé à l'étape priorité"}

    # P2 — max vœu 1 pour les non-prioritaires
    expr = sum(satisfied[(e["cpKey"], 1)] for e in emps
               if (e["cpKey"], 1) in satisfied and int(e.get("priority") or 0) == 0)
    if not isinstance(expr, int):
        v, st = optimise(expr, "max")
        if v is None:
            return {"status": _statename(st), "planning": {}, "rapport": [],
                    "message": "Pas d'optimum prouvé (vœu 1)"}

    # P3 — max vœu 2 (prioritaires dégradés d'abord, via poids dominant)
    def pass_rang(r):
        terms = []
        for e in emps:
            key = (e["cpKey"], r)
            if key in satisfied:
                w = BIG if int(e.get("priority") or 0) == 1 else 1
                terms.append(w * satisfied[key])
        if terms:
            v, st = optimise(sum(terms), "max")
            return v is not None, st
        return True, cp_model.OPTIMAL

    ok, st = pass_rang(2)
    if not ok:
        return {"status": _statename(st), "planning": {}, "rapport": [], "message": "Pas d'optimum (vœu 2)"}
    # P4 — max vœu 3
    ok, st = pass_rang(3)
    if not ok:
        return {"status": _statename(st), "planning": {}, "rapport": [], "message": "Pas d'optimum (vœu 3)"}

    # P5 — minimiser le degré de mélange
    mix_expr = sum((e["nb"] - best_overlap[e["cpKey"]]) for e in emps if e["cpKey"] in best_overlap)
    if not isinstance(mix_expr, int):
        v, st = optimise(mix_expr, "min")
        if v is None:
            return {"status": _statename(st), "planning": {}, "rapport": [], "message": "Pas d'optimum (mélange)"}

    # P6 — minimiser le déficit total de couverture (borné par la marge)
    def_expr = sum(below_min.values())
    if not isinstance(def_expr, int):
        v, st = optimise(def_expr, "min")
        if v is None:
            return {"status": _statename(st), "planning": {}, "rapport": [], "message": "Pas d'optimum (déficit)"}

    # P7 — équité : à comptes égaux, favoriser ceux le moins souvent satisfaits
    max_hist = max([int(e.get("historique") or 0) for e in emps], default=0)
    eq_terms = []
    for e in emps:
        g = max_hist - int(e.get("historique") or 0) + 1  # faible historique => poids fort
        for r, mult in ((1, 1000), (2, 100), (3, 10)):
            key = (e["cpKey"], r)
            if key in satisfied:
                eq_terms.append(g * mult * satisfied[key])
    final_status = cp_model.OPTIMAL
    if eq_terms:
        v, st = optimise(sum(eq_terms), "max")
        final_status = st
        if v is None:
            # L'équité n'a pas prouvé l'optimum : on résout une dernière fois pour
            # récupérer une solution cohérente avec toutes les contraintes figées.
            st = solver.Solve(model)
            final_status = st
    else:
        st = solver.Solve(model)
        final_status = st

    if final_status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return {"status": _statename(final_status), "planning": {}, "rapport": [],
                "message": "Aucune solution trouvée (contraintes de couverture trop strictes ?)"}

    # --- Extraction du planning + rapport de compromis ---------------------
    planning = {}
    rapport = []
    for e in emps:
        k = e["cpKey"]
        assigned = sorted(w for w in e["candidates"] if solver.Value(x[(k, w)]) == 1)
        planning[k] = assigned
        if not assigned and e["nb"] == 0:
            continue
        rang = _rang_du(set(assigned), e["voeux"])
        degrade = int(e.get("priority") or 0) == 1 and rang != "voeu1"
        if rang == "voeu1" and not degrade:
            continue  # tout va bien, rien à signaler
        # Raison : quelles semaines du vœu 1 étaient saturées, et par quel poste
        raison = _raison(e, assigned, off_count, max_off, solver, emps)
        rapport.append({
            "cpKey": k, "nom": e["nom"], "poste": e["poste"],
            "rang": rang, "degrade_prioritaire": degrade,
            "semaines": assigned, "raison": raison,
        })

    return {
        "status": _statename(final_status),
        "planning": planning,
        "rapport": rapport,
    }


def _raison(e, assigned, off_count, max_off, solver, emps):
    voeu1 = [w for w in e["voeux"][0] if w in e["candidates"]]
    if not voeu1:
        return "Aucun vœu 1 complet fourni."
    p = e["poste"]
    satur = []
    for w in voeu1:
        oc = off_count.get((p, w))
        mo = max_off.get((p, w))
        if oc is None or mo is None:
            continue
        val = solver.Value(oc) if not isinstance(oc, int) else oc
        if val >= mo:  # semaine saturée pour ce poste (marge de déficit atteinte)
            satur.append(w)
    if satur:
        return (f"Vœu 1 impossible : semaine(s) {', '.join(map(str, satur))} "
                f"saturée(s) au poste {p} (marge de déficit atteinte).")
    if int(e.get("priority") or 0) == 1:
        return "Prioritaire dégradé : conflit avec un(e) collègue prioritaire plus ancien(ne)."
    return "Vœu 1 non attribuable en respectant la couverture des autres semaines."


def _statename(st):
    return {
        cp_model.OPTIMAL: "OPTIMAL",
        cp_model.FEASIBLE: "FEASIBLE",
        cp_model.INFEASIBLE: "INFEASIBLE",
        cp_model.MODEL_INVALID: "MODEL_INVALID",
        cp_model.UNKNOWN: "UNKNOWN",
    }.get(st, str(st))
