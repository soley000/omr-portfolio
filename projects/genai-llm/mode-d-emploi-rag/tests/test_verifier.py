"""Tests de l'outil de vérification humaine du juge : lecture, contexte, enregistrement, serveur."""

import json
import threading
import urllib.request

import pandas as pd
import pytest

from modedemploi.eval.verifier import charger_lignes, contexte, creer_serveur, enregistrer

LIGNES = pd.DataFrame([
    {"id": "GA-005", "question": "Durée d'un CDD ?", "texte": "Un CDD dure deux ans au plus.", "verdict_juge": "appuyée",
     "preuve": "GA-CT-A024#000", "mon_avis": "", "remarque": ""},
    {"id": "FR-036", "question": "Mutuelle ?", "texte": "L'employeur négocie le contrat.", "verdict_juge": "NON appuyée",
     "preuve": "", "mon_avis": "", "remarque": ""},
])
REPONSES = {"FR-036": {"reponse": "Vous êtes obligé…", "citations": ["F20739#002", "F20740#000"]}}
TEXTES = {"GA-CT-A024#000": "Article 24 : deux ans.", "F20739#002": "Mutuelle obligatoire.", "F20740#000": "Dispenses."}


@pytest.fixture
def csv(tmp_path):
    chemin = tmp_path / "verification_juge_dev.csv"
    enregistrer(LIGNES, chemin)
    return chemin


def test_relecture_identique(csv):
    df = charger_lignes(csv)
    assert df.equals(LIGNES)
    assert csv.read_bytes().startswith(b"\xef\xbb\xbf")        # BOM : Excel lit les accents


def test_contexte_preuve_ou_tous_les_passages_cites():
    appuyee = contexte(LIGNES.iloc[0].to_dict(), REPONSES, TEXTES)
    assert [p["id"] for p in appuyee["passages"]] == ["GA-CT-A024#000"]
    non = contexte(LIGNES.iloc[1].to_dict(), REPONSES, TEXTES)
    assert [p["id"] for p in non["passages"]] == ["F20739#002", "F20740#000"]
    assert non["reponse"] == "Vous êtes obligé…"


def _appel(port, chemin, donnees=None):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{chemin}",
                                 data=json.dumps(donnees).encode() if donnees is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        return r.read().decode("utf-8")


def test_le_serveur_enregistre_l_avis_dans_le_csv(csv):
    df = charger_lignes(csv)
    serveur = creer_serveur(df, csv, REPONSES, TEXTES, port=0)
    port = serveur.server_address[1]
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    try:
        assert "Vérification du juge" in _appel(port, "/")
        d = json.loads(_appel(port, "/api/ligne/1"))
        assert d["ligne"]["id"] == "FR-036" and d["faites"] == 0
        r = json.loads(_appel(port, "/api/avis", {"i": 1, "avis": "p", "remarque": " c'est faux "}))
        assert r["ok"] and r["faites"] == 1 and r["accord"] == 0
        relu = charger_lignes(csv)
        assert relu.loc[1, "mon_avis"] == "pas d'accord" and relu.loc[1, "remarque"] == "c'est faux"
        assert relu.loc[0, "mon_avis"] == ""                   # le reste n'a pas bougé
    finally:
        serveur.shutdown()
