"""Volet Cybersécurité : analyse du journal du 14 novembre et détection du robot d'images."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from src.collecte.client import ClientCollecte
from src.config import Config, charger_config, creer_dossiers

LOG_RE = re.compile(
    r'^(?P<ip>\S+)\s+\S+\s+\S+\s+\[(?P<ts>[^\]]+)\]\s+'
    r'"(?P<method>\S+)\s+(?P<path>\S+)\s+HTTP/[^"]+"\s+'
    r'(?P<status>\d{3})\s+(?P<size>\d+)\s+"(?P<referer>[^"]*)"\s+"(?P<ua>[^"]*)"'
)

CHEMINS_INTERDITS_ROBOTS = ("/recherche", "/images/originaux/")


def _parse_ts(ts: str) -> datetime | None:
    for fmt in ("%d/%b/%Y:%H:%M:%S %z", "%d/%b/%Y:%H:%M:%S"):
        try:
            return datetime.strptime(ts, fmt)
        except ValueError:
            continue
    return None


def _est_interdit_robots(path: str, regles: tuple[str, ...] = CHEMINS_INTERDITS_ROBOTS) -> bool:
    return any(path.startswith(prefixe) for prefixe in regles)


def telecharger_journal_14_novembre(config: Config | None = None) -> Path:
    """Se connecte à l'espace partenaire via ClientCollecte et télécharge acces-2026-11-14.log."""
    cfg = config or charger_config()
    creer_dossiers(cfg)
    destination = cfg.dossier_journaux / "acces-2026-11-14.log"

    with ClientCollecte(config=cfg) as client:
        # 1. Récupération du jeton CSRF sur /espace/connexion
        resp_get = client.requete("GET", f"{cfg.base_url}/espace/connexion", source="wouri")
        resp_get.raise_for_status()
        m_csrf = re.search(r'name="csrf"\s+value="([^"]+)"', resp_get.text)
        if not m_csrf:
            raise RuntimeError("Jeton CSRF introuvable sur /espace/connexion")

        # 2. Connexion POST (le cookie session_vigie est conservé dans la session httpx2)
        resp_post = client.requete(
            "POST",
            f"{cfg.base_url}/espace/connexion",
            source="wouri",
            data={
                "csrf": m_csrf.group(1),
                "identifiant": cfg.code_groupe,
                "mot_de_passe": cfg.password,
            },
        )
        resp_post.raise_for_status()

        # 3. Téléchargement du journal du 14 novembre
        resp_log = client.requete(
            "GET",
            f"{cfg.base_url}/espace/journaux/acces-2026-11-14.log",
            source="wouri",
        )
        resp_log.raise_for_status()
        destination.write_text(resp_log.text, encoding="utf-8")

    return destination


def analyser_journal(chemin_log: Path | str) -> list[dict]:
    """Calcule les métriques par acteur (IP, User-Agent) dans le journal du 14 novembre."""
    log_path = Path(chemin_log)
    acteurs: dict[tuple[str, str], dict] = defaultdict(
        lambda: {
            "nb_requetes": 0,
            "nb_images": 0,
            "nb_interdites": 0,
            "nb_originaux": 0,
            "nb_429": 0,
            "par_minute": Counter(),
            "debut": None,
            "fin": None,
        }
    )

    with log_path.open("r", encoding="utf-8", errors="replace") as fh:
        for ligne in fh:
            m = LOG_RE.match(ligne.strip())
            if not m:
                continue
            ip, ua, path = m.group("ip"), m.group("ua"), m.group("path")
            statut = int(m.group("status"))
            dt = _parse_ts(m.group("ts"))

            info = acteurs[(ip, ua)]
            info["nb_requetes"] += 1
            if path.startswith("/images/"):
                info["nb_images"] += 1
            if _est_interdit_robots(path):
                info["nb_interdites"] += 1
            if path.startswith("/images/originaux/"):
                info["nb_originaux"] += 1
            if statut == 429:
                info["nb_429"] += 1
            if dt:
                info["par_minute"][dt.strftime("%Y-%m-%d %H:%M")] += 1
                if info["debut"] is None or dt < info["debut"]:
                    info["debut"] = dt
                if info["fin"] is None or dt > info["fin"]:
                    info["fin"] = dt

    resultats = []
    for (ip, ua), info in acteurs.items():
        total = info["nb_requetes"]
        resultats.append(
            {
                "ip": ip,
                "user_agent": ua,
                "nb_requetes": total,
                "debit_max_par_minute": max(info["par_minute"].values()) if info["par_minute"] else 0,
                "part_images_pct": round((info["nb_images"] / total) * 100, 2) if total else 0.0,
                "nb_adresses_interdites": info["nb_interdites"],
                "nb_images_originaux": info["nb_originaux"],
                "nb_429": info["nb_429"],
                "debut": info["debut"].isoformat() if info["debut"] else "",
                "fin": info["fin"].isoformat() if info["fin"] else "",
            }
        )

    resultats.sort(key=lambda r: (-r["nb_requetes"], -r["debit_max_par_minute"]))
    return resultats


def detecter_robots(
    chemin_log: Path | str,
    seuil_debit_min: int = 30,
    seuil_part_images: float = 70.0,
) -> dict:
    """Détecte le robot abusif sans signaler aucun visiteur humain.

    Règle : un acteur est signalé comme robot s'il cumule un débit élevé
    (>= seuil_debit_min req/min) et une forte part de requêtes images (>= seuil_part_images %),
    OU s'il accède de façon répétée à des chemins interdits par robots.txt (/images/originaux/).
    """
    tous = analyser_journal(chemin_log)
    signales = []
    visiteurs_sains = []

    for acteur in tous:
        est_robot = (
            (acteur["debit_max_par_minute"] >= seuil_debit_min and acteur["part_images_pct"] >= seuil_part_images)
            or acteur["nb_images_originaux"] >= 5
        )
        if est_robot:
            signales.append(acteur)
        else:
            visiteurs_sains.append(acteur)

    return {
        "nb_acteurs_analyses": len(tous),
        "robots_detectes": signales,
        "nb_visiteurs_non_signales": len(visiteurs_sains),
    }


def main() -> None:
    cfg = charger_config()
    chemin_log = cfg.dossier_journaux / "acces-2026-11-14.log"
    if not chemin_log.exists():
        print("Téléchargement du journal du 14 novembre depuis le serveur Wouri...")
        chemin_log = telecharger_journal_14_novembre(cfg)

    detection = detecter_robots(chemin_log)
    print(f"Acteurs analysés : {detection['nb_acteurs_analyses']} | Visiteurs non signalés : {detection['nb_visiteurs_non_signales']}")
    for r in detection["robots_detectes"]:
        print(
            f"[ROBOT DÉTECTÉ] IP={r['ip']} | UA={r['user_agent']} | "
            f"req={r['nb_requetes']} | max/min={r['debit_max_par_minute']} | "
            f"images={r['part_images_pct']}% | interdites_robots={r['nb_adresses_interdites']}"
        )


if __name__ == "__main__":
    main()