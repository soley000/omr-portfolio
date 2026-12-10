"""Recherche par le sens dans Qdrant, filtrée par pays.

Qdrant est une base de données de vecteurs : on lui donne le vecteur de la question, elle rend
les passages dont les vecteurs sont les plus proches (similarité cosinus : 1 = même sens, 0 = sans rapport).

Ici, Qdrant tourne en mémoire, dans le programme (pas de serveur à installer) : la collection est
reconstruite en quelques secondes à partir des vecteurs gardés sur disque. En phase 7, le même code
pourra parler à un Qdrant lancé dans Docker.

Le filtre pays est appliqué DANS la recherche (condition sur le champ « pays »), jamais après :
une question pour le Gabon ne peut pas recevoir un passage français.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from qdrant_client import QdrantClient, models

COLLECTION = "passages"


class IndexVecteurs:
    def __init__(self, vecteurs: np.ndarray, ids: pd.DataFrame, encodeur, client: QdrantClient | None = None):
        self.encodeur = encodeur
        self.client = client or QdrantClient(":memory:")
        self._ids = ids["passage_id"].to_numpy()
        self._pays = sorted(ids["pays"].unique())
        if self.client.collection_exists(COLLECTION):
            self.client.delete_collection(COLLECTION)
        self.client.create_collection(COLLECTION, vectors_config=models.VectorParams(
            size=vecteurs.shape[1], distance=models.Distance.COSINE))
        # (index sur « pays » : utile seulement avec un serveur Qdrant, ajouté en phase 7 avec Docker)
        self.client.upload_collection(COLLECTION, vectors=vecteurs,
                                      payload=[{"passage_id": p, "pays": c} for p, c in zip(ids["passage_id"], ids["pays"])],
                                      ids=list(range(len(ids))), batch_size=512)

    @property
    def pays(self) -> list[str]:
        return self._pays

    def taille(self) -> int:
        return self.client.count(COLLECTION).count

    def chercher(self, question: str, pays: str, k: int = 5) -> list[tuple[str, float]]:
        """Les k passages les plus proches en sens, dans le pays demandé uniquement (même signature que BM25)."""
        if pays not in self._pays:
            raise ValueError(f"Pays inconnu : {pays!r} (disponibles : {self._pays})")
        filtre = models.Filter(must=[models.FieldCondition(key="pays", match=models.MatchValue(value=pays))])
        r = self.client.query_points(COLLECTION, query=self.encodeur.requete(question).tolist(),
                                     query_filter=filtre, limit=k, with_payload=True)
        return [(p.payload["passage_id"], float(p.score)) for p in r.points]
