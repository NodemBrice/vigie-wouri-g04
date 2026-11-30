
import csv
import re
from pathlib import Path
from collections import Counter

import cv2
import pytesseract

RACINE = Path(__file__).resolve().parents[2]
DOSSIER_CAPTURES = RACINE / "data" / "captures"
FICHIER_CSV = RACINE / "reference.csv"

def trouver_image(annonce):
    fichiers = list(DOSSIER_CAPTURES.rglob("*"))
    return next(
        (f for f in fichiers if f.is_file()
         and f.suffix.lower() in (".png", ".jpg", ".jpeg")
         and annonce.lower() in f.stem.lower()),
        None
    )

def lire_prix(image_path):
    image = cv2.imread(str(image_path))
    if image is None:
        return None

    gris = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    agrandi = cv2.resize(gris, None, fx=2, fy=2)

    traitements = [
        agrandi,
        cv2.threshold(agrandi, 0, 255,
                      cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
    ]

    candidats = []

    for traitement in traitements:
        texte = pytesseract.image_to_string(
            traitement,
            config="--psm 11"
        )

        for valeur in re.findall(r"\d[\d\s.,]{2,}", texte):
            chiffres = re.sub(r"\D", "", valeur)

            if chiffres:
                prix = int(chiffres)
                if 500 <= prix <= 100_000_000:
                    candidats.append(prix)

    if not candidats:
        return None

    return Counter(candidats).most_common(1)[0][0]

with open(FICHIER_CSV, encoding="utf-8-sig", newline="") as fichier:
    lignes = list(csv.DictReader(fichier))
    colonnes = list(lignes[0].keys()) if lignes else []

remplis = 0

for ligne in lignes:
    annonce = ligne["annonce"].strip()

    if ligne["prix_affiche_reel"].strip():
        continue

    image = trouver_image(annonce)

    if image is None:
        ligne["remarque"] = "Image introuvable"
        print(annonce, ": image introuvable")
        continue

    prix = lire_prix(image)

    if prix is None:
        ligne["remarque"] = "Prix non détecté par OCR"
        print(annonce, ": prix non détecté")
        continue

    ligne["prix_affiche_reel"] = str(prix)
    ligne["verifie_par"] = "OCR automatique indépendant"
    ligne["remarque"] = "Référence automatique à vérifier"
    remplis += 1

with open(FICHIER_CSV, "w", encoding="utf-8-sig", newline="") as fichier:
    writer = csv.DictWriter(fichier, fieldnames=colonnes)
    writer.writeheader()
    writer.writerows(lignes)

print(f"\nTerminé : {remplis} prix ajoutés dans reference.csv")