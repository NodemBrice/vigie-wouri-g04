import asyncio, hashlib, html, re, sqlite3
from datetime import date
from pathlib import Path

import httpx2
import imagehash
from PIL import Image

from src.collecte.client import ClientCollecteAsync
from src.config import charger_config

API = "https://commons.wikimedia.org/w/api.php"
CATEGORIES = {
    "Douala": "Category:Douala",
    "Yaoundé": "Category:Yaoundé",
    "Bafoussam": "Category:Bafoussam",
}
LARGEUR_MAX = 800
TAILLE_MAX = 10 * 1024 * 1024  # 10 Mo
DOSSIER = Path("data/commons")

LICENCE_OK = re.compile(r"^(cc0|cc zero|public domain|pd\b|cc[- ]by(-sa)?\b[ -]\d)", re.I)

SCHEMA = """
CREATE TABLE IF NOT EXISTS commons_images(
  titre TEXT PRIMARY KEY, ville TEXT, url_origine TEXT, url_miniature TEXT,
  page_url TEXT, auteur TEXT, licence TEXT, credit TEXT, sha1_commons TEXT,
  sha256 TEXT, phash TEXT, etag TEXT, chemin TEXT, date_collecte TEXT)
"""


def nettoyer(h):
    return html.unescape(re.sub(r"<[^>]+>", "", h or "")).strip()


def licence_autorisee(meta):
    if meta.get("NonFree", {}).get("value", "").lower() == "true":
        return False
    return bool(LICENCE_OK.match(meta.get("LicenseShortName", {}).get("value", "").strip()))


def mention_credit(info, meta):
    auteur = nettoyer(meta.get("Artist", {}).get("value")) or "Auteur inconnu"
    lic = meta.get("LicenseShortName", {}).get("value", "?")
    return auteur, lic, f"{auteur}, {lic}, {info['descriptionurl']}"


async def lister(client, categorie):
    """Parcourt la catégorie en gérant la continuation."""
    params = {
        "action": "query", "format": "json", "formatversion": "2",
        "generator": "categorymembers", "gcmtitle": categorie,
        "gcmtype": "file", "gcmlimit": "50",
        "prop": "imageinfo", "iiprop": "url|sha1|mime|size|extmetadata",
        "iiurlwidth": str(LARGEUR_MAX),
    }
    pages, cont = {}, {}
    while True:
        r = await client.get(API, source="commons", params={**params, **cont})
        r.raise_for_status()
        data = r.json()
        for p in data.get("query", {}).get("pages", []):
            cur = pages.setdefault(p["pageid"], {"title": p["title"]})
            if "imageinfo" in p:
                cur["imageinfo"] = p["imageinfo"][0]
        cont = data.get("continue")
        if not cont:
            break
    return list(pages.values())


async def telecharger(client, url, dest, etag_connu=None):
    """Streaming par blocs. Retourne (etag, modifie). Refuse tout ce qui n'est pas une image."""
    entetes = {"If-None-Match": etag_connu} if etag_connu and dest.exists() else {}
    for _ in range(3):
        try:
            async with client.stream_get(url, source="commons", headers=entetes) as r:
                if r.status_code in (429, 503):
                    continue  # le client a déjà programmé l'attente
                if r.status_code == 304:
                    return etag_connu, False
                r.raise_for_status()
                if not r.headers.get("content-type", "").startswith("image/"):
                    raise ValueError("pas une image")
                if int(r.headers.get("content-length", 0)) > TAILLE_MAX:
                    raise ValueError("image trop lourde")
                with open(dest, "wb") as f:
                    async for bloc in r.aiter_bytes(65536):
                        f.write(bloc)
                return r.headers.get("etag"), True
        except httpx2.TransportError:
            await asyncio.sleep(2)
    raise RuntimeError(f"échec téléchargement {url}")


def empreintes(chemin):
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(65536), b""):
            h.update(bloc)
    with Image.open(chemin) as im:
        return h.hexdigest(), str(imagehash.phash(im))


async def traiter(client, con, ville, page):
    info = page.get("imageinfo")
    if not info or not info.get("mime", "").startswith("image/"):
        return "ignoree"
    meta = info.get("extmetadata", {})
    if not licence_autorisee(meta):
        return "licence_refusee"
    auteur, lic, credit = mention_credit(info, meta)
    url = info["thumburl"]
    dest = DOSSIER / ville / re.sub(r"[^\w.\-]", "_", page["title"].removeprefix("File:"))
    dest.parent.mkdir(parents=True, exist_ok=True)

    ligne = con.execute("SELECT etag FROM commons_images WHERE titre=?", (page["title"],)).fetchone()
    etag, modifie = await telecharger(client, url, dest, ligne[0] if ligne else None)
    if modifie:
        sha256, ph = empreintes(dest)
    else:
        sha256, ph = con.execute(
            "SELECT sha256, phash FROM commons_images WHERE titre=?", (page["title"],)).fetchone()
    con.execute(
        "INSERT OR REPLACE INTO commons_images VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (page["title"], ville, info["url"], url, info["descriptionurl"], auteur, lic,
         credit, info.get("sha1"), sha256, ph, etag, str(dest), date.today().isoformat()),
    )
    return "retenue" if modifie else "inchangee"


async def main():
    config = charger_config()
    con = sqlite3.connect(config.chemin_db)
    con.execute(SCHEMA)
    bilan = {}
    async with ClientCollecteAsync(config) as client:
        for ville, cat in CATEGORIES.items():
            pages = await lister(client, cat)
            res = await asyncio.gather(
                *(traiter(client, con, ville, p) for p in pages), return_exceptions=True)
            for r in res:
                k = r if isinstance(r, str) else "erreur"
                bilan[k] = bilan.get(k, 0) + 1
                if not isinstance(r, str):
                    print("ERREUR:", repr(r))
    con.commit()
    print(bilan)


if __name__ == "__main__":
    asyncio.run(main())