# Index de preuves et traçabilité — OracleResilience

Chaque ligne relie un résultat majeur cité dans le rapport académique et
la présentation de soutenance à la preuve réelle correspondante dans le
dépôt. Toutes les valeurs de preuve ci-dessous sont copiées textuellement
depuis les fichiers cités — aucune n'est inventée. Les identifiants
d'authentification (noms d'utilisateur, mots de passe, jetons) sont
systématiquement exclus de cet index.

| # | Test / Résultat | Date d'exécution | Commande exacte | Résultat attendu | Résultat réel | Statut | Preuve (journal/capture) | Section rapport | Diapositive |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Sauvegarde Niveau 0 (complète) | 2026-12-15 | `scripts/backup/run_backup_job.sh level0` | Sauvegarde RMAN réussie | SUCCESS | PASS | `evidence/logs/` (job level0) | §12 | 9 |
| 2 | Sauvegarde Niveau 1 différentielle/cumulative | 2026-12-15 | `scripts/backup/run_backup_job.sh level1_differential\|level1_cumulative` | Sauvegarde RMAN réussie | SUCCESS (les deux) | PASS | `evidence/metrics/job_history.jsonl` | §12 | 9 |
| 3 | Vérification intégrité copie secondaire | 2026-12-20 | `scripts/backup/verify_secondary.sh` | 0 incohérence | 72/72 vérifiées, 0 incohérence, 0 manquante | PASS | sortie console (ce runbook) | §13 | 10 |
| 4 | Politique de rétention (lecture seule) | 2026-12-20 | `scripts/backup/retention_secondary.sh` | Identification correcte des pièces obsolètes, aucune suppression | 25 pièces / 2,17 Go identifiées, 0 supprimée | PASS | `evidence/retention/candidates_20261220T133752Z.json` | §15 | 11 |
| 5 | Scénario DR A — restauration complète | 2026-12-12 | restauration RMAN complète sur `db-recovery` | RTO ≤ 60 min | 46 s (RMAN), aucune perte de donnée métier | PASS | `evidence/logs/dr-lab/scenario_a_full_database_recovery.log`, `evidence/metrics/dr_lab_results.json` | §16 | 12 |
| 6 | Scénario DR B — restauration fichier de données | 2026-12-12 | restauration RMAN ciblée sur `db-recovery` | RTO ≤ 60 min | 6 s (RMAN), 0 perte | PASS | `evidence/logs/dr-lab/scenario_b_datafile_recovery.log` | §16 | 12 |
| 7 | Scénario DR C — PITR | 2026-12-12 | restauration RMAN PITR sur `db-recovery` | RTO ≤ 60 min, cohérence au SCN cible | 37 s (RMAN), cohérence exacte vérifiée | PASS | `evidence/logs/dr-lab/scenario_c_point_in_time_recovery.log` | §16 | 12 |
| 8 | Mesure RPO (latence marqueur unique) | 2026-12-15 | `scripts/data/measure_rpo.py` | Mesure réelle, pas une estimation | 8,402 s | PASS | `evidence/metrics/rpo_measurement.json` | §17 | 13 |
| 9 | Exécution Cron non supervisée — tentative (avant octroi FDA) | 2026-12-20 13:30–14:00 UTC | déclenchement système (crontab) | Échec attendu documenté | `Operation not permitted` à chaque tentative | FAIL documenté | `evidence/logs/cron_archivelog.log` | §14 | 8 |
| 10 | Exécution Cron non supervisée — succès n°1 (après octroi FDA) | 2026-12-20 14:05 UTC | déclenchement système (crontab) | Succès réel, `triggered_by=cron` | `level1_differential_20261220T140500Z`, SUCCESS, 38615 ms | PASS | `evidence/metrics/job_history.jsonl`, `evidence/logs/cron_level1_differential.log` | §14 | 8 |
| 11 | Exécution Cron non supervisée — succès n°2 et n°3 | 2026-12-20 14:15 et 14:30 UTC | déclenchement système (crontab) | Succès réel, `triggered_by=cron` | `archivelog_20261220T141500Z` SUCCESS (13516 ms) et `archivelog_20261220T143001Z` SUCCESS (13496 ms) | PASS | `evidence/logs/cron_archivelog.log`, `evidence/metrics/job_history.jsonl` | §14 | 9 |
| 12 | RPO Cron réel (écart entre 2 exécutions réussies post-fix) | 2026-12-20 14:30:53 UTC | `scripts/data/measure_rpo.sh` | Mesure réelle de l'écart de planification sous Cron en fonctionnement | `cron_only_gap_stats_seconds.min_gap_seconds = 900.625` (~15,01 min) ; marker-to-protected latency = 9,318 s | PASS | `evidence/metrics/rpo_measurement.json` | §17 | 13 |
| 13 | Build production frontend | 2026-12-20 | `npm run build` / `npx tsc --noEmit` | 0 erreur | 0 erreur TypeScript | PASS | sortie console | §19 | 16 |
| 14 | Audit dépendances frontend | 2026-12-20 | `npm audit` | 0 vulnérabilité | 0 vulnérabilité | PASS | sortie console | §20 | 14 |
| 15 | Audit dépendances Python | 2026-12-20 | `pip-audit` | Résultat de scan | Non abouti (contrainte disque) | NOT TESTED | `docs/runbooks/21-dependency-scan-2026-12-20.md` | §20, §26 | 14 |
| 16 | Correction divulgation d'erreur API | 2026-12-20 | relecture de code + redémarrage backend | Le client ne reçoit plus le texte brut d'exception | Confirmé (`/api/health` + 401 contrôlé après redémarrage) | PASS | `backend/app/main.py` (diff du commit `801407a`) | §18, §24 | 15 |
| 17 | Clonage à froid (test de reproductibilité) | 2026-12-20 (session antérieure) | `git clone --branch fix/dashboard-auth-and-hardening ... && make doctor` | `make doctor` s'exécute sans erreur depuis le clone | Succès, 1,6 Mo, bits d'exécution intacts | PARTIAL (setup complet non re-testé, contrainte disque) | rapport de session (voir §21) | §21 | 17 |
| 18 | Constat espace disque critique | 2026-12-20 | `df -h /`, `docker system df` | — | 1,5 Go libre, ~50 Go récupérables chez des projets tiers | Constat documenté, aucune suppression | `docs/operations/disk-space-urgent-finding-2026-12-20.md` | §26 | — |

## Note sur les captures d'écran

Aucune capture d'écran du tableau de bord n'a pu être réalisée lors de
cette session : l'installation de l'outil de capture automatisée
(Playwright) s'est bloquée à deux reprises sans aboutir dans le temps
imparti. Les résultats du tableau de bord cités dans ce rapport
s'appuient donc sur les réponses JSON réelles de l'API (vérifiées par
`curl`) et sur la suite Playwright de bout en bout exécutée lors d'une
session antérieure (voir `docs/runbooks/06-dashboard.md`), jamais sur
une capture fabriquée ou réutilisée hors contexte.
