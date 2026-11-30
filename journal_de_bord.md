# Journal de bord — Vigie Wouri Marketplace (Groupe 4)

| Date | Membre | Mission / Volet | Travail réalisé | Statut |
| --- | --- | --- | --- | --- |
| 2026-11-29 | Brice (Membre 1) | Préparation / Socle | Création du dépôt `vigie_wouri`, `.gitignore`, `.env.example`, `requirements.txt`, `src/config.py`, `src/stockage.py` (11 tables SQLite), `main.py` et tests de base | Terminé |
| 2026-11-30 | Brice (Membre 1) | Mission 1 | Implémentation de `src/collecte/client.py` (sync + async `httpx2`, `robots.txt`, `Crawl-delay`, `Retry-After`, concurrence, table `requetes`) et 5 tests hors-ligne `tests/test_collecte.py` | Terminé |
| 2026-11-30 | Zidane (Membre 2) | Mission 2 | Implémentation du projet Scrapy `src/scraping/` (models Pydantic, middleware connecté à `ClientCollecte`, spider paginé annonces/partenaires/`srcset`/`controles`, pipelines SQLite idempotents, `runner.py`) et 4 tests hors-ligne `tests/test_scraping.py` | Terminé |
| 2026-11-30 | Lindsay (Membre 3) | Mission 3 — Préparation | Configuration de Playwright et Chromium, identification des sélecteurs HTML, analyse du chargement dynamique des images et des jetons de contrôle | Terminé |
| 2026-11-30 | Lindsay (Membre 3) | Mission 3 — Captures | Développement de `src/navigateur/captures.py` : navigation automatisée, défilement, viewport fixe 1280 × 900, découverte complémentaire des photos, captures, SHA-256 et stockage SQLite | Terminé |
| 2026-11-30 | Lindsay (Membre 3) | Mission 3 — Espace partenaire | Développement de `src/navigateur/partenaire.py` : authentification Playwright, identification de l’API interne, récupération des cookies de session et rejeu HTTP des statistiques | Terminé |
| 2026-11-30 | Lindsay (Membre 3) | Mission 3 — Validation | Réalisation de 141 captures, vérification des empreintes SHA-256, collecte de 564 statistiques individuelles et enregistrement des jetons de contrôle | Terminé |
| 2026-11-30 | Lindsay (Membre 3) | Mission 3 — Livraison | Commit, push sur `mission-3-playwright` et création d’une Pull Request vers `develop` | Terminé |
| 2026-11-30 | Lindsay (Membre 3) | Mission 4 — Métadonnées | Développement de `src/images/metadonnees.py` : SHA-256, pHash, extraction EXIF (appareil, date, GPS) et conversion des coordonnées GPS | Terminé |
| 2026-11-30 | Lindsay (Membre 3) | Mission 4 — Téléchargeur | Développement de `src/images/telechargeur.py` avec asyncio et httpx2 : réutilisation du module de collecte commun, retry, ETag, If-None-Match, HTTP 304, validation du type et de la taille, téléchargement par blocs | Terminé |
| 2026-11-30 | Lindsay (Membre 3) | Mission 4 — Wouri | Développement de `src/images/wouri.py` : récupération des URL des photos, téléchargement, analyse des métadonnées et stockage SQLite. Traitement de 822 images sans erreur lors de la collecte finale | Terminé |
| 2026-11-30 | Lindsay (Membre 3) | Mission 4 — Wikimedia Commons | Développement de `src/images/commons.py` : API Commons pour Douala, Yaoundé et Bafoussam, continuation, miniatures de 800 pixels maximum, filtrage des licences et génération automatique des crédits | Terminé |
| 2026-11-30 | Lindsay (Membre 3) | Mission 4 — Validation | Traitement de 36 images Commons lors de la collecte finale, vérification des réponses HTTP 304 et contrôle des dimensions, licences, crédits et métadonnées SQLite lors des audits | Terminé |
| 2026-11-30 | Lindsay (Membre 3) | Mission 4 — Tests | Développement de `tests/test_images.py` et validation de 9 tests automatisés sur 9 : type, taille, dimensions, SHA-256, pHash, EXIF, licences, retry et cache HTTP | Terminé |
| 2026-11-30 | Lindsay (Membre 3) | Mission 4 — Livraison | Commit `d171c64` et push sur la branche `mission-4-images-wouri` | Terminé |
