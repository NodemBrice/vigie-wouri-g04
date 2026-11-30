import csv
import re
import time
import pytesseract

from src.config import charger_config
from src.ocr.lecture_captures import (
    FICHIER_METHODE,
    PRETRAITEMENTS,
    decider,
    extraire,
    lire_image,
    lire_texte,
    photos_similaires,
    prix_affiche,
)
from src.stockage import ouvrir_connexion


def configurer_tesseract(config=None):
    if config is not None and getattr(config, "tesseract_cmd", None):
        pytesseract.pytesseract.tesseract_cmd = config.tesseract_cmd
    try:
        return pytesseract.get_languages(config="")
    except Exception:
        return []


def entier(s):
    if s is None:
        return 0
    chiffres = re.sub(r"\D", "", str(s))
    return int(chiffres) if chiffres else 0


def _est_suspect(val):
    if isinstance(val, bool):
        return int(val)
    if val is None:
        return 0
    txt = str(val).strip().lower()
    if txt in {"1", "true", "oui", "yes", "suspect", "suspecte"}:
        return 1
    try:
        return 1 if int(float(txt)) != 0 else 0
    except ValueError:
        return 0


def verifier_tout(config=None):
    if config is None:
        config = charger_config()

    configurer_tesseract(config)
    con = ouvrir_connexion(config.chemin_db)
    similaires = photos_similaires(con)

    with open("reference.csv", newline="", encoding="utf-8") as f:
        ref = list(csv.DictReader(f))

    echantillon = []
    for r in ref:
        prix_brut = r.get("prix_affiche_reel") or r.get("prix_affiche")
        suspect_brut = r.get("suspecte_reelle") or r.get("suspecte")

        l = con.execute(
            """SELECT c.chemin, a.prix_saisi FROM captures c
               JOIN annonces a ON a.annonce = c.annonce
               WHERE c.annonce = ? ORDER BY c.date DESC LIMIT 1""",
            (r["annonce"],),
        ).fetchone()
        if l is None:
            print("Pas de capture pour", r["annonce"])
            continue

        echantillon.append({
            "annonce": r["annonce"],
            "vrai_prix": entier(prix_brut),
            "vrai_suspect": _est_suspect(suspect_brut),
            "prix_saisi": l["prix_saisi"],
            "img": lire_image(l["chemin"]),
        })

    n = len(echantillon)
    print(f"{n} annonces de référence utilisées")
    if n == 0:
        return None

    taux, temps = {}, {}
    for nom in PRETRAITEMENTS:
        ok, debut = 0, time.perf_counter()
        for e in echantillon:
            p, b, _ = extraire(lire_texte(e["img"], nom))
            ok += prix_affiche(p, b) == e["vrai_prix"]
        taux[nom] = ok / n
        temps[nom] = (time.perf_counter() - debut) / n

    meilleur = max(taux, key=taux.get)
    FICHIER_METHODE.write_text(meilleur, encoding="utf-8")

    vp = fp = fn = vn = 0
    for e in echantillon:
        p, b, _ = extraire(lire_texte(e["img"], meilleur))
        statut = decider(prix_affiche(p, b), e["prix_saisi"], similaires.get(e["annonce"]))
        predit = str(statut).startswith("suspect")
        if predit and e["vrai_suspect"]:
            vp += 1
        elif predit:
            fp += 1
        elif e["vrai_suspect"]:
            fn += 1
        else:
            vn += 1

    precision = vp / (vp + fp) if vp + fp else 0
    rappel = vp / (vp + fn) if vp + fn else 0

    lignes = [
        "## Volet IA : qualité de la lecture des prix\n",
        f"Échantillon : {n} annonces (reference.csv)\n",
        "| Prétraitement | Taux de prix correctement lus | Temps moyen / capture |",
        "|---|---|---|",
    ]
    for nom in PRETRAITEMENTS:
        etoile = " (retenu)" if nom == meilleur else ""
        lignes.append(f"| {nom}{etoile} | {taux[nom]:.1%} | {temps[nom]:.2f} s |")

    lignes += [
        "\n### Matrice de confusion (détection des annonces suspectes)\n",
        "| | Prédit suspecte | Prédit conforme |",
        "|---|---|---|",
        f"| **Réellement suspecte** | {vp} | {fn} |",
        f"| **Réellement conforme** | {fp} | {vn} |",
        f"\nPrécision = {precision:.1%} · Rappel = {rappel:.1%}\n",
    ]
    texte = "\n".join(lignes)
    with open("resultats_ia.md", "w", encoding="utf-8") as f:
        f.write(texte)
    print(texte)


def main():
    verifier_tout()


if __name__ == "__main__":
    main()