# Journal de bord — Vigie Wouri Marketplace (Groupe 4)

| Date | Membre | Mission / Volet | Travail réalisé | Statut |
| --- | --- | --- | --- | --- |
| 2026-11-29 | Brice (Membre 1) | Préparation / Socle | Création du dépôt `vigie_wouri`, `.gitignore`, `.env.example`, `requirements.txt`, `src/config.py`, `src/stockage.py` (11 tables SQLite), `main.py` et tests de base | Terminé |
| 2026-11-30 | Brice (Membre 1) | Mission 1 | Implémentation de `src/collecte/client.py` (sync + async `httpx2`, `robots.txt`, `Crawl-delay`, `Retry-After`, concurrence, table `requetes`) et 5 tests hors-ligne `tests/test_collecte.py` | Terminé |


| 2026-11-30 | Zidane (Membre 2) | Mission 2 | Implémentation du projet Scrapy `src/scraping/` (models Pydantic, middleware connecté à `ClientCollecte`, spider paginé annonces/partenaires/`srcset`/`controles`, pipelines SQLite idempotents, `runner.py`) et 4 tests hors-ligne `tests/test_scraping.py` | Terminé |

| 2026-11-30 | Zidane (Membre 2) | Volet Cybersécurité | Implémentation de `src/securite/exif_cleaner.py` (nettoyage EXIF + liste GPS) et `src/securite/analyse_robot.py` (téléchargement + détection du robot du 14/11 `154.72.172.84`, 0 faux positif humain) + 3 tests `tests/test_securite.py` | Terminé |
| 2026-11-30 | Brice (Membre 1) | Mission 6 & Volet ASI | Implémentation de `src/exploitation/asi.py` (rotation logs, sauvegarde SQLite, miniatures, purge >30j, mesures stockage/304, alertes), `src/exploitation/rapport.py`, orchestrateur tolérant aux pannes `main.py`, `deploy/planification.md` et 5 tests hors-ligne `tests/test_exploitation.py` | En cours (prêt pour intégration) |

| 2026-11-30 | Ondjii | Mission OCR | Lecture OCR Tesseract des captures, comparaison au prix saisi, détection des annonces suspectes (écart de prix + empreinte perceptuelle de photo similaire) et enregistrement dans `verifications(annonce, prix_saisi, prix_lu, ecart, statut)` | Terminé |
| 2026-11-30 | Ondjii | Mission Volet IA | Constitution de l'échantillon `reference.csv` (`prix_affiche_reel`, `suspecte_reelle`), test de ≥ 3 prétraitements (recadrage bandeau, agrandissement, binarisation), sélection du meilleur pour la Vigie, matrice de confusion, précision et rappel | Terminé |