"""Tests de la recherche par le sens avec un faux encodeur (aucun modèle à télécharger, compatible CI)."""

import zlib

import numpy as np
import pandas as pd
import pytest

from modedemploi.eval.questions import QuestionRef
from modedemploi.eval.recherche import evaluer_recherche
from modedemploi.index import embeddings
from modedemploi.index.bm25 import jetons
from modedemploi.index.vecteurs import IndexVecteurs


class FauxEncodeur:
    """Sac de mots haché en 64 dimensions : assez pour vérifier la plomberie, sans modèle."""
    dimension = 64

    def _vec(self, texte):
        v = np.zeros(self.dimension, dtype=np.float32)
        for m in jetons(texte):
            v[zlib.crc32(m.encode()) % self.dimension] += 1
        n = np.linalg.norm(v)
        return v / n if n else v

    def passages(self, textes, afficher=False):
        self.appels = getattr(self, "appels", 0) + 1
        return np.stack([self._vec(t) for t in textes])

    def requete(self, texte):
        return self._vec(texte)


PASSAGES = pd.DataFrame([
    {"passage_id": "F1643#001", "pays": "FR", "texte": "Période d'essai du salarié en CDI : deux mois."},
    {"passage_id": "F2258#001", "pays": "FR", "texte": "Congés payés : deux jours et demi par mois."},
    {"passage_id": "GA-CT-A049#000", "pays": "GA", "texte": "Période d'essai : un mois pour les employés."},
    {"passage_id": "GA-CT-A024#000", "pays": "GA", "texte": "Contrat à durée déterminée : deux ans au plus."},
])


def test_calcul_par_morceaux_reprise_et_lecture(tmp_path):
    enc = FauxEncodeur()
    embeddings.calculer(PASSAGES, enc, tmp_path, morceau=3, afficher=False)
    vecteurs, ids = embeddings.charger(tmp_path)
    assert vecteurs.shape == (4, 64) and list(ids["passage_id"]) == list(PASSAGES["passage_id"])
    assert not list(tmp_path.glob("morceau_*.npy"))           # morceaux nettoyés à la fin
    np.testing.assert_allclose(np.linalg.norm(vecteurs, axis=1), 1, rtol=1e-5)


def test_un_morceau_deja_fait_n_est_pas_recalcule(tmp_path):
    enc = FauxEncodeur()
    np.save(tmp_path / "morceau_000.npy", enc.passages(PASSAGES["texte"][:3].tolist()))
    enc.appels = 0
    embeddings.calculer(PASSAGES, enc, tmp_path, morceau=3, afficher=False)
    assert enc.appels == 1                                     # seul le second morceau est calculé


def test_filtre_pays_dans_qdrant(tmp_path):
    enc = FauxEncodeur()
    embeddings.calculer(PASSAGES, enc, tmp_path, afficher=False)
    idx = IndexVecteurs(*embeddings.charger(tmp_path), enc)
    assert idx.taille() == 4 and idx.pays == ["FR", "GA"]
    ga = idx.chercher("combien dure ma période d'essai", "GA", k=5)
    fr = idx.chercher("combien dure ma période d'essai", "FR", k=5)
    assert ga[0][0] == "GA-CT-A049#000" and all(p.startswith("GA-") for p, _ in ga)
    assert fr[0][0] == "F1643#001" and all(p.startswith("F") for p, _ in fr)
    assert ga[0][1] >= ga[-1][1]                               # trié du plus proche au moins proche
    with pytest.raises(ValueError):
        idx.chercher("congés", "BE")


def test_meme_evaluation_que_bm25(tmp_path):
    enc = FauxEncodeur()
    embeddings.calculer(PASSAGES, enc, tmp_path, afficher=False)
    idx = IndexVecteurs(*embeddings.charger(tmp_path), enc)
    q = QuestionRef(id="GA-001", split="dev", pays="GA", question="période d'essai d'un employé",
                    comportement_attendu="repondre", unites_attendues=["GA-CT-A049"], faits_cles=[], type=["J"])
    r = evaluer_recherche([q], idx.chercher, k=5)
    assert r.loc[0, "hit"] == 1.0 and r.loc[0, "rang"] == 1


def test_nom_court():
    assert embeddings.nom_court("intfloat/multilingual-e5-small") == "multilingual-e5-small"
