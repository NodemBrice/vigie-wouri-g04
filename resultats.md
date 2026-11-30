# Résultats et mesures — Vigie Wouri Marketplace (Groupe 4 · `G04`)

> Synthèse des mesures réelles obtenues sur le site Wouri Marketplace configuré avec `WOURI_GROUPE=G04` (exécution complète sur base vide le 2026-11-30, `statut=ok`, `0` erreur, `33/33` tests hors-ligne `pytest` au vert).

---

## 1. Synthèse de la collecte complète (`G04`)

| Indicateur | Valeur mesurée |
| --- | --- |
| Annonces collectées (Mission 2 Scrapy) | **141** |
| Libraires partenaires | **9** |
| Références photos recensées (`photos`, 3 largeurs `srcset` + lazy-load) | **822** |
| Captures Playwright réalisées (`captures`) | **141** |
| Statistiques espace partenaire (`statistiques_partenaire`) | **567** |
| Images Wouri téléchargées (`images`, 0 erreur) | **822** (`35,08 Mo`) |
| Images Wikimedia Commons retenues (`commons`, licences libres autorisées) | **24** (`4,14 Mo` : 10 Douala, 10 Yaoundé, 4 Bafoussam) |
| Requêtes HTTP journalisées (`requetes`) | **1 840** |
| Jetons de contrôle collectés (`controles`) | **1 250** (`image`: 822, `scrapy`: 163, `playwright`: 141, `visuel`: 123, `wouri`: 1) |

---

## 2. Mission 5 — Lecture OCR et détection des annonces suspectes

Sur les **141 captures** traitées (`0` illisible) :
- **121** annonces conformes
- **4** annonces signalées pour **écart de prix (`suspect_prix`)** :

| Annonce | Prix saisi (base) | Prix lu (OCR) | Écart | Statut |
| --- | --- | --- | --- | --- |
| `A0003` | 19 000 FCFA | 17 500 FCFA | -1 500 FCFA | `suspect_prix` |
| `A0005` | 3 000 FCFA | 1 500 FCFA | -1 500 FCFA | `suspect_prix` |
| `A0015` | 9 500 FCFA | 9 000 FCFA | -500 FCFA | `suspect_prix` |
| `A0033` | 25 500 FCFA | 24 500 FCFA | -1 000 FCFA | `suspect_prix` |

- **16** annonces signalées pour **photo quasi identique (`suspect_photo`)** via empreinte perceptuelle `pHash` (8 paires : `A0001↔A0008`, `A0011↔A0058`, `A0017↔A0130`, `A0029↔A0075`, `A0045↔A0099`, `A0060↔A0085`, `A0070↔A0132`, `A0133↔A0138`).

---

## 3. Volet IA — Prétraitements OCR et matrice de confusion (`reference.csv`)

> *Section en cours de finalisation par Stéphane (Membre 4) via `python -m src.ocr.Volet_IA` sur les 30 annonces vérifiées à la main dans `reference.csv`.*

| Prétraitement testé | Taux de prix correctement lus | Temps moyen / capture |
| --- | --- | --- |
| `brut` | *à compléter après `Volet_IA.py`* | — |
| `agrandi` | *à compléter après `Volet_IA.py`* | — |
| `binarise` | *à compléter après `Volet_IA.py`* | — |
| `agrandi_binarise` | *à compléter après `Volet_IA.py`* | — |
| `recadre_bandeau` | *à compléter après `Volet_IA.py`* | — |

Matrice de confusion, précision et rappel : *à coller depuis `resultats_ia.md` généré par `Volet_IA.py`*.

---

## 4. Volet Cybersécurité — Photos avec GPS et robot du 14 novembre

### 4.1 Photos Wouri contenant une position GPS (14 annonces · 42 fichiers images)

| Annonce | Partenaire | Latitude | Longitude | Appareil |
| --- | --- | --- | --- | --- |
| `A0014` | Les Feuilles du Wouri | 3.84693 | 11.50561 | Apple iPhone 12 |
| `A0019` | Les Feuilles du Wouri | 3.85754 | 11.50188 | Infinix HOT 40 |
| `A0030` | Bouquinerie Ndé | 3.83403 | 11.52671 | itel S24 |
| `A0037` | Librairie Mont Fébé | 4.06806 | 9.76806 | Apple iPhone 12 |
| `A0039` | Le Coin du Lecteur | 5.49339 | 10.42231 | Xiaomi Redmi Note 13 |
| `A0043` | La Case aux Livres | 4.07222 | 9.77738 | Infinix HOT 40 |
| `A0054` | Le Coin du Lecteur | 5.45494 | 10.38941 | itel S24 |
| `A0070` | Le Coin du Lecteur | 5.45751 | 10.42868 | itel S24 |
| `A0079` | Librairie Saint-Esprit | 4.07273 | 9.76321 | Apple iPhone 12 |
| `A0086` | La Case aux Livres | 4.03605 | 9.73931 | Apple iPhone 12 |
| `A0087` | Bouquinerie Ndé | 3.84824 | 11.51874 | TECNO CAMON 30 |
| `A0089` | Librairie Saint-Esprit | 4.06072 | 9.77484 | itel S24 |
| `A0114` | Librairie Saint-Esprit | 4.07813 | 9.74652 | Infinix HOT 40 |
| `A0131` | Librairie Saint-Esprit | 4.04953 | 9.77820 | Apple iPhone 12 |

Le script `src/securite/exif_cleaner.py` (`nettoyer_exif`) retire toutes les métadonnées EXIF avant republication, validé par le test automatisé `tests/test_securite.py::test_nettoyer_exif_supprime_toutes_les_metadonnees`.

### 4.2 Robot abusif du 14 novembre 2026 (`acces-2026-11-14.log`)

- **Acteurs analysés :** 73 (`1` robot détecté, **`0` visiteur humain signalé sur 72**)

| Indicateur | Valeur mesurée |
| --- | --- |
| Adresse IP | `154.72.172.84` |
| User-Agent | `Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36` |
| Fenêtre d'activité | `2026-11-14 14:08:10` → `14:13:02` (~5 minutes) |
| Nombre total de requêtes | **1 093** |
| Débit maximal par minute | **227 req/min** |
| Part des requêtes portant sur des images | **86,0 %** |
| Adresses interdites par `robots.txt` demandées | **118** (`/images/originaux/`) |
| Réponses HTTP `429` reçues | **47** |

---

## 5. Volet ASI — Exploitation, performances et économies HTTP 304

### 5.1 Durée par étape (Exécution complète #1 sur base vide)

| Étape | Durée mesurée |
| --- | --- |
| `mission_2_scrapy` (141 annonces, 9 partenaires) | 169,60 s |
| `mission_3_playwright` (141 captures + espace partenaire) | 1 377,90 s |
| `mission_4_images_wouri` (822 images, `Crawl-delay: 1 s`) | 827,99 s |
| `mission_4_wikimedia` (24 images libres avec continuation) | 28,77 s |
| `mission_5_ocr` (141 lectures Tesseract + `pHash`) | 108,13 s |
| `volet_cybersecurite` (robot 14/11 + liste GPS) | 0,14 s |
| `asi_miniatures` (141 miniatures JPEG 360 px) | 2,72 s |
| `asi_sauvegarde` (`sqlite3.backup()`) | 0,02 s |
| `mission_6_rapport` (rapport HTML + copie miniatures) | 0,10 s |
| **Total Exécution #1** | **2 515,37 s (~41 min 55 s)** |

### 5.2 Fichiers produits et stockage (Exécution #1)

| Dossier | Nombre de fichiers | Taille |
| --- | --- | --- |
| `data/captures/` (captures PNG) | 141 | 29,367 Mo |
| `data/images/` (images Wouri) | 822 | 35,080 Mo |
| `data/commons/` (miniatures Wikimedia) | 24 | 4,135 Mo |
| `data/miniatures/` (miniatures JPEG du rapport — **18× plus légères**) | 141 | 1,598 Mo |
| `db/` (`vigie.db`) | 1 | 1,266 Mo |
| `rapports/` (HTML + 20 miniatures copiées) | 21 | 0,244 Mo |
| **Total** | **1 150** | **71,690 Mo** |

### 5.3 Seconde exécution — Réponses HTTP `304` et bande passante économisée

| Source | Images vérifiées | Réponses `HTTP 304` | Octets reçus | Volume économisé |
| --- | --- | --- | --- | --- |
| Wouri Marketplace (`images`) | 822 | **822** (100 %) | 0 | **35,080 Mo** (`36 784 361` octets) |
| Wikimedia Commons (`commons`) | 24 | **24** (100 %) | 0 | **4,135 Mo** (`4 335 999` octets) |
| **Total 2ᵉ exécution** | **846** | **846** (100 %) | **0** | **39,215 Mo** (`41 120 360` octets) |

### 5.4 Exploitation en production
- **Rotation des journaux** : `RotatingFileHandler` (`logs/vigie.log`, 5 Mo max, 5 archives).
- **Sauvegarde quotidienne** : `sqlite3.backup()` → `sauvegardes/vigie_AAAA-MM-JJ.db`.
- **Purge automatique** : `python -m src.exploitation.asi --purge` (captures > 30 jours et images d'annonces retirées `actif = 0`).
- **Alerte en cas d'échec** : log `CRITICAL` + `logs/alerte_echec_AAAA-MM-JJ.json`.
- **Planification** : modèles `cron`, `systemd service/timer` et Windows `schtasks` dans `deploy/planification.md`.

---

## 6. Partie optionnelle — Modèle de vision local (facultatif)

*Non activée (priorité donnée à la complétude, aux tests et à la reproductibilité des 6 missions et des 3 volets obligatoires).*
