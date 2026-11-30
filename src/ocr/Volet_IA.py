
import csv
import re
import time
from pathlib import Path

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


# --------------------------------------------------
# 1. CHEMINS DU PROJET
# --------------------------------------------------

RACINE = Path(__file__).resolve().parents[2]
FICHIER_REFERENCE = RACINE / "reference.csv"
FICHIER_RESULTATS = RACINE / "resultats_ia.md"


# --------------------------------------------------
# 2. CONFIGURATION TESSERACT
# --------------------------------------------------

def configurer_tesseract(config):
    if getattr(config, "tesseract_cmd", None):
        pytesseract.pytesseract.tesseract_cmd = config.tesseract_cmd

    try:
        return pytesseract.get_languages(config="")
    except Exception:
        return []


# --------------------------------------------------
# 3. CONVERSION DES PRIX
# --------------------------------------------------

def entier(valeur):
    if valeur is None:
        return 0

    chiffres = re.sub(r"\D", "", str(valeur))

    return int(chiffres) if chiffres else 0


# --------------------------------------------------
# 4. CONVERSION DES ETIQUETTES
# --------------------------------------------------

def est_suspect(valeur):
    if isinstance(valeur, bool):
        return int(valeur)

    if valeur is None:
        return 0

    texte = str(valeur).strip().lower()

    if texte in {"oui", "yes", "true", "1", "suspect", "suspecte"}:
        return 1

    if texte in {"non", "no", "false", "0", "conforme"}:
        return 0

    return None


# --------------------------------------------------
# 5. CHARGEMENT DES REFERENCES
# --------------------------------------------------

def charger_references():
    if not FICHIER_REFERENCE.exists():
        raise FileNotFoundError(
            f"Fichier introuvable : {FICHIER_REFERENCE}"
        )

    with open(
        FICHIER_REFERENCE,
        "r",
        newline="",
        encoding="utf-8-sig"
    ) as fichier:
        references = list(csv.DictReader(fichier))

    if not references:
        raise ValueError("Le fichier reference.csv est vide.")

    return references


# --------------------------------------------------
# 6. ENREGISTREMENT DES REFERENCES
# --------------------------------------------------

def enregistrer_references(references):
    if not references:
        return

    colonnes = list(references[0].keys())

    with open(
        FICHIER_REFERENCE,
        "w",
        newline="",
        encoding="utf-8-sig"
    ) as fichier:
        writer = csv.DictWriter(
            fichier,
            fieldnames=colonnes
        )

        writer.writeheader()
        writer.writerows(references)


# --------------------------------------------------
# 7. CONSTITUTION DE L'ECHANTILLON
# --------------------------------------------------

def construire_echantillon(con, references, similaires):

    echantillon = []
    nouvelles_etiquettes = 0

    for reference in references:

        annonce = reference.get("annonce", "").strip()

        if not annonce:
            continue

        # Prix de référence
        vrai_prix = entier(
            reference.get("prix_affiche_reel")
        )

        if vrai_prix == 0:
            print(f"[IGNORÉ] {annonce} : prix de référence absent")
            continue

        # Récupération de la capture et du prix saisi
        capture = con.execute(
            """
            SELECT c.chemin, a.prix_saisi
            FROM captures c
            JOIN annonces a ON a.annonce = c.annonce
            WHERE c.annonce = ?
            ORDER BY c.date DESC
            LIMIT 1
            """,
            (annonce,)
        ).fetchone()

        if capture is None:
            print(f"[IGNORÉ] {annonce} : capture introuvable")
            continue

        image = lire_image(capture["chemin"])

        if image is None:
            print(f"[IGNORÉ] {annonce} : image illisible")
            continue

        prix_saisi = entier(capture["prix_saisi"])

        # Détection d'une photo similaire
        photo_similaire = bool(similaires.get(annonce))

        # Etiquette automatique provisoire
        # Une annonce est suspecte si son prix diffère
        # ou si une photo similaire est détectée.
        etiquette_calculee = int(
            vrai_prix != prix_saisi or photo_similaire
        )

        # On conserve une éventuelle étiquette déjà renseignée.
        etiquette_existante = est_suspect(
            reference.get("suspecte_reelle")
        )

        if etiquette_existante is None:
            etiquette_existante = etiquette_calculee

            reference["suspecte_reelle"] = (
                "oui" if etiquette_calculee else "non"
            )

            reference["remarque"] = (
                "Etiquette automatique provisoire : "
                "comparaison prix et pHash"
            )

            nouvelles_etiquettes += 1

        echantillon.append({
            "annonce": annonce,
            "vrai_prix": vrai_prix,
            "vrai_suspect": etiquette_existante,
            "prix_saisi": prix_saisi,
            "img": image,
            "photo_similaire": similaires.get(annonce),
        })

    enregistrer_references(references)

    print(f"\nAnnonces exploitables : {len(echantillon)}")
    print(f"Nouvelles étiquettes générées : {nouvelles_etiquettes}")

    return echantillon


# --------------------------------------------------
# 8. EVALUATION DES PRETRAITEMENTS
# --------------------------------------------------

def evaluer_pretraitements(echantillon):

    taux = {}
    temps = {}

    nombre = len(echantillon)

    print("\nÉvaluation des prétraitements OCR...")

    for nom in PRETRAITEMENTS:

        corrects = 0
        debut = time.perf_counter()

        for annonce in echantillon:

            texte = lire_texte(
                annonce["img"],
                nom
            )

            prix_page, prix_bandeau, _ = extraire(texte)

            prix_ocr = entier(
                prix_affiche(prix_page, prix_bandeau)
            )

            if prix_ocr == annonce["vrai_prix"]:
                corrects += 1

        duree = time.perf_counter() - debut

        taux[nom] = corrects / nombre
        temps[nom] = duree / nombre

    # Meilleur taux, puis meilleur temps en cas d'égalité
    meilleur = max(
        PRETRAITEMENTS,
        key=lambda nom: (taux[nom], -temps[nom])
    )

    FICHIER_METHODE.write_text(
        meilleur,
        encoding="utf-8"
    )

    return taux, temps, meilleur


# --------------------------------------------------
# 9. MATRICE DE CONFUSION
# --------------------------------------------------

def calculer_matrice(echantillon, meilleur):

    vp = 0
    fp = 0
    fn = 0
    vn = 0
    non_evalues = 0

    for annonce in echantillon:

        texte = lire_texte(
            annonce["img"],
            meilleur
        )

        prix_page, prix_bandeau, _ = extraire(texte)

        prix_ocr = prix_affiche(
            prix_page,
            prix_bandeau
        )

        statut = decider(
            prix_ocr,
            annonce["prix_saisi"],
            annonce["photo_similaire"]
        )

        predit = str(statut).startswith("suspect")

        # Une lecture illisible ne doit pas être considérée
        # automatiquement comme une annonce conforme.
        if str(statut).lower() == "illisible":
            non_evalues += 1
            continue

        reel = annonce["vrai_suspect"]

        if reel == 1 and predit:
            vp += 1

        elif reel == 0 and predit:
            fp += 1

        elif reel == 1 and not predit:
            fn += 1

        else:
            vn += 1

    precision = (
        vp / (vp + fp)
        if vp + fp else 0
    )

    rappel = (
        vp / (vp + fn)
        if vp + fn else 0
    )

    return vp, fp, fn, vn, non_evalues, precision, rappel


# --------------------------------------------------
# 10. GENERATION DU RAPPORT
# --------------------------------------------------

def generer_rapport(
    echantillon,
    taux,
    temps,
    meilleur,
    matrice
):

    vp, fp, fn, vn, non_evalues, precision, rappel = matrice

    lignes = [
        "# Volet IA : qualité de la lecture des prix\n",
        f"Nombre d'annonces évaluées : {len(echantillon)}\n",

        "## 1. Comparaison des prétraitements OCR\n",

        "| Prétraitement | Prix correctement lus | Taux de lecture | Temps moyen |",
        "|---|---:|---:|---:|",
    ]

    for nom in PRETRAITEMENTS:

        corrects = round(taux[nom] * len(echantillon))

        retenu = " **(RETENU)**" if nom == meilleur else ""

        lignes.append(
            f"| {nom}{retenu} | {corrects}/{len(echantillon)} "
            f"| {taux[nom]:.1%} | {temps[nom]:.3f} s |"
        )

    lignes += [
        "",
        f"**Meilleur prétraitement sélectionné : {meilleur}**",
        "",
        "La méthode retenue est enregistrée dans le fichier de configuration "
        "de méthode utilisé par la Vigie.",
        "",
        "## 2. Matrice de confusion : annonces suspectes\n",
        "| Réalité / Prédiction | Prédit suspecte | Prédit conforme |",
        "|---|---:|---:|",
        f"| Réellement suspecte | {vp} | {fn} |",
        f"| Réellement conforme | {fp} | {vn} |",
        "",
        f"- Vrais positifs (VP) : {vp}",
        f"- Faux positifs (FP) : {fp}",
        f"- Faux négatifs (FN) : {fn}",
        f"- Vrais négatifs (VN) : {vn}",
        f"- Annonces non évaluées : {non_evalues}",
        "",
        "## 3. Indicateurs de détection\n",
        f"- **Précision : {precision:.1%}**",
        f"- **Rappel : {rappel:.1%}**",
        "",
        "## 4. Méthodologie et limites\n",
        "Les étiquettes non renseignées ont été générées automatiquement "
        "à partir de la comparaison entre le prix de référence et le prix "
        "saisi, ainsi que de la détection pHash des photos similaires.",
        "",
        "Ces étiquettes sont provisoires et ne constituent pas une vérité "
        "terrain indépendante. Les indicateurs de précision et de rappel "
        "mesurent donc la cohérence avec ces règles automatiques.",
        "",
        "Les prix de référence générés par OCR doivent également être "
        "considérés comme provisoires.",
    ]

    texte = "\n".join(lignes)

    FICHIER_RESULTATS.write_text(
        texte,
        encoding="utf-8"
    )

    print("\n" + texte)
    print(f"\nRapport enregistré : {FICHIER_RESULTATS}")


# --------------------------------------------------
# 11. EXECUTION PRINCIPALE
# --------------------------------------------------

def verifier_tout():

    config = charger_config()

    configurer_tesseract(config)

    con = ouvrir_connexion(config.chemin_db)

    try:

        references = charger_references()

        similaires = photos_similaires(con)

        echantillon = construire_echantillon(
            con,
            references,
            similaires
        )

        if not echantillon:
            print("Aucune annonce exploitable.")
            return

        # Comparaison des 5 prétraitements
        taux, temps, meilleur = evaluer_pretraitements(
            echantillon
        )

        # Matrice de confusion
        matrice = calculer_matrice(
            echantillon,
            meilleur
        )

        # Rapport final
        generer_rapport(
            echantillon,
            taux,
            temps,
            meilleur,
            matrice
        )

    finally:
        con.close()


def main():
    verifier_tout()


if __name__ == "__main__":
    main()
