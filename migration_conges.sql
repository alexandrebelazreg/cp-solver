-- Migration de la table `conges` pour le nouveau solveur CP (drive inclus).
-- À exécuter dans l'éditeur SQL de Supabase.
--
-- 1) Nouvelle colonne : nombre de semaines demandées par l'employé.
alter table conges add column if not exists nb_semaines integer default 0;

-- 2) La clé d'unicité doit inclure `groupe`, car le drive partage l'espace
--    d'ID avec les caissières (ex: caissière id 1 ET préparateur drive id 1).
--    On retire l'ancienne unicité (employe_id, periode, annee) et on la
--    remplace par (employe_id, groupe, periode, annee).
alter table conges drop constraint if exists conges_employe_id_periode_annee_key;

-- (au cas où l'ancien nom diffère, décommente et adapte après l'avoir repéré :
--  select conname from pg_constraint where conrelid = 'conges'::regclass;)

create unique index if not exists conges_uniq_emp_grp_per_an
  on conges (employe_id, groupe, periode, annee);

-- Note : les champs employé (priorité L.3141-16, date d'entrée, historique) et
-- les minimums de couverture par poste/semaine sont stockés dans le JSON
-- `app_state` côté application — aucun changement de schéma requis pour eux.
