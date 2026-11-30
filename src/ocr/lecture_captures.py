"""Mission 5 : lecture OCR Tesseract des captures, comparaison prix, pHash et jeton visuel."""

from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import urlparse

import cv2
import imagehash
import numpy as np
import pytesseract

from src.config import Config, charger_config
from src.stockage import horodatage_iso, ouvrir_connexion

FICHIER_METHODE = Path("methode_ocr.txt")  # écrit par Volet_IA.py (meilleur prétraitement)
SEUIL_PHASH = 5

NOMBRE = r"(\d{1,3}(?:[ \u00a0\u202f.,]\d{3})+|\d+)"
PRIX = re.compile(NOMBRE + r"\s*F\s?CFA", re.I)
PRIX_PAGE = re.compile(r"Prix\s*:?\s*" + NOMBRE + r"\s*F\s?CFA", re.I)
JETON = re.compile(r"Contr.{1,2}le\s+visuel\s*:?\s*([0-9A-F]{8,})", re.I)

_LANG_CACHE: str | None = None


def configurer_tesseract(config: Config | None = None) -> str:
    """Configure le binaire Tesseract depuis .env et retourne la langue disponible."""
    global _LANG_CACHE
    cfg = config or charger_config()
    if cfg.tesseract_cmd and Path(cfg.tesseract_cmd).exists():
        pytesseract.pytesseract.tesseract_cmd = cfg.tesseract_cmd

    if _LANG_CACHE is None:
        try:
            langues = pytesseract.get_languages(config="")
            _LANG_CACHE = "fra" if "fra" in langues else "eng"
        except Exception:
            _LANG_CACHE = "eng"
    return _LANG_CACHE


# ---------- Prétraitements ----------
def brut(img):
    return img


def agrandi(img):
    return cv2.resize(img, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)


def binarise(img):
    gris = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return cv2.threshold(gris, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]


def agrandi_binarise(img):
    return binarise(agrandi(img))


def recadre_bandeau(img):
    """Moitié supérieure/gauche de la capture (zone de l'image avec le bandeau), agrandie."""
    h, w = img.shape[:2]
    return agrandi(img[: int(h * 0.6), : int(w * 0.6)])


PRETRAITEMENTS = {
    "brut": brut,
    "agrandi": agrandi,
    "binarise": binarise,
    "agrandi_binarise": agrandi_binarise,
    "recadre_bandeau": recadre_bandeau,
}


def methode_courante(racine: Path | None = None) -> str:
    fichier = (racine / FICHIER_METHODE) if racine else FICHIER_METHODE
    if fichier.exists():
        nom = fichier.read_text(encoding="utf-8").strip()
        if nom in PRETRAITEMENTS:
            return nom
    return "agrandi"


# ---------- OCR ----------
def lire_image(chemin: Path | str):
    img = cv2.imdecode(np.fromfile(str(chemin), dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(chemin)
    return img


def lire_texte(img, methode: str | None = None, config: Config | None = None) -> str:
    lang = configurer_tesseract(config)
    methode = methode or methode_courante(config.racine_projet if config else None)
    return pytesseract.image_to_string(
        PRETRAITEMENTS[methode](img), lang=lang, config="--oem 3 --psm 11"
    )


def en_entier(s: str) -> int:
    return int(re.sub(r"\D", "", s))


def extraire(texte: str) -> tuple[int | None, int | None, str | None]:
    """Retourne (prix_page, prix_banniere, jeton)."""
    page = PRIX_PAGE.search(texte)
    prix_page = en_entier(page.group(1)) if page else None
    banniere = None
    for m in PRIX.finditer(texte):
        if page and page.start() <= m.start() < page.end():
            continue
        banniere = en_entier(m.group(1))
        break
    if prix_page is None and banniere is not None and "PROMO" not in texte.upper():
        prix_page, banniere = banniere, None
    j = JETON.search(texte)
    return prix_page, banniere, (j.group(1).upper() if j else None)


def prix_affiche(prix_page: int | None, banniere: int | None) -> int | None:
    """Prix que voit l'acheteur : le bandeau promo s'il existe, sinon le prix de la page."""
    return banniere if banniere is not None else prix_page


def decider(prix_lu: int | None, prix_saisi: int, sim) -> str:
    if prix_lu is None:
        return "illisible"
    if prix_lu != prix_saisi:
        return "suspect_prix"
    if sim:
        return "suspect_photo"
    return "conforme"


# ---------- Photos quasi identiques (pHash du membre 3) ----------
def photos_similaires(con) -> dict[str, tuple[str, int]]:
    try:
        lignes = con.execute(
            "SELECT annonce, phash FROM images WHERE phash IS NOT NULL AND annonce IS NOT NULL"
        ).fetchall()
    except Exception:
        return {}
    hashes = [(l["annonce"], imagehash.hex_to_hash(l["phash"])) for l in lignes]
    res: dict[str, tuple[str, int]] = {}
    for i, (a, h) in enumerate(hashes):
        for b, h2 in hashes[i + 1 :]:
            if a == b:
                continue
            d = h - h2
            if d <= SEUIL_PHASH:
                for x, y in ((a, b), (b, a)):
                    if x not in res or d < res[x][1]:
                        res[x] = (y, d)
    return res


# ---------- Vérification en base ----------
def verifier_tout(config: Config | None = None) -> dict[str, int]:
    cfg = config or charger_config()
    configurer_tesseract(cfg)
    con = ouvrir_connexion(cfg.chemin_db)
    similaires = photos_similaires(con)
    methode = methode_courante(cfg.racine_projet)
    lignes = con.execute(
        """SELECT c.annonce, c.chemin, c.url, c.date, a.prix_saisi
           FROM captures c JOIN annonces a ON a.annonce = c.annonce
           WHERE c.date = (SELECT MAX(date) FROM captures WHERE annonce = c.annonce)"""
    ).fetchall()

    bilan: dict[str, int] = {}
    for l in lignes:
        try:
            chemin_cap = Path(l["chemin"])
            if not chemin_cap.is_absolute():
                chemin_cap = cfg.racine_projet / chemin_cap
            texte = lire_texte(lire_image(chemin_cap), methode, config=cfg)
            prix_page, banniere, jeton = extraire(texte)
        except Exception as e:
            print("ERREUR", l["annonce"], repr(e))
            bilan["erreur"] = bilan.get("erreur", 0) + 1
            continue

        prix_lu = prix_affiche(prix_page, banniere)
        ecart = prix_lu - l["prix_saisi"] if prix_lu is not None else None
        sim = similaires.get(l["annonce"])
        statut = decider(prix_lu, l["prix_saisi"], sim)

        con.execute(
            """INSERT OR REPLACE INTO verifications
               (annonce, prix_saisi, prix_lu, ecart, statut, methode_ocr, texte_brut,
                photo_similaire_de, distance_phash, date_verification)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (
                l["annonce"],
                l["prix_saisi"],
                prix_lu,
                ecart,
                statut,
                methode,
                texte,
                sim[0] if sim else None,
                sim[1] if sim else None,
                horodatage_iso(),
            ),
        )
        if jeton:
            con.execute(
                """INSERT INTO controles (chemin, jeton, jour, source)
                   VALUES (?, ?, ?, 'visuel')
                   ON CONFLICT(chemin, jour, source) DO UPDATE SET jeton = excluded.jeton""",
                (urlparse(l["url"]).path, jeton, l["date"][:10]),
            )
        bilan[statut] = bilan.get(statut, 0) + 1
    con.commit()
    con.close()
    print("[Mission 5 OCR] Bilan :", bilan)
    return bilan


def tester(dossier: str) -> None:
    cfg = charger_config()
    for f in sorted(Path(dossier).glob("*.png")):
        for nom in PRETRAITEMENTS:
            print(f.name, nom, "->", extraire(lire_texte(lire_image(f), nom, config=cfg)))


if __name__ == "__main__":
    tester(sys.argv[1]) if len(sys.argv) > 1 else verifier_tout()