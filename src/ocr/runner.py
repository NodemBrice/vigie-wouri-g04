"""Point d'entrée Mission 5 (OCR & vérifications) appelé par main.py."""

from __future__ import annotations

from src.config import Config, charger_config
from src.ocr.lecture_captures import verifier_tout


def executer(config: Config | None = None) -> dict[str, int]:
    cfg = config or charger_config()
    return verifier_tout(cfg)