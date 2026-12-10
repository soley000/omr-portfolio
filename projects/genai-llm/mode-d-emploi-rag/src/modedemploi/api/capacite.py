"""Test de capacité avant la mise en ligne : mémoire utilisée par le service chargé, puis après une question.

Lancer :  python -m modedemploi.api.capacite
Règle écrite avant la mesure (10/12) : pic < 900 Mo → passe même sous une limite de 1 Go ;
900 à 2 500 Mo → passe seulement si la limite actuelle est 2,7 Go (à confirmer par un essai en ligne) ;
au-delà → l'hébergement gratuit ne convient pas tel quel.
"""

from __future__ import annotations

import time

import psutil

from modedemploi.api.service import construire_service
from modedemploi.config import load_config


def mo(octets: int) -> int:
    return round(octets / 1024 ** 2)


def main() -> None:
    proc = psutil.Process()
    print(f"Au départ : {mo(proc.memory_info().rss)} Mo")
    t0 = time.perf_counter()
    service = construire_service(load_config())
    print(f"Service chargé en {time.perf_counter() - t0:.0f} s : {mo(proc.memory_info().rss)} Mo")
    for pays, q in (("FR", "Combien dure la période d'essai d'un CDI ?"), ("GA", "Combien de jours de congé par mois ?")):
        d = service.repondre(q, pays)
        print(f"Question {pays} : {d['comportement']}, modèle {d['modele']}, {d['latence_s']} s, "
              f"{mo(proc.memory_info().rss)} Mo")
    info = proc.memory_info()
    pic = getattr(info, "peak_wset", None) or info.rss      # peak_wset : pic mesuré par Windows
    verdict = ("passe même sous 1 Go" if mo(pic) < 900 else
               "passe seulement si la limite est 2,7 Go" if mo(pic) <= 2500 else "trop gros pour l'offre gratuite")
    print(f"Pic de mémoire : {mo(pic)} Mo → {verdict}")


if __name__ == "__main__":
    main()
