import hashlib
import re

from PIL import Image, ExifTags
import imagehash

MOTIF_CONTROLE_EXIF = re.compile(r"controle=([0-9a-fA-F]+)", re.IGNORECASE)


# 1. Calculer l'empreinte SHA-256
def calculer_sha256(chemin):

    empreinte = hashlib.sha256()

    with open(chemin, "rb") as fichier:

        while bloc := fichier.read(65536):

            empreinte.update(bloc)

    return empreinte.hexdigest()


# 2. Calculer l'empreinte perceptuelle
def calculer_phash(chemin):

    with Image.open(chemin) as image:

        return str(imagehash.phash(image))


# 3. Convertir une coordonnee GPS
def convertir_gps(coordonnees, reference):

    degres = float(coordonnees[0])

    minutes = float(coordonnees[1])

    secondes = float(coordonnees[2])

    valeur = degres + minutes / 60 + secondes / 3600

    if reference in ["S", "W"]:
        valeur = -valeur

    return valeur


# 4. Extraire les metadonnees EXIF (appareil, date, GPS, jeton de controle)
def extraire_exif(chemin):

    resultat = {
        "appareil": None,
        "date_exif": None,
        "gps_lat": None,
        "gps_lon": None,
        "jeton_controle": None,
    }

    with Image.open(chemin) as image:

        exif = image.getexif()

        if not exif:
            return resultat

        # Jeton de controle dans EXIF 270 (ImageDescription: controle=<hex>)
        description = str(exif.get(270, "")).strip()
        correspondance = MOTIF_CONTROLE_EXIF.search(description)
        if correspondance:
            resultat["jeton_controle"] = correspondance.group(1)

        # Fabricant et modele de l'appareil
        fabricant = str(exif.get(271, "")).strip()

        modele = str(exif.get(272, "")).strip()

        appareil = " ".join(
            valeur for valeur in [fabricant, modele]
            if valeur
        )

        resultat["appareil"] = appareil or None

        # Date de prise de vue
        exif_detail = exif.get_ifd(34665)

        resultat["date_exif"] = (
            exif_detail.get(36867)
            or exif.get(306)
        )

        # Informations GPS
        gps = exif.get_ifd(34853)

        if gps:

            informations = {
                ExifTags.GPSTAGS.get(cle, cle): valeur
                for cle, valeur in gps.items()
            }

            latitude = informations.get("GPSLatitude")

            longitude = informations.get("GPSLongitude")

            reference_lat = informations.get(
                "GPSLatitudeRef"
            )

            reference_lon = informations.get(
                "GPSLongitudeRef"
            )

            if latitude and reference_lat in ["N", "S"]:

                resultat["gps_lat"] = convertir_gps(
                    latitude,
                    reference_lat
                )

            if longitude and reference_lon in ["E", "W"]:

                resultat["gps_lon"] = convertir_gps(
                    longitude,
                    reference_lon
                )

    return resultat


# 5. Regrouper toutes les informations
def analyser_image(chemin):

    resultat = {
        "sha256": calculer_sha256(chemin),
        "phash": calculer_phash(chemin)
    }

    resultat.update(extraire_exif(chemin))

    return resultat