"""Pipelines Scrapy : validation Pydantic (journalisation des rejets) et stockage SQLite."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from pydantic import ValidationError
from scrapy.exceptions import DropItem

from src.config import Config, charger_config
from src.scraping.models import AnnonceModel, ControleModel, PartenaireModel
from src.stockage import enregistrer_controle, horodatage_iso, initialiser_base, ouvrir_connexion

journal = logging.getLogger("vigie.scraping.pipelines")


class ValidationPydanticPipeline:
    """Valide chaque item via Pydantic et journalise les rejets dans logs/rejets_scrapy.jsonl."""

    def __init__(self, chemin_rejets: Path | None = None) -> None:
        self.chemin_rejets = chemin_rejets
        self.nb_rejets = 0

    @classmethod
    def from_crawler(cls, crawler):
        config: Config = getattr(crawler.spider, "vigie_config", None) or charger_config()
        config.dossier_logs.mkdir(parents=True, exist_ok=True)
        return cls(chemin_rejets=config.dossier_logs / "rejets_scrapy.jsonl")

    def _journaliser_rejet(self, type_item: str, item: dict, erreur: str) -> None:
        self.nb_rejets += 1
        journal.warning("Item rejeté (%s) : %s", type_item, erreur)
        if not self.chemin_rejets:
            return
        self.chemin_rejets.parent.mkdir(parents=True, exist_ok=True)
        entree = {
            "date": horodatage_iso(),
            "type_item": type_item,
            "erreur": erreur,
            "donnees": item,
        }
        with self.chemin_rejets.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entree, ensure_ascii=False) + "\n")

    def process_item(self, item: dict, spider=None) -> dict:
        donnees = dict(item)
        type_item = donnees.pop("_type", "")

        try:
            if type_item == "annonce":
                valide = AnnonceModel(**donnees)
                return {"_type": "annonce", "modele": valide}
            if type_item == "partenaire":
                valide = PartenaireModel(**donnees)
                return {"_type": "partenaire", "modele": valide}
            if type_item == "controle":
                valide = ControleModel(**donnees)
                return {"_type": "controle", "modele": valide}
        except ValidationError as exc:
            self._journaliser_rejet(type_item or "inconnu", donnees, str(exc))
            raise DropItem(f"Validation Pydantic échouée ({type_item}) : {exc}") from exc

        self._journaliser_rejet(type_item or "inconnu", donnees, "Type d'item non reconnu")
        raise DropItem(f"Type d'item inconnu : {type_item!r}")


class SQLitePipeline:
    """Enregistre les items validés dans db/vigie.db sans créer de doublons."""

    def __init__(self, chemin_db: Path | None = None) -> None:
        self.chemin_db = chemin_db or charger_config().chemin_db
        self.nb_annonces = 0
        self.nb_partenaires = 0
        self.nb_photos = 0
        self.nb_controles = 0

    @classmethod
    def from_crawler(cls, crawler):
        config: Config = getattr(crawler.spider, "vigie_config", None) or charger_config()
        return cls(chemin_db=config.chemin_db)

    def open_spider(self, spider=None) -> None:
        initialiser_base(self.chemin_db)

    def process_item(self, item: dict, spider=None) -> dict:
        type_item = item.get("_type")
        modele = item.get("modele")

        if type_item == "annonce" and isinstance(modele, AnnonceModel):
            self._sauver_annonce(modele)
        elif type_item == "partenaire" and isinstance(modele, PartenaireModel):
            self._sauver_partenaire(modele)
        elif type_item == "controle" and isinstance(modele, ControleModel):
            enregistrer_controle(
                self.chemin_db,
                chemin=modele.chemin,
                jeton=modele.jeton,
                jour=modele.jour,
                source=modele.source,
            )
            self.nb_controles += 1

        return item

    def _sauver_annonce(self, a: AnnonceModel) -> None:
        with ouvrir_connexion(self.chemin_db) as conn:
            conn.execute(
                """
                INSERT INTO annonces (
                    annonce, titre, isbn, partenaire, prix_saisi, etat,
                    description, url, json_ld, date_collecte, actif
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                ON CONFLICT(annonce) DO UPDATE SET
                    titre = excluded.titre,
                    isbn = excluded.isbn,
                    partenaire = excluded.partenaire,
                    prix_saisi = excluded.prix_saisi,
                    etat = excluded.etat,
                    description = excluded.description,
                    url = excluded.url,
                    json_ld = excluded.json_ld,
                    date_collecte = excluded.date_collecte,
                    actif = 1
                """,
                (
                    a.annonce, a.titre, a.isbn, a.partenaire, a.prix_saisi,
                    a.etat, a.description, a.url, a.json_ld, a.date_collecte,
                ),
            )
            for ph in a.photos:
                conn.execute(
                    """
                    INSERT INTO photos (annonce, url, largeur, source_decouverte)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(annonce, url, largeur) DO NOTHING
                    """,
                    (ph.annonce, ph.url, ph.largeur, ph.source_decouverte),
                )
                self.nb_photos += 1
        self.nb_annonces += 1

    def _sauver_partenaire(self, p: PartenaireModel) -> None:
        with ouvrir_connexion(self.chemin_db) as conn:
            conn.execute(
                """
                INSERT INTO partenaires (
                    partenaire, nom, ville, url, description, date_collecte
                )
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(partenaire) DO UPDATE SET
                    nom = excluded.nom,
                    ville = excluded.ville,
                    url = excluded.url,
                    description = excluded.description,
                    date_collecte = excluded.date_collecte
                """,
                (p.partenaire, p.nom, p.ville, p.url, p.description, p.date_collecte),
            )
        self.nb_partenaires += 1