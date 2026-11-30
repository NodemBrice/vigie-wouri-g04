import io

import pytest
import httpx2

from PIL import Image
from contextlib import asynccontextmanager

from src.images.metadonnees import analyser_image

from src.images.telechargeur import (
    telecharger_image,
    verifier_entetes,
    verifier_image,
    TAILLE_MAX
)

from src.images.commons import licence_autorisee


# Creer une image de test en memoire
def creer_image():

    fichier = io.BytesIO()

    image = Image.new("RGB", (100, 100), "blue")

    image.save(fichier, format="JPEG")

    return fichier.getvalue()


# Simuler le client de collecte
class FauxClient:

    def __init__(self, reponses):

        self.reponses = iter(reponses)

        self.appels = 0

        self.entetes = []

    @asynccontextmanager
    async def stream_get(
        self,
        url,
        source=None,
        headers=None
    ):

        self.appels += 1

        self.entetes.append(headers or {})

        yield next(self.reponses)


# TEST 1 : Accepter un type image valide
def test_type_valide():

    reponse = httpx2.Response(
        200,
        headers={
            "Content-Type": "image/jpeg",
            "Content-Length": "1000"
        }
    )

    assert verifier_entetes(reponse) == "image/jpeg"


# TEST 2 : Refuser un fichier HTML
def test_type_invalide():

    reponse = httpx2.Response(
        200,
        headers={
            "Content-Type": "text/html"
        }
    )

    with pytest.raises(ValueError):

        verifier_entetes(reponse)


# TEST 3 : Refuser un fichier trop volumineux
def test_taille_invalide():

    reponse = httpx2.Response(
        200,
        headers={
            "Content-Type": "image/jpeg",
            "Content-Length": str(TAILLE_MAX + 1)
        }
    )

    with pytest.raises(ValueError):

        verifier_entetes(reponse)


# TEST 4 : Refuser une image trop large
def test_largeur_invalide(tmp_path):

    chemin = tmp_path / "image.jpg"

    Image.new(
        "RGB",
        (900, 500)
    ).save(chemin)

    with pytest.raises(ValueError):

        verifier_image(
            chemin,
            "image/jpeg",
            largeur_max=800
        )


# TEST 5 : Calculer les empreintes
def test_empreintes(tmp_path):

    chemin = tmp_path / "image.jpg"

    chemin.write_bytes(creer_image())

    resultat = analyser_image(chemin)

    assert len(resultat["sha256"]) == 64

    assert len(resultat["phash"]) == 16


# TEST 6 : Extraire les metadonnees EXIF
def test_exif(tmp_path):

    chemin = tmp_path / "exif.jpg"

    image = Image.new("RGB", (100, 100))

    exif = Image.Exif()

    exif[271] = "Fabricant Test"

    exif[272] = "Modele Test"

    exif[306] = "2026:11:30 10:00:00"

    image.save(chemin, exif=exif)

    resultat = analyser_image(chemin)

    assert resultat["appareil"] == (
        "Fabricant Test Modele Test"
    )

    assert resultat["date_exif"] == (
        "2026:11:30 10:00:00"
    )


# TEST 7 : Filtrer les licences
def test_licences():

    assert licence_autorisee("Public domain")

    assert licence_autorisee("CC0")

    assert licence_autorisee("CC BY 4.0")

    assert licence_autorisee("CC BY-SA 4.0")

    assert not licence_autorisee("CC BY-NC 4.0")

    assert not licence_autorisee("CC BY-ND 4.0")

    assert not licence_autorisee("Copyright")


# TEST 8 : Reprendre apres une erreur HTTP 503
@pytest.mark.asyncio
async def test_reprise_erreur(tmp_path):

    url = "https://example.org/image.jpg"

    requete = httpx2.Request("GET", url)

    contenu = creer_image()

    client = FauxClient([
        httpx2.Response(
            503,
            headers={"Retry-After": "0"},
            request=requete
        ),
        httpx2.Response(
            200,
            headers={
                "Content-Type": "image/jpeg",
                "Content-Length": str(len(contenu)),
                "ETag": '"test123"'
            },
            content=contenu,
            request=requete
        )
    ])

    resultat = await telecharger_image(
        client=client,
        url=url,
        source="commons",
        dossier=tmp_path
    )

    assert client.appels == 2

    assert resultat["statut"] == 200


# TEST 9 : Ne pas retelecharger une image inchangee
@pytest.mark.asyncio
async def test_etag(tmp_path):

    url = "https://example.org/image.jpg"

    chemin = tmp_path / "image.jpg"

    contenu = creer_image()

    chemin.write_bytes(contenu)

    client = FauxClient([
        httpx2.Response(
            304,
            request=httpx2.Request("GET", url)
        )
    ])

    resultat = await telecharger_image(
        client=client,
        url=url,
        source="commons",
        dossier=tmp_path,
        etag='"test123"',
        ancien_chemin=chemin,
        ancienne_taille=len(contenu)
    )

    assert resultat["statut"] == 304

    assert resultat["octets"] == 0

    assert resultat["octets_economises"] == len(contenu)

    assert client.entetes[0]["If-None-Match"] == '"test123"'