import argparse
import hashlib
import time

from datetime import date
from urllib.parse import urlparse, urljoin
from playwright.sync_api import sync_playwright

from src.config import charger_config, creer_dossiers
from src.collecte.client import ClientCollecte, GestionnaireRobots
from src.stockage import (
    ouvrir_connexion,
    initialiser_base,
    enregistrer_controle,
    enregistrer_requete
)


def executer_captures(config=None, limite=None):

    config = config or charger_config()
    creer_dossiers(config)
    initialiser_base(config.chemin_db)

    jour = date.today().isoformat()

    # Recuperation des annonces collectees par Scrapy
    with ouvrir_connexion(config.chemin_db) as conn:
        annonces = conn.execute("""
            SELECT annonce, url
            FROM annonces
            WHERE actif = 1
            ORDER BY annonce
        """).fetchall()

    if limite is not None:
        annonces = annonces[:limite]

    # Chargement de robots.txt
    with ClientCollecte(config) as client:
        reponse = client.get(config.base_url + "/robots.txt")
        reponse.raise_for_status()

    robots = GestionnaireRobots(config.base_url + "/robots.txt")
    robots.charger_depuis_texte(reponse.text)

    delai = robots.delai_crawl(config.user_agent_wouri)

    compteur = 0
    erreurs = 0

    with sync_playwright() as p:

        navigateur = p.chromium.launch(headless=True)

        contexte = navigateur.new_context(
            user_agent=config.user_agent_wouri,
            viewport={"width": 1280, "height": 900},
            device_scale_factor=1,
            service_workers="block"
        )

        # Controle des requetes HTTP du navigateur
        def filtrer(route):

            url = route.request.url

            if urlparse(url).netloc != urlparse(config.base_url).netloc:
                route.abort()
                return

            if not robots.est_autorisee(url, config.user_agent_wouri):
                route.abort()
                return

            for tentative in range(3):

                time.sleep(delai)
                debut = time.monotonic()

                reponse = route.fetch(max_redirects=0)
                contenu = reponse.body()

                enregistrer_requete(
                    config.chemin_db,
                    source="wouri",
                    url=url,
                    statut=reponse.status,
                    octets=len(contenu),
                    duree_ms=(time.monotonic() - debut) * 1000
                )

                if reponse.status not in (429, 503):
                    break

                from src.collecte.client import lire_retry_after

                time.sleep(lire_retry_after(reponse))

            route.fulfill(response=reponse)

        contexte.route("**/*", filtrer)

        page = contexte.new_page()

        for annonce in annonces:

            identifiant = annonce["annonce"]
            url = annonce["url"]

            try:

                print(f"Collecte de {identifiant}...")

                # Ouverture de l'annonce
                reponse_page = page.goto(
                    url,
                    wait_until="networkidle",
                    timeout=60000
                )

                if reponse_page is None or not reponse_page.ok:
                    raise RuntimeError("Page inaccessible")

                bloc = page.locator("article.annonce")
                bloc.wait_for()

                # Defilement progressif
                hauteur = page.locator("body").evaluate(
                    "(el) => el.scrollHeight"
                )

                for position in range(0, hauteur + 400, 400):

                    page.evaluate(
                        "(y) => window.scrollTo(0, y)",
                        position
                    )

                    page.wait_for_timeout(500)

                page.wait_for_load_state("networkidle")

                # Extraction des images et des resolutions
                photos = set()

                for image in bloc.locator("img").all():

                    src = image.get_attribute("src")
                    srcset = image.get_attribute("srcset")

                    if srcset:

                        for element in srcset.split(","):

                            parties = element.strip().split()

                            if len(parties) == 2:

                                adresse = urljoin(url, parties[0])
                                largeur = parties[1]

                                if largeur.endswith("w"):
                                    photos.add((
                                        adresse,
                                        int(largeur[:-1])
                                    ))

                    elif src:

                        photos.add((urljoin(url, src), 0))

                # Verifier que les images sont chargees
                page.wait_for_function("""
                    Array.from(
                        document.querySelectorAll('article.annonce img')
                    ).every(img => img.complete && img.naturalWidth > 0)
                """, timeout=15000)

                # Attendre le rendu du controle visuel
                page.locator("canvas.controle-visuel").wait_for()
                page.wait_for_timeout(500)

                # Capture du bloc de l'annonce
                chemin = config.dossier_captures / (
                    f"{identifiant}_{jour}.png"
                )

                bloc.screenshot(path=str(chemin))

                # Calcul de l'empreinte SHA-256
                sha256 = hashlib.sha256(
                    chemin.read_bytes()
                ).hexdigest()

                # Recuperation du jeton HTML
                jeton = page.locator(
                    'meta[name="wouri-controle"]'
                ).get_attribute("content")

                if jeton:

                    enregistrer_controle(
                        config.chemin_db,
                        chemin=urlparse(url).path,
                        jeton=jeton,
                        jour=jour,
                        source="playwright"
                    )

                # Enregistrement dans SQLite
                with ouvrir_connexion(config.chemin_db) as conn:

                    for adresse, largeur in photos:

                        if not robots.est_autorisee(
                            adresse, config.user_agent_wouri
                        ):
                            continue

                        conn.execute("""
                            INSERT OR IGNORE INTO photos
                            (annonce, url, largeur, source_decouverte)
                            VALUES (?, ?, ?, ?)
                        """, (
                            identifiant,
                            adresse,
                            largeur,
                            "playwright"
                        ))

                    conn.execute("""
                        INSERT OR REPLACE INTO captures
                        (annonce, chemin, sha256, date, url, navigateur)
                        VALUES (?, ?, ?, ?, ?, ?)
                    """, (
                        identifiant,
                        chemin.relative_to(
                            config.racine_projet
                        ).as_posix(),
                        sha256,
                        jour,
                        url,
                        f"Chromium {navigateur.version}"
                    ))

                compteur += 1

                print(f"Capture OK : {chemin.name}")
                print(f"Photos detectees : {len(photos)}")

            except Exception as erreur:

                erreurs += 1
                print(f"Erreur {identifiant} : {erreur}")

        navigateur.close()

    return {
        "captures": compteur,
        "erreurs": erreurs
    }


if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--limite",
        type=int,
        default=None
    )

    args = parser.parse_args()

    resultat = executer_captures(limite=args.limite)

    print("\nResultat :", resultat)