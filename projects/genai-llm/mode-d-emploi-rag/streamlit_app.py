"""Démo publique de « Jeune Actif, mode d'emploi » (Streamlit Community Cloud).

Même service que l'API FastAPI (modedemploi.api.service) : RAG du test officiel, délai maximal, modèle de repli.
Lancer en local :  streamlit run streamlit_app.py
"""

import base64
import sys
from pathlib import Path

RACINE = Path(__file__).parent
sys.path.insert(0, str(RACINE / "src"))      # le paquet sans installation (Streamlit Cloud)

import streamlit as st  # noqa: E402

from modedemploi.api.donnees import preparer  # noqa: E402
from modedemploi.api.rendu import CSS, carte_message, carte_reponse  # noqa: E402
from modedemploi.api.service import ServiceIndisponible, construire_service  # noqa: E402
from modedemploi.config import load_config  # noqa: E402

PAYS = {"France": "FR", "Gabon": "GA"}
EXEMPLES = {
    "France": ["Combien dure la période d'essai d'un CDI ?", "Combien de jours de congés payés ai-je par mois ?",
               "Comment saisir les prud'hommes ?"],
    "Gabon": ["Combien de jours de congé par mois ?", "Mon employeur peut-il rompre ma période d'essai sans préavis ?",
              "Que faire en cas de harcèlement au travail ?"],
}
LOGO = ('<img alt="" src="data:image/svg+xml;base64,'
        + base64.b64encode((RACINE / "src" / "modedemploi" / "api" / "static" / "logo.svg").read_bytes()).decode() + '">')  # st.html retire les <svg>

st.set_page_config(page_title="Jeune Actif, mode d'emploi", page_icon="📖", layout="centered")
st.html(f"<style>{CSS}</style>")


@st.cache_resource(show_spinner="Chargement des textes officiels et de l'index (environ 30 s, une minute en ligne au premier lancement)…")
def service():
    return construire_service(preparer(load_config()))     # en ligne : télécharge d'abord les données (une fois)


st.html(f"""
<div class="entete">
  <div class="marque">{LOGO}<h1>Jeune Actif, <span>mode d'emploi</span></h1></div>
  <p class="sous-titre">Premier emploi, alternance ou stage : pose ta question sur tes droits au travail,
  en France ou au Gabon. Chaque réponse cite le texte officiel.</p>
</div>
<div class="bandeau" role="note"><strong>Démonstrateur.</strong> Les réponses sont des informations générales,
pas un conseil juridique. Lors de l'évaluation, environ 5 % des affirmations n'étaient pas appuyées par la source :
vérifie toujours le texte cité avant d'agir.</div>
""")

formulaire = st.container(border=True, key="formulaire")   # la carte blanche, comme la page FastAPI
with formulaire:
    pays = st.segmented_control("1. Ton pays de travail", list(PAYS), key="pays")


def _exemple():
    if st.session_state.get("exemple"):
        st.session_state.question = st.session_state.exemple


with formulaire:
    question = st.text_area("2. Ta question", key="question", max_chars=500,
                            placeholder="Écris ta question avec tes mots.")
    if pays:
        st.pills("Exemples", EXEMPLES[pays], key="exemple", on_change=_exemple, label_visibility="collapsed")
    pret = bool(pays) and len(question.strip()) >= 3
    demande = st.button("Demander", type="primary", disabled=not pret)
    if not pays:
        st.caption("Choisis d'abord ton pays de travail.")

if demande:
    with st.spinner("Je cherche dans les textes officiels, puis je rédige la réponse…"):
        try:
            st.html(carte_reponse(service().repondre(question.strip(), PAYS[pays])))
        except ServiceIndisponible:
            st.html(carte_message("Le service est momentanément surchargé. Réessaie dans une minute."))

st.html("""<p class="pied">Sources : Service-Public.gouv.fr / DILA (Licence Ouverte v2.0) ; Loi n°022/2021 portant
Code du travail en République gabonaise, Journal officiel n°139. Projet de portfolio, réponses générées par un LLM
à partir de ces textes.</p>""")
