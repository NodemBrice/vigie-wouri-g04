# Vigie Wouri Marketplace — Groupe 4 (`G04`)

Plateforme automatisée de surveillance commerciale, visuelle, cybersécurité et exploitation pour **Wouri Marketplace** (Master 1 · KEYCE Informatique & IA · 2026-2027).

## 1. Équipe et répartition des rôles (Groupe 4)

| Membre | Responsabilités principales | Modules / Dossiers |
| --- | --- | --- |
| **Brice** *(Membre 1 — Chef de groupe)* | Socle commun, **Mission 1** (collecte responsable), **Mission 6** (orchestration & rapport HTML), **Volet ASI** (miniatures, purge, sauvegarde, rotation logs, alertes, planification) | `src/config.py`, `src/stockage.py`, `src/collecte/`, `src/exploitation/`, `main.py`, `deploy/` |
| **Zidane** *(Membre 2)* | **Mission 2** (Scrapy, Pydantic, JSON-LD, `srcset`, jetons HTML), **Volet Cybersécurité** (analyse du robot du 14/11, liste GPS, nettoyage EXIF) | `src/scraping/`, `src/securite/` |
| **Lindsay** *(Membre 3)* | **Mission 3** (Playwright, lazy-loading, captures, API partenaire), **Mission 4** (`asyncio` + `httpx2`, streaming, `ETag`/`304`, `SHA-256`, `pHash`, EXIF + **Wikimedia Commons**) | `src/navigateur/`, `src/images/` |
| **Stéphane (JB)** *(Membre 4)* | **Mission 5** (OCR Tesseract, comparaison prix, détection photos similaires, jetons visuels `<canvas>`), **Volet IA** (comparaison de 5 prétraitements, `reference.csv`, matrice de confusion, précision & rappel) | `src/ocr/` |

## 2. Installation (chaque poste)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
playwright install chromium
```

1. Installer **Tesseract OCR** (sous Windows : `winget install -e --id UB-Mannheim.TesseractOCR`).
2. Copier `.env.example` en `.env` (ne jamais commiter `.env`) et renseigner `WOURI_GROUPE`, `WOURI_PASSWORD`, `CONTACT_EMAIL` et `TESSERACT_CMD`.
3. Dans le dossier du site `wouri_marketplace` fourni par l'enseignant, créer `groupe.env` :

```env
WOURI_GROUPE=G04
```

## 3. Commandes d'utilisation

Démarrer d'abord le site fourni (`python serveur.py` dans `wouri_marketplace/`, sans modifier son code), puis dans `vigie_wouri/` :

```powershell
# Exécution complète de zéro sur une base vide (mode soutenance)
python main.py --reset

# Seconde exécution le même jour (idempotente, avec réponses HTTP 304)
python main.py

# Test rapide de toute la chaîne (~1 min, petit échantillon)
python main.py --reset --rapide

# Exécution du Volet IA sur reference.csv
python -m src.ocr.Volet_IA

# Outils ASI en ligne de commande (sauvegarde, purge > 30 jours, statistiques)
python -m src.exploitation.asi --backup --purge --stats

# Suite de tests automatisés hors-ligne (sans démarrer le site)
pytest -v
```

## 4. Architecture et livrables

- **`db/vigie.db`** : base SQLite générée automatiquement (11 tables, dont les 5 tables imposées `requetes`, `photos`, `controles`, `captures`, `verifications`).
- **`rapports/rapport_AAAA-MM-JJ.html`** + **`rapports/miniatures/`** : rapport quotidien HTML autonome.
- **`resultats.md`** : synthèse de toutes les mesures et tableaux demandés.
- **`reference.csv`** : échantillon d'au moins 30 annonces vérifiées manuellement.
- **`journal_de_bord.md`** : répartition datée des contributions des 4 membres.
- **`deploy/planification.md`** : modèles d'exécution planifiée (`cron`, `systemd timer`, Windows `schtasks`).
