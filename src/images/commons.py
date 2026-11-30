import asyncio
import argparse
import logging
import re

from pathlib import Path
from html import unescape
from contextlib import closing
from urllib.parse import urlparse

from src.config import charger_config, creer_dossiers
from src.collecte.client import ClientCollecteAsync

from src.stockage import (
    ouvrir_connexion,
    horodatage_iso
)

from src.images.telechargeur import telecharger_image

from src.images.wouri import (
    recuperer_image,
    enregistrer_image
)


API = "https://commons.wikimedia.org/w/api.php"

LARGEUR_DEMANDEE = 640
LARGEUR_MAX = 800

journal = logging.getLogger("vigie.images.commons")


CATEGORIES = {
    "Douala": "Category:Douala",
    "Yaounde": "Category:Yaoundé",
    "Bafoussam": "Category:Bafoussam"
}


LICENCES_AUTORISEES = {
    "public domain",
    "cc0",
    "cc0 1.0",
    "cc by 1.0",
    "cc by 2.0",
    "cc by 2.5",
    "cc by 3.0",
    "cc by 4.0",
    "cc by-sa 1.0",
    "cc by-sa 2.0",
    "cc by-sa 2.5",
    "cc by-sa 3.0",
    "cc by-sa 4.0"
}


# 1. Nettoyer les informations HTML
def nettoyer_texte(texte):

    texte = re.sub(r"<[^>]+>", " ", texte)

    texte = unescape(texte)

    return " ".join(texte.split())


# 2. Lire une metadonnee Wikimedia
def lire_metadonnee(metadonnees, cle):

    valeur = metadonnees.get(cle, {}).get("value", "")

    return nettoyer_texte(str(valeur))


# 3. Verifier la licence
def licence_autorisee(licence):

    return licence.strip().lower() in LICENCES_AUTORISEES


# 4. Extraire les informations d'une image
def extraire_image(page, ville):

    informations = page.get("imageinfo", [])

    if not informations:

        return None

    image = informations[0]

    metadonnees = image.get("extmetadata", {})

    licence = lire_metadonnee(
        metadonnees,
        "LicenseShortName"
    )

    if not licence_autorisee(licence):

        return None

    url_image = image.get("thumburl")

    largeur = image.get("thumbwidth", 0)

    largeur_originale = image.get("width", 0)

    url_originale = image.get("url", "")

    # Accepter une image originale deja petite
    if not url_image and 0 < largeur_originale <= LARGEUR_MAX:

        url_image = url_originale

        largeur = largeur_originale

    if not url_image:

        return None

    if not 0 < largeur <= LARGEUR_MAX:

        return None

    # Refuser les miniatures non redimensionnees
    if largeur_originale > LARGEUR_MAX:

        chemin_miniature = urlparse(url_image).path

        chemin_original = urlparse(url_originale).path

        if (
            "thumbnail_unscaled" in url_image
            or chemin_miniature == chemin_original
        ):

            return None

    # Verifier la provenance Wikimedia
    adresse = urlparse(url_image)

    if (
        adresse.scheme != "https"
        or adresse.hostname != "upload.wikimedia.org"
    ):

        return None

    auteur = lire_metadonnee(
        metadonnees,
        "Artist"
    )

    if not auteur:

        auteur = lire_metadonnee(
            metadonnees,
            "Credit"
        )

    if not auteur:

        if licence.lower().startswith("cc by"):

            return None

        auteur = "Auteur non renseigne"

    url_description = image.get("descriptionurl", "")

    if not url_description:

        return None

    attribution = lire_metadonnee(
        metadonnees,
        "AttributionRequired"
    )

    obligation = 0 if attribution.lower() == "false" else 1

    url_licence = lire_metadonnee(
        metadonnees,
        "LicenseUrl"
    )

    # Generer la mention de credit
    credit = (
        f"{auteur} | {licence} | {url_description}"
    )

    if url_licence:

        credit += f" | {url_licence}"

    return {
        "page_id": str(page["pageid"]),
        "ville": ville,
        "titre": page["title"],
        "url_image": url_image,
        "url_description": url_description,
        "sha1": image.get("sha1"),
        "largeur": largeur,
        "auteur": auteur,
        "licence": licence,
        "obligation_attribution": obligation,
        "mention_credit": credit
    }


# 5. Collecter une categorie avec continuation
async def collecter_categorie(
    client,
    ville,
    categorie,
    limite=None
):

    images = []

    continuation = {}

    identifiants = set()

    while True:

        parametres = {
            "action": "query",
            "generator": "categorymembers",
            "gcmtitle": categorie,
            "gcmtype": "file",
            "gcmnamespace": 6,
            "gcmlimit": 20,
            "prop": "imageinfo",
            "iiprop": "url|size|sha1|mime|extmetadata",
            "iiurlwidth": LARGEUR_DEMANDEE,
            "format": "json",
            "formatversion": 2
        }

        parametres.update(continuation)

        reponse = await client.get(
            API,
            source="commons",
            params=parametres
        )

        reponse.raise_for_status()

        donnees = reponse.json()

        if "error" in donnees:

            raise RuntimeError(donnees["error"])

        pages = donnees.get(
            "query", {}
        ).get("pages", [])

        for page in pages:

            image = extraire_image(page, ville)

            if image is None:

                continue

            if image["page_id"] in identifiants:

                continue

            identifiants.add(image["page_id"])

            images.append(image)

            if limite is not None:

                if len(images) >= limite:

                    return images

        continuation = donnees.get("continue", {})

        if not continuation:

            break

        print("Continuation :", ville)

    return images


# 6. Enregistrer les informations Commons
def enregistrer_commons(config, image, resultat):

    with closing(ouvrir_connexion(config.chemin_db)) as conn:

        conn.execute("""
            INSERT OR REPLACE INTO commons (
                page_id,
                ville,
                titre,
                url_image,
                url_description,
                chemin_local,
                sha1,
                sha256,
                largeur,
                auteur,
                licence,
                obligation_attribution,
                mention_credit,
                etag,
                date_collecte
            )
            VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?,
                ?, ?, ?, ?, ?, ?, ?
            )
        """, (
            image["page_id"],
            image["ville"],
            image["titre"],
            image["url_image"],
            image["url_description"],
            resultat["chemin"],
            image["sha1"],
            resultat["sha256"],
            image["largeur"],
            image["auteur"],
            image["licence"],
            image["obligation_attribution"],
            image["mention_credit"],
            resultat["etag"],
            horodatage_iso()
        ))

        conn.commit()


# 7. Telecharger et analyser une miniature
async def traiter_image(client, config, image):

    url = image["url_image"]

    ancienne = recuperer_image(config, url)

    etag = None
    ancien_chemin = None
    ancienne_taille = 0

    if ancienne:

        etag = ancienne["etag"]

        if ancienne["chemin"]:

            ancien_chemin = (
                config.racine_projet / ancienne["chemin"]
            )

        ancienne_taille = ancienne["taille_octets"] or 0

    resultat = await telecharger_image(
        client=client,
        url=url,
        source="commons",
        dossier=config.dossier_commons,
        etag=etag,
        ancien_chemin=ancien_chemin,
        ancienne_taille=ancienne_taille,
        largeur_max=LARGEUR_MAX
    )

    if resultat["statut"] == 200:

        resultat["chemin"] = Path(
            resultat["chemin"]
        ).relative_to(
            config.racine_projet
        ).as_posix()

        enregistrer_image(
            config,
            None,
            url,
            resultat
        )

        image["largeur"] = resultat["largeur"]

        enregistrer_commons(
            config,
            image,
            resultat
        )

    elif resultat["statut"] == 304:

        from PIL import Image

        with Image.open(ancien_chemin) as fichier:

            image["largeur"] = fichier.width

        if image["largeur"] > LARGEUR_MAX:

            raise ValueError("Largeur maximale depassee")

        enregistrer_commons(
            config,
            image,
            dict(ancienne)
        )

    print(
        f"[{resultat['statut']}] "
        f"{image['ville']} - "
        f"{image['largeur']} px - "
        f"{image['titre']}"
    )

    return resultat


# 8. Executer la collecte
async def executer_commons_async(config, limite=None):

    creer_dossiers(config)

    bilan = {
        "retenues": 0,
        "telechargees": 0,
        "inchangees": 0,
        "erreurs": 0,
        "octets": 0,
        "octets_economises": 0
    }

    async with ClientCollecteAsync(config) as client:

        for ville, categorie in CATEGORIES.items():

            print("\n==============================")
            print("VILLE :", ville)
            print("==============================")

            try:

                images = await collecter_categorie(
                    client,
                    ville,
                    categorie,
                    limite
                )

            except Exception as erreur:

                bilan["erreurs"] += 1

                journal.exception(
                    "Echec categorie %s",
                    categorie
                )

                print("[ERREUR]", erreur)

                continue

            print("Images retenues :", len(images))

            bilan["retenues"] += len(images)

            for image in images:

                try:

                    resultat = await traiter_image(
                        client,
                        config,
                        image
                    )

                    if resultat["statut"] == 200:

                        bilan["telechargees"] += 1

                    elif resultat["statut"] == 304:

                        bilan["inchangees"] += 1

                    bilan["octets"] += resultat["octets"]

                    bilan["octets_economises"] += (
                        resultat["octets_economises"]
                    )

                except Exception as erreur:

                    bilan["erreurs"] += 1

                    journal.exception(
                        "Echec image %s",
                        image["titre"]
                    )

                    print(
                        "[ERREUR]",
                        image["titre"],
                        erreur
                    )

    print("\n--- BILAN COMMONS ---")

    print("Images retenues :", bilan["retenues"])
    print("Images telechargees :", bilan["telechargees"])
    print("Images inchangees :", bilan["inchangees"])
    print("Erreurs :", bilan["erreurs"])
    print("Octets recus :", bilan["octets"])
    print("Octets economises :", bilan["octets_economises"])

    return bilan


# 9. Fonction reutilisable dans main.py
def executer_commons(config=None, limite=None):

    if config is None:

        config = charger_config()

    creer_dossiers(config)

    logging.basicConfig(
        filename=str(
            config.dossier_logs / "images_commons.log"
        ),
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        encoding="utf-8"
    )

    return asyncio.run(
        executer_commons_async(config, limite)
    )


# 10. Execution independante
if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--limite",
        type=int,
        default=None
    )

    args = parser.parse_args()

    executer_commons(limite=args.limite)