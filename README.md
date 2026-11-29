# Vigie Wouri Marketplace — Groupe 4 (`G04`)

Plateforme automatisée de surveillance commerciale, visuelle et cybersécurité pour **Wouri Marketplace** (Master 1 KEYCE · 2026-2027).

## 1. Répartition des rôles (4 membres)

| Membre | Responsabilités | Branches Git |
| --- | --- | --- |
| **Membre 1 (Brice — Chef de groupe)** | Socle commun, **Mission 1** (collecte responsable), **Mission 6** (orchestration & rapport), **Volet ASI** | `mission-1-collecte`, `mission-6-asi` |
| **Membre 2** | **Mission 2** (Scrapy, Pydantic, JSON-LD, `srcset`, jetons), **Volet Cybersécurité** (robot du 14/11, liste GPS, nettoyage EXIF) | `mission-2-scrapy`, `volet-cyber` |
| **Membre 3** | **Mission 3** (Playwright, lazy-loading, captures, API partenaire), **Mission 4 Wouri** (`asyncio`, `httpx2`, `ETag`/`304`, `SHA-256`, `pHash`, EXIF) | `mission-3-playwright`, `mission-4-images` |
| **Membre 4** | **Mission 4 Commons** (API Wikimedia, licences, crédits), **Mission 5** (OCR Tesseract, comparaison prix, doublons `pHash`), **Volet IA** | `mission-4-commons`, `mission-5-ia` |

## 2. Installation rapide (chaque membre sur son PC)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
playwright install chromium
```

Copier `.env.example` en `.env` (ne jamais commiter `.env`), puis vérifier que **Tesseract OCR** est installé et que `TESSERACT_CMD` pointe vers `tesseract.exe`.

Dans le dossier du site `wouri_marketplace` fourni par l'enseignant, créer `groupe.env` :

```env
WOURI_GROUPE=G04
```

## 3. Lancement

Démarrer le site dans un premier terminal (sans modifier le code du site), puis exécuter la Vigie dans un second terminal :

```powershell
python main.py
```

Tests automatisés hors-ligne (sans le site démarré) :

```powershell
pytest -v
```

## 4. Règles Git du groupe

1. Toujours partir de `develop` à jour : `git switch develop && git pull origin develop`
2. Créer sa branche personnelle : `git switch -c mission-X-nom`
3. Faire des commits réguliers sous son vrai nom Git (`git config user.name` / `user.email`).
4. Ouvrir une Pull Request vers `develop` après validation des tests, puis fusionner `develop` dans `main`.
5. Ne jamais commiter `.env`, `groupe.env`, `db/*.db`, `data/images/`, `data/captures/` ni `logs/`.
