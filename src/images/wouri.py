import asyncio
import argparse
import logging
from datetime import date
from pathlib import Path
from urllib.parse import urlparse
from contextlib import closing

from src.config import charger_config, creer_dossiers
from src.collecte.client import ClientCollecteAsync

from src.stockage import (
    enregistrer_controle,
    ouvrir_connexion,
    horodatage_iso
)

from src.images.telechargeur import telecharger_image


journal = logging.getLogger("vigie.images.wouri")


# 1. Recuperer les photos des annonces actives
def recuperer_photos(config, limite=None):

    with closing(ouvrir_connexion(config.chemin_db)) as conn:

        photos = conn.execute("""
            SELECT MIN(p.annonce) AS annonce, p.url
            FROM photos p
            JOIN annonces a ON p.annonce = a.annonce
            WHERE a.actif = 1
            GROUP BY p.url
            ORDER BY annonce, p.url
        """).fetchall()

    if limite is not None:

        photos = photos[:limite]

    return photos


# 2. Rechercher une image deja telechargee
def recuperer_image(config, url):

    with closing(ouvrir_connexion(config.chemin_db)) as conn:

        return conn.execute("""
            SELECT *
            FROM images
            WHERE url = ?
        """, (url,)).fetchone()


# 3. Enregistrer une image dans SQLite (et son jeton de controle EXIF si present)
def enregistrer_image(config, annonce, url, resultat):

    with closing(ouvrir_connexion(config.chemin_db)) as conn:

        conn.execute("""
            INSERT OR REPLACE INTO images (
                url,
                annonce,
                chemin,
                etag,
                content_type,
                taille_octets,
                sha256,
                phash,
                appareil,
                date_exif,
                gps_lat,
                gps_lon,
                date_maj
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            url,
            annonce,
            resultat["chemin"],
            resultat["etag"],
            resultat["content_type"],
            resultat["taille_octets"],
            resultat["sha256"],
            resultat["phash"],
            resultat["appareil"],
            resultat["date_exif"],
            resultat["gps_lat"],
            resultat["gps_lon"],
            horodatage_iso()
        ))

        conn.commit()

    jeton = resultat.get("jeton_controle")
    if jeton:
        enregistrer_controle(
            config.chemin_db,
            urlparse(url).path,
            jeton,
            date.today().isoformat(),
            "image",
        )


# 4. Traiter une photo Wouri
async def traiter_photo(client, config, photo):

    annonce = photo["annonce"]

    url = photo["url"]

    # Verifier que l'URL appartient au site Wouri
    origine = urlparse(config.base_url)

    destination = urlparse(url)

    if (
        destination.scheme != origine.scheme
        or destination.netloc != origine.netloc
    ):

        raise ValueError("URL externe non autorisee")

    # Rechercher les informations existantes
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

    # Utiliser le telechargeur commun
    resultat = await telecharger_image(
        client=client,
        url=url,
        source="wouri",
        dossier=config.dossier_images,
        etag=etag,
        ancien_chemin=ancien_chemin,
        ancienne_taille=ancienne_taille
    )

    # Enregistrer uniquement les images nouvelles ou modifiees
    if resultat["statut"] == 200:

        resultat["chemin"] = Path(
            resultat["chemin"]
        ).relative_to(
            config.racine_projet
        ).as_posix()

        enregistrer_image(
            config,
            annonce,
            url,
            resultat
        )

        print(
            f"[200] {annonce} - "
            f"{resultat['octets']} octets"
        )

    elif resultat["statut"] == 304:

        print(f"[304] {annonce} - Image inchangee")

    return resultat


# 5. Executer la collecte asynchrone
async def executer_wouri_async(config, limite=None):

    creer_dossiers(config)

    photos = recuperer_photos(config, limite)

    bilan = {
        "telechargees": 0,
        "inchangees": 0,
        "erreurs": 0,
        "octets": 0,
        "octets_economises": 0
    }

    print("\n================================")
    print("MISSION 4 - IMAGES WOURI")
    print("================================")

    print("URL a traiter :", len(photos))

    async with ClientCollecteAsync(config) as client:

        for photo in photos:

            try:

                resultat = await traiter_photo(
                    client,
                    config,
                    photo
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
                    "Echec du traitement : %s",
                    photo["url"]
                )

                print(
                    f"[ERREUR] {photo['annonce']} : "
                    f"{erreur}"
                )

    print("\n--- BILAN FINAL ---")

    print("Images telechargees :", bilan["telechargees"])
    print("Images inchangees :", bilan["inchangees"])
    print("Erreurs :", bilan["erreurs"])
    print("Octets recus :", bilan["octets"])
    print("Octets economises :", bilan["octets_economises"])

    return bilan


# 6. Fonction principale reutilisable dans main.py
def executer_wouri(config=None, limite=None):

    if config is None:

        config = charger_config()

    creer_dossiers(config)

    logging.basicConfig(
        filename=str(
            config.dossier_logs / "images_wouri.log"
        ),
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        encoding="utf-8"
    )

    return asyncio.run(
        executer_wouri_async(config, limite)
    )


# 7. Execution independante
if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--limite",
        type=int,
        default=None
    )

    args = parser.parse_args()

    executer_wouri(limite=args.limite)