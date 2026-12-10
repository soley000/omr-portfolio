"""Le rendu HTML d'une réponse pour la démo Streamlit. Tout texte venant du LLM ou du corpus est échappé."""

from __future__ import annotations

from html import escape
from pathlib import Path

LIBELLES = {"repondre": "Réponse sourcée", "renvoyer": "À vérifier auprès d'un organisme",
            "refuser": "Hors du champ de l'assistant", "preciser_pays": "Pays à préciser"}

CSS = (Path(__file__).parent / "static" / "demo.css").read_text(encoding="utf-8")


def _date_fr(iso: str | None) -> str | None:
    return "/".join(reversed(iso.split("-"))) if iso else None


def _sources(liste: list[dict]) -> str:
    items = []
    for s in liste:
        titre = escape(s["titre"])
        lien = (f'<a href="{escape(s["url"])}" target="_blank" rel="noopener">{titre}</a>' if s["url"]
                else f"<strong>{titre}</strong>")
        infos = " · ".join(x for x in (escape(s["id"]), f"version du {_date_fr(s['date'])}" if s["date"] else None) if x)
        extrait = (f'<details><summary>Voir le passage lu</summary><p class="extrait">{escape(s["extrait"])}</p></details>'
                   if s["extrait"] else "")
        items.append(f'<li>{lien}<div class="meta">{infos}</div>{extrait}</li>')
    return f'<ul class="sources">{"".join(items)}</ul>'


def carte_reponse(d: dict) -> str:
    parties = [f'<span class="badge b-{escape(d["comportement"])}">{LIBELLES[d["comportement"]]} · {escape(d["pays_nom"])}</span>',
               f'<p class="texte">{escape(d["reponse"])}</p>']
    if d.get("renvoi"):
        parties.append(f'<p class="renvoi">{escape(d["renvoi"])}</p>')
    if d["sources"]:
        parties += ["<h2>Sources</h2>", _sources(d["sources"])]
    for v in d.get("droits_voisins") or []:
        parties += ["<h2>À savoir aussi</h2>", f'<p class="texte">{escape(v["texte"])}</p>']
        if v["sources"]:
            parties.append(_sources(v["sources"]))
    latence = str(d["latence_s"]).replace(".", ",")
    parties.append(f'<p class="meta">Modèle : {escape(d["modele"])}{" (repli)" if d["repli"] else ""} · {latence} s</p>')
    return f'<div class="carte">{"".join(parties)}</div>'


def carte_message(texte: str) -> str:
    return f'<div class="carte"><span class="badge b-erreur">Indisponible</span><p class="texte">{escape(texte)}</p></div>'
