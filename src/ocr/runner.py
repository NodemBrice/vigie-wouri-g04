from src.config import charger_config
from volet_ia import verifier_tout


def executer(config=None):
    if config is None:
        config = charger_config()
    return verifier_tout(config)