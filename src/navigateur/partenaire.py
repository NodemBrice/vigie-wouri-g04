import json
import time

from datetime import date
from urllib.parse import urlparse
from email.utils import parsedate_to_datetime

from playwright.sync_api import sync_playwright

from src.config import charger_config
from src.collecte.client import ClientCollecte
from src.stockage import ouvrir_connexion
from src.stockage import enregistrer_requete
from src.stockage import enregistrer_controle


def executer_partenaire(config=None):

    # 1. Charger la configuration
    if config is None:
        config = charger_config()

    BASE_URL = config.base_url.rstrip("/")

    URL_CONNEXION = BASE_URL + "/espace/connexion"

    URL_API = BASE_URL + "/espace/api/statistiques"

    jour = date.today().isoformat()


    # 2. Charger robots.txt
    with ClientCollecte(config) as client:

        client.charger_robots()

        robots = client._robots

    delai = robots.delai_crawl(
        config.user_agent_wouri
    )


    # 3. Demarrer Playwright
    with sync_playwright() as p:

        navigateur = p.chromium.launch(
            headless=True
        )

        contexte = navigateur.new_context(
            user_agent=config.user_agent_wouri,
            viewport={"width": 1280, "height": 900},
            device_scale_factor=1,
            service_workers="block"
        )


        # 4. Respecter les regles de collecte
        def filtrer(route):

            url = route.request.url

            # Bloquer les requetes externes
            if urlparse(url).netloc != urlparse(BASE_URL).netloc:

                route.abort()
                return

            # Respecter robots.txt
            if not robots.est_autorisee(
                url, config.user_agent_wouri
            ):

                route.abort()
                return

            # Respecter le delai de collecte
            time.sleep(max(1, delai or 0))

            debut = time.monotonic()

            reponse = route.fetch(
                max_redirects=0
            )

            contenu = reponse.body()

            duree = int(
                (time.monotonic() - debut) * 1000
            )

            # Journaliser la requete
            enregistrer_requete(
                config.chemin_db,
                "wouri",
                url,
                reponse.status,
                len(contenu),
                duree
            )

            # Respecter les limitations du serveur
            if reponse.status in [429, 503]:

                retry_after = reponse.headers.get(
                    "retry-after", "5"
                )

                try:

                    attente = max(
                        5, float(retry_after)
                    )

                except ValueError:

                    try:

                        attente = max(
                            5,
                            parsedate_to_datetime(
                                retry_after
                            ).timestamp() - time.time()
                        )

                    except (ValueError, TypeError):

                        attente = 5

                time.sleep(attente)

            route.fulfill(response=reponse)


        contexte.route("**/*", filtrer)

        page = contexte.new_page()


        # 5. Ouvrir le formulaire
        print("Ouverture de la page de connexion...")

        page.goto(
            URL_CONNEXION,
            timeout=60000
        )


        # 6. Remplir le formulaire
        page.locator(
            'input[name="identifiant"]'
        ).fill(config.code_groupe)

        page.locator(
            'input[name="mot_de_passe"]'
        ).fill(config.password)


        # 7. Se connecter et observer l'API
        with page.expect_response(
            lambda reponse:
                reponse.url.split("?")[0] == URL_API,
            timeout=60000
        ) as attente_api:

            page.get_by_role(
                "button",
                name="Se connecter"
            ).click()

        reponse_api = attente_api.value

        if reponse_api.status != 200:

            raise RuntimeError(
                "Echec de l'authentification ou de l'API"
            )

        print("Authentification reussie")
        print("API identifiee :", URL_API)


        # 8. Recuperer la session authentifiee
        cookies = contexte.cookies([URL_API])

        cookie_session = "; ".join(
            f"{cookie['name']}={cookie['value']}"
            for cookie in cookies
        )

        print("Nombre de cookies :", len(cookies))

        # Recuperer la valeur de l'en-tete original
        entetes_api = reponse_api.request.all_headers()

        requested_with = entetes_api.get(
            "x-requested-with",
            "XMLHttpRequest"
        )

        navigateur.close()


    # 9. Rejouer la requete directement par HTTP
    print("\nRejeu HTTP de la requete API...")

    entetes = {
        "Cookie": cookie_session,
        "Accept": "application/json",
        "X-Requested-With": requested_with
    }

    with ClientCollecte(config) as client:

        reponse = client.get(
            URL_API,
            source="wouri",
            headers=entetes
        )

        # Diagnostic de la reponse HTTP
        print("\n--- DIAGNOSTIC HTTP ---")

        print("Code HTTP :", reponse.status_code)

        print(
            "Type de contenu :",
            reponse.headers.get("Content-Type")
        )

        if reponse.status_code != 200:

            print(
                "Reponse du serveur :",
                reponse.text[:1000]
            )

        print("-----------------------")

        reponse.raise_for_status()

        donnees = reponse.json()


    # 10. Verifier les donnees
    if donnees.get("groupe") != config.code_groupe:

        raise RuntimeError(
            "Les donnees ne correspondent pas au groupe"
        )

    annonces = donnees["annonces"]

    jeton = donnees["controle"]

    print("\nGroupe :", donnees["groupe"])

    print("Nombre d'annonces :", len(annonces))


    # 11. Enregistrer les statistiques dans SQLite
    compteur = 0

    with ouvrir_connexion(config.chemin_db) as conn:

        # Supprimer les anciennes statistiques du jour
        conn.execute(
            """
            DELETE FROM statistiques_partenaire
            WHERE date = ?
            """,
            (jour,)
        )


        # Enregistrer les informations generales
        for cle in ["groupe", "genere_le", "controle"]:

            conn.execute(
                """
                INSERT OR REPLACE INTO
                statistiques_partenaire
                (date, cle, valeur, brut_json)
                VALUES (?, ?, ?, ?)
                """,
                (
                    jour,
                    cle,
                    str(donnees[cle]),
                    json.dumps(
                        donnees[cle],
                        ensure_ascii=False
                    )
                )
            )


        # Enregistrer les statistiques individuelles
        for annonce in annonces:

            identifiant = annonce["annonce"]

            for indicateur in [
                "vues",
                "clics",
                "ajouts_panier",
                "ventes"
            ]:

                cle = f"{identifiant}.{indicateur}"

                conn.execute(
                    """
                    INSERT OR REPLACE INTO
                    statistiques_partenaire
                    (date, cle, valeur, brut_json)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        jour,
                        cle,
                        annonce[indicateur],
                        json.dumps(
                            annonce,
                            ensure_ascii=False
                        )
                    )
                )

                compteur += 1

        conn.commit()


    # 12. Enregistrer le jeton de controle
    enregistrer_controle(
        config.chemin_db,
        "/espace/api/statistiques",
        jeton,
        jour,
        "wouri"
    )


    # 13. Afficher les resultats
    print("\n--- RESULTAT FINAL ---")

    print("Annonces traitees :", len(annonces))

    print("Statistiques individuelles :", compteur)

    print("Informations generales : 3")

    print("Jeton de controle enregistre")

    print("Stockage SQLite termine")

    return {
        "annonces": len(annonces),
        "statistiques": compteur,
        "erreurs": 0
    }


# Execution independante du script
if __name__ == "__main__":

    resultat = executer_partenaire()

    print("\nResultat :", resultat)