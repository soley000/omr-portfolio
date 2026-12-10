"""Embeddings : transformer chaque passage en une liste de nombres (un vecteur) qui résume son sens.

Deux textes de sens proche ont des vecteurs proches, même sans mot commun :
« CDD » et « contrat à durée déterminée », « je suis malade » et « arrêt maladie ».

Modèle : multilingual-e5-small (gratuit, local, bon en français, 384 nombres par texte).
Les modèles e5 demandent un préfixe : « query: » pour une question, « passage: » pour un document.

Calculer les 34 680 vecteurs prend plusieurs minutes sur un ordinateur portable : on le fait une fois,
dans le terminal, et on les garde sur disque (un fichier .npy et la liste des identifiants).

    python -m modedemploi.index.embeddings
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import numpy as np
import pandas as pd

from modedemploi.config import data_dir, load_config


class Encodeur:
    """Enveloppe d'un modèle sentence-transformers. Le modèle est téléchargé la première fois (~470 Mo)."""

    def __init__(self, modele: str, prefixe_requete: str = "", prefixe_passage: str = "", lot: int = 32):
        from sentence_transformers import SentenceTransformer  # import ici : lourd, et inutile pour les tests

        self.nom = modele
        self.prefixe_requete, self.prefixe_passage, self.lot = prefixe_requete, prefixe_passage, lot
        self._modele = SentenceTransformer(modele, device="cpu")

    @classmethod
    def depuis_config(cls, cfg: dict) -> "Encodeur":
        e = cfg["embeddings"]
        return cls(e["modele"], e.get("prefixe_requete", ""), e.get("prefixe_passage", ""), e.get("lot", 32))

    @property
    def dimension(self) -> int:
        return self._modele.get_sentence_embedding_dimension()

    def passages(self, textes: list[str], afficher: bool = False) -> np.ndarray:
        return self._modele.encode([self.prefixe_passage + t for t in textes], batch_size=self.lot,
                                   normalize_embeddings=True, show_progress_bar=afficher, convert_to_numpy=True)

    def requete(self, texte: str) -> np.ndarray:
        return self._modele.encode([self.prefixe_requete + texte], normalize_embeddings=True, convert_to_numpy=True)[0]


def nom_court(modele: str) -> str:
    """« intfloat/multilingual-e5-small » -> « multilingual-e5-small » (pour les noms de fichiers)."""
    return modele.rsplit("/", 1)[-1]


def dossier_vecteurs(cfg: dict) -> Path:
    return data_dir(cfg) / "index" / nom_court(cfg["embeddings"]["modele"])


def calculer(passages: pd.DataFrame, encodeur, dossier: Path, morceau: int = 2048, afficher: bool = True) -> None:
    """Calcule les vecteurs par morceaux de `morceau` passages, chacun gardé sur disque :
    une coupure (ou un Ctrl+C) ne fait perdre que le morceau en cours."""
    dossier.mkdir(parents=True, exist_ok=True)
    ids = passages["passage_id"].tolist()
    textes = passages["texte"].tolist()
    n = len(ids)
    t0 = time.perf_counter()
    for i, debut in enumerate(range(0, n, morceau)):
        f = dossier / f"morceau_{i:03d}.npy"
        if f.exists():
            continue
        np.save(f, encodeur.passages(textes[debut:debut + morceau]).astype(np.float32))
        if afficher:
            fait = min(debut + morceau, n)
            ecoule = time.perf_counter() - t0
            print(f"{fait:6}/{n} passages | {ecoule / 60:5.1f} min", flush=True)
    vecteurs = np.concatenate([np.load(dossier / f"morceau_{i:03d}.npy")
                               for i in range((n + morceau - 1) // morceau)])
    np.save(dossier / "vecteurs.npy", vecteurs)
    pd.DataFrame({"passage_id": ids, "pays": passages["pays"].tolist()}).to_parquet(dossier / "ids.parquet")
    for f in dossier.glob("morceau_*.npy"):
        f.unlink()


def charger(dossier: Path) -> tuple[np.ndarray, pd.DataFrame]:
    """Les vecteurs et leurs identifiants, dans le même ordre."""
    vecteurs = np.load(dossier / "vecteurs.npy")
    ids = pd.read_parquet(dossier / "ids.parquet")
    if len(vecteurs) != len(ids):
        raise ValueError("vecteurs.npy et ids.parquet n'ont pas la même longueur : recalculer.")
    return vecteurs, ids


def main() -> None:
    argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter).parse_args()
    from modedemploi.systems.bm25_llm import charger_passages

    cfg = load_config()
    dossier = dossier_vecteurs(cfg)
    if (dossier / "vecteurs.npy").exists():
        print(f"Déjà calculés : {dossier / 'vecteurs.npy'} (supprimer le dossier pour recalculer)")
        return
    passages = charger_passages(cfg)
    print(f"Modèle {cfg['embeddings']['modele']} (téléchargé la première fois) …")
    encodeur = Encodeur.depuis_config(cfg)
    print(f"{len(passages)} passages, {encodeur.dimension} nombres par vecteur → {dossier}")
    calculer(passages, encodeur, dossier)
    print("Terminé.")


if __name__ == "__main__":
    main()
