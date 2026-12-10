"""Le RAG : recherche hybride (mots + sens, notebook 11) + LLM avec les consignes v2.

Le reranking n'est pas retenu (notebook 12) : même taux de passage trouvé que l'hybride seul (89,3 %),
pour 17 fois plus de temps (13 s par question sur un portable, au-delà de la limite de 10 s par réponse).
"""

from __future__ import annotations

from modedemploi.index import embeddings
from modedemploi.index.bm25 import IndexBM25
from modedemploi.index.hybride import IndexHybride
from modedemploi.index.vecteurs import IndexVecteurs
from modedemploi.llm.client import LLMClient
from modedemploi.systems.bm25_llm import Bm25LLM, charger_passages


def construire_hybride(cfg: dict, passages) -> IndexHybride:
    b = cfg["recherche"]["bm25"]
    bm25 = IndexBM25(passages, stemmer=b["stemmer"], k1=b["k1"], b=b["b"])
    vecteurs, ids = embeddings.charger(embeddings.dossier_vecteurs(cfg))
    if list(ids["passage_id"]) != list(passages["passage_id"]):
        raise ValueError("Les vecteurs ne correspondent plus aux passages : relancer python -m modedemploi.index.embeddings")
    return IndexHybride(bm25, IndexVecteurs(vecteurs, ids, embeddings.Encodeur.depuis_config(cfg)))


class RAG(Bm25LLM):
    nom = "rag"

    @classmethod
    def depuis_config(cls, client: LLMClient, cfg: dict, consignes: str = "v2") -> "RAG":
        passages = charger_passages(cfg)
        return cls(client, passages, construire_hybride(cfg, passages), k=cfg["evaluation"]["k_recherche"],
                   consignes=consignes)
