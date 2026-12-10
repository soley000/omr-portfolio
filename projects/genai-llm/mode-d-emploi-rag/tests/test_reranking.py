"""Tests du reranking avec un faux cross-encoder (aucun modèle à télécharger)."""

from modedemploi.index.reranking import IndexRerank, diversifier


class FauxMoteur:
    def __init__(self, classement):
        self.classement = classement
        self.k_demande = None

    def chercher(self, question, pays, k=5):
        self.k_demande = k
        return [(p, 1.0) for p in self.classement[:k]]


class FauxReranker:
    """Note = nombre de mots de la question présents dans le texte."""

    def noter(self, question, textes):
        mots = set(question.lower().split())
        return [float(len(mots & set(t.lower().split()))) for t in textes]


TEXTES = {"F1#001": "déménagement adresse", "F1#002": "déménagement voiture", "F1#003": "déménagement impôts",
          "F2#001": "arrêt maladie envoyer formulaire", "F3#001": "maladie"}


def test_le_reranker_reclasse_les_candidats():
    base = FauxMoteur(["F1#001", "F1#002", "F3#001", "F2#001"])
    r = IndexRerank(base, FauxReranker(), TEXTES, candidats=30).chercher("arrêt maladie envoyer", "FR", k=2)
    assert [p for p, _ in r] == ["F2#001", "F3#001"]
    assert base.k_demande == 30                      # on demande 30 candidats à la recherche hybride


def test_diversifier_limite_les_passages_par_fiche():
    cl = [("F1#001", 3.0), ("F1#002", 2.9), ("F1#003", 2.8), ("F2#001", 1.0), ("GA-CT-A024#000", 0.5)]
    assert [p for p, _ in diversifier(cl, 2)] == ["F1#001", "F1#002", "F2#001", "GA-CT-A024#000"]
    assert diversifier(cl, None) == cl


def test_rerank_et_diversite_ensemble():
    base = FauxMoteur(["F1#001", "F1#002", "F1#003", "F2#001"])
    r = IndexRerank(base, FauxReranker(), TEXTES, max_par_fiche=1).chercher("déménagement maladie", "FR", k=3)
    assert [p.split("#")[0] for p, _ in r] == ["F1", "F2"]   # une seule fois F1, puis F2 ; F3 absent des candidats
