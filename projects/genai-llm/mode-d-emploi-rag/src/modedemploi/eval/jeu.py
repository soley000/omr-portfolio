"""Le jeu d'évaluation : lecture, contrôles, empreinte (gel).

Le fichier `evaluation/questions_v1.yaml` est écrit à la main, relu par Rosette-Michèle, puis figé :
son empreinte SHA-256 est inscrite dans config.yaml et vérifiée par un test. Le modifier ensuite
fait échouer les tests : on ne retouche pas l'examen après coup.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from pathlib import Path

import pandas as pd
import yaml

from modedemploi.answer import unite_du_passage
from modedemploi.config import PROJECT_ROOT
from modedemploi.eval.questions import QuestionRef
from modedemploi.text import normalize


def chemin_jeu(cfg: dict) -> Path:
    return PROJECT_ROOT / cfg["evaluation"]["jeu"]["fichier"]


def empreinte(path: str | Path) -> str:
    """SHA-256 du fichier, octet par octet."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def charger(path: str | Path) -> list[QuestionRef]:
    """Lit et valide le jeu ; refuse les identifiants en double."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    questions = [QuestionRef(**q) for q in data["questions"]]
    doublons = [i for i, n in Counter(q.id for q in questions).items() if n > 1]
    if doublons:
        raise ValueError(f"Identifiants en double : {doublons}")
    return questions


def verifier_gel(cfg: dict) -> bool:
    """Vrai si le jeu est figé et intact ; erreur s'il a été modifié après le gel."""
    attendue = cfg["evaluation"]["jeu"].get("sha256")
    if not attendue:
        return False
    reelle = empreinte(chemin_jeu(cfg))
    if reelle != attendue:
        raise ValueError(f"Le jeu d'évaluation a été modifié après le gel ({reelle[:12]}… au lieu de {attendue[:12]}…).")
    return True


def tableau(questions: list[QuestionRef]) -> pd.DataFrame:
    return pd.DataFrame([q.model_dump() for q in questions])


def controler_contre_corpus(questions: list[QuestionRef], passages: pd.DataFrame) -> pd.DataFrame:
    """Pour chaque question : les unités attendues existent-elles, sont-elles du bon pays,
    et chaque fait clé apparaît-il dans au moins un passage de ces unités ?"""
    passages = passages.assign(unite=passages["passage_id"].map(unite_du_passage),
                               texte_norm=passages["texte"].map(normalize))
    par_unite = passages.groupby("unite")
    lignes = []
    for q in questions:
        absentes = [u for u in q.unites_attendues if u not in par_unite.groups]
        mauvais_pays = [u for u in q.unites_attendues if u in par_unite.groups and q.pays
                        and par_unite.get_group(u)["pays"].iloc[0] != q.pays]
        textes = " ".join(par_unite.get_group(u)["texte_norm"].str.cat(sep=" ")
                          for u in q.unites_attendues if u in par_unite.groups)
        faits_absents = [v[0] for v in q.faits_cles if not any(normalize(x) in textes for x in v)]
        lignes.append({"id": q.id, "unites_absentes": absentes, "unites_autre_pays": mauvais_pays,
                       "faits_introuvables": faits_absents,
                       "ok": not absentes and not mauvais_pays and not faits_absents})
    return pd.DataFrame(lignes)
