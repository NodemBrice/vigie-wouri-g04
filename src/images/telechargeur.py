import asyncio
import hashlib
import logging

from pathlib import Path

import httpx2
from PIL import Image

from src.collecte.client import lire_retry_after
from src.images.metadonnees import analyser_image


# Parametres du telechargement
TAILLE_MAX = 20 * 1024 * 1024
TAILLE_BLOC = 65536
MAX_TENTATIVES = 3

TYPES_AUTORISES = {
    "image/jpeg": (".jpg", "JPEG"),
    "image/png": (".png", "PNG"),
    "image/webp": (".webp", "WEBP"),
    "image/gif": (".gif", "GIF")
}

journal = logging.getLogger("vigie.images")


# 1. Construire un nom unique pour chaque URL
def construire_nom(url, extension):

    identifiant = hashlib.sha256(
        url.encode("utf-8")
    ).hexdigest()

    return identifiant + extension


# 2. Verifier le type et la taille annonces
def verifier_entetes(reponse):

    content_type = reponse.headers.get(
        "Content-Type", ""
    ).split(";")[0].strip().lower()

    if content_type not in TYPES_AUTORISES:

        raise ValueError(
            f"Type non autorise : {content_type}"
        )

    longueur = reponse.headers.get("Content-Length")

    if longueur is not None:

        taille = int(longueur)

        if taille <= 0 or taille > TAILLE_MAX:

            raise ValueError(
                f"Taille annoncee invalide : {taille}"
            )

    return content_type


# 3. Ecrire le fichier par blocs
async def ecrire_image(reponse, chemin):

    taille = 0

    with open(chemin, "wb") as fichier:

        async for bloc in reponse.aiter_bytes(
            chunk_size=TAILLE_BLOC
        ):

            taille += len(bloc)

            if taille > TAILLE_MAX:

                raise ValueError(
                    "Taille maximale depassee"
                )

            fichier.write(bloc)

    if taille == 0:

        raise ValueError("Image vide")

    return taille


# 4. Verifier que le fichier est une vraie image
def verifier_image(
    chemin,
    content_type,
    largeur_max=None
):

    format_attendu = TYPES_AUTORISES[content_type][1]

    with Image.open(chemin) as image:

        if image.format != format_attendu:

            raise ValueError(
                "Format reel different du Content-Type"
            )

        largeur = image.width
        hauteur = image.height

        if largeur_max is not None:

            if largeur > largeur_max:

                raise ValueError(
                    "Largeur maximale depassee"
                )

        image.verify()

    return largeur, hauteur


# 5. Telechargeur commun Wouri et Commons
async def telecharger_image(
    client,
    url,
    source,
    dossier,
    etag=None,
    ancien_chemin=None,
    ancienne_taille=0,
    largeur_max=None
):

    dossier = Path(dossier)

    dossier.mkdir(parents=True, exist_ok=True)

    entetes = {}

    # Ajouter If-None-Match si le fichier existe
    if etag and ancien_chemin:

        if Path(ancien_chemin).is_file():

            entetes["If-None-Match"] = etag

    # Reprendre apres une erreur temporaire
    for tentative in range(1, MAX_TENTATIVES + 1):

        chemin_temporaire = None
        attente = None

        try:

            async with client.stream_get(
                url,
                source=source,
                headers=entetes
            ) as reponse:

                statut = reponse.status_code

                # Cas 1 : image inchangee
                if statut == 304:

                    if not entetes:

                        raise ValueError(
                            "HTTP 304 sans fichier local"
                        )

                    return {
                        "statut": 304,
                        "chemin": str(ancien_chemin),
                        "etag": etag,
                        "octets": 0,
                        "octets_economises": ancienne_taille
                    }

                # Cas 2 : erreur temporaire
                if statut in (429, 500, 502, 503, 504):

                    attente = lire_retry_after(reponse)

                    journal.warning(
                        "HTTP %s - tentative %s/%s",
                        statut,
                        tentative,
                        MAX_TENTATIVES
                    )

                # Cas 3 : telechargement
                else:

                    reponse.raise_for_status()

                    if statut != 200:

                        raise ValueError(
                            f"Statut inattendu : {statut}"
                        )

                    content_type = verifier_entetes(
                        reponse
                    )

                    extension = TYPES_AUTORISES[
                        content_type
                    ][0]

                    nom = construire_nom(
                        url,
                        extension
                    )

                    chemin = dossier / nom

                    chemin_temporaire = Path(
                        str(chemin) + ".part"
                    )

                    nouvel_etag = reponse.headers.get(
                        "ETag"
                    )

                    # Ecriture progressive
                    taille = await ecrire_image(
                        reponse,
                        chemin_temporaire
                    )

                    # Verifier la taille recue
                    longueur = reponse.headers.get(
                        "Content-Length"
                    )

                    encodage = reponse.headers.get(
                        "Content-Encoding",
                        "identity"
                    )

                    if longueur and encodage == "identity":

                        if taille != int(longueur):

                            raise ValueError(
                                "Taille recue incorrecte"
                            )

            # La connexion HTTP est maintenant fermee
            if attente is None:

                largeur, hauteur = verifier_image(
                    chemin_temporaire,
                    content_type,
                    largeur_max
                )

                # Calcul SHA-256, pHash et EXIF
                metadonnees = await asyncio.to_thread(
                    analyser_image,
                    chemin_temporaire
                )

                # Renommer uniquement le fichier valide
                chemin_temporaire.replace(chemin)

                return {
                    "statut": 200,
                    "chemin": str(chemin),
                    "etag": nouvel_etag,
                    "content_type": content_type,
                    "taille_octets": taille,
                    "largeur": largeur,
                    "hauteur": hauteur,
                    "octets": taille,
                    "octets_economises": 0,
                    **metadonnees
                }

        except httpx2.TransportError as erreur:

            attente = 5

            journal.warning(
                "Erreur reseau : %s",
                erreur
            )

        finally:

            # Supprimer les fichiers incomplets
            if chemin_temporaire is not None:

                chemin_temporaire.unlink(
                    missing_ok=True
                )

        # Attendre avant une nouvelle tentative
        if attente is not None:

            if tentative < MAX_TENTATIVES:

                await asyncio.sleep(attente)

    raise RuntimeError(
        f"Echec apres {MAX_TENTATIVES} tentatives : {url}"
    )