"""Tests de la fusion par rangs réciproques (RRF) avec deux faux moteurs."""

import pytest

from modedemploi.index.hybride import IndexHybride


class FauxMoteur:
    def __init__(self, classement):
        self.classement = classement

    def chercher(self, question, pays, k=5):
        return [(p, 1.0) for p in self.classement[:k]]


def test_un_passage_bien_classe_par_les_deux_passe_devant():
    mots = FauxMoteur(["A", "B", "C"])
    sens = FauxMoteur(["C", "D", "A"])
    r = IndexHybride(mots, sens).chercher("q", "FR", k=4)
    ids = [p for p, _ in r]
    assert ids[:2] == ["A", "C"]                    # présents dans les deux classements
    assert set(ids) == {"A", "B", "C", "D"}
    assert r[0][1] == pytest.approx(1 / 61 + 1 / 63, abs=1e-6)


def test_rattrape_ce_qu_un_seul_moteur_trouve():
    mots = FauxMoteur(["X", "Y"])                   # BM25 rate la bonne fiche
    sens = FauxMoteur(["BON", "Y"])
    ids = [p for p, _ in IndexHybride(mots, sens).chercher("q", "FR", k=3)]
    assert "BON" in ids and ids[0] == "Y"           # Y : 2e chez les deux, devant deux 1res places isolées


def test_k_et_ordre_stable():
    r = IndexHybride(FauxMoteur(list("ABCDEFG")), FauxMoteur(list("GFEDCBA"))).chercher("q", "FR", k=3)
    assert len(r) == 3 and r == sorted(r, key=lambda x: (-x[1], x[0]))
