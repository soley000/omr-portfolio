"""Petit outil de vérification humaine du LLM juge, dans le navigateur.

Une ligne du fichier evaluation/verification_juge_dev.csv à la fois : la question, la réponse du RAG,
l'affirmation et le verdict du juge à gauche ; le texte du passage cité à droite. On clique
« D'accord » ou « Pas d'accord » (ou touches D / P), une remarque si besoin, et la colonne
`mon_avis` est enregistrée aussitôt dans le CSV. Rien d'autre n'est modifié.

    python -m modedemploi.eval.verifier

La page s'ouvre toute seule (http://127.0.0.1:8765). Ctrl+C dans le terminal pour arrêter.
Aucune bibliothèque à installer : seulement Python, pandas et le serveur web intégré à Python.
"""

from __future__ import annotations

import argparse
import json
import os
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pandas as pd

COLONNES = ["id", "question", "texte", "verdict_juge", "preuve", "mon_avis", "remarque"]
AVIS = {"d": "d'accord", "p": "pas d'accord"}


# ---------- Données ----------

def charger_lignes(chemin: Path) -> pd.DataFrame:
    df = pd.read_csv(chemin, sep=";", encoding="utf-8-sig", dtype=str).fillna("")
    manquantes = [c for c in COLONNES if c not in df.columns]
    if manquantes:
        raise ValueError(f"Colonnes absentes de {chemin.name} : {manquantes}")
    return df


def enregistrer(df: pd.DataFrame, chemin: Path) -> None:
    """Écrit d'abord un fichier temporaire, puis le remplace : jamais de CSV à moitié écrit."""
    tmp = chemin.with_suffix(".tmp")
    df.to_csv(tmp, sep=";", index=False, encoding="utf-8-sig")
    os.replace(tmp, chemin)


def contexte(ligne: dict, reponses: dict[str, dict], textes: dict[str, str]) -> dict:
    """Ce qu'il faut lire pour juger une ligne : la réponse complète et le ou les passages.
    Affirmation appuyée : le passage donné en preuve. Non appuyée (pas de preuve) : tous les passages cités."""
    rep = reponses.get(ligne["id"], {})
    ids = [ligne["preuve"]] if ligne["preuve"] else rep.get("citations", [])
    return {"reponse": rep.get("reponse", ""),
            "passages": [{"id": p, "texte": textes.get(p, "(passage introuvable dans les données)")} for p in ids]}


def charger_donnees(cfg: dict) -> tuple[dict[str, dict], dict[str, str]]:
    """Réponses du RAG (passe du dev) et texte des passages, depuis le dossier de données."""
    from modedemploi.config import data_dir, data_path

    runs = data_dir(cfg) / "runs" / f"rag_{cfg['llm']['champion']}_dev.jsonl"
    reponses = {}
    if runs.exists():
        with open(runs, encoding="utf-8") as f:
            for l in f:
                s = json.loads(l)
                if s.get("reponse"):
                    reponses[s["id"]] = s["reponse"]
    textes = {}
    for cle in ("processed_france", "processed_gabon"):
        fichier = sorted(data_path(cfg, cle).glob("passages_*.parquet"))[-1]
        p = pd.read_parquet(fichier, columns=["passage_id", "texte"])
        textes.update(zip(p["passage_id"], p["texte"]))
    return reponses, textes


# ---------- Serveur ----------

def creer_serveur(df: pd.DataFrame, chemin: Path, reponses: dict, textes: dict, port: int = 8765) -> ThreadingHTTPServer:
    verrou = threading.Lock()

    def etat() -> dict:
        avis = df["mon_avis"].str.strip()
        return {"total": len(df), "faites": int((avis != "").sum()),
                "accord": int(avis.str.lower().str.startswith("d").sum())}

    class Gestionnaire(BaseHTTPRequestHandler):
        def log_message(self, *args):          # pas de journal à chaque clic dans le terminal
            pass

        def _envoyer(self, code: int, corps: bytes, type_: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", type_)
            self.send_header("Content-Length", str(len(corps)))
            self.end_headers()
            self.wfile.write(corps)

        def _json(self, obj: dict, code: int = 200) -> None:
            self._envoyer(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self._envoyer(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
            elif self.path.startswith("/api/ligne/"):
                try:
                    i = int(self.path.rsplit("/", 1)[1])
                    ligne = df.iloc[i].to_dict()
                except (ValueError, IndexError):
                    return self._json({"erreur": "ligne inconnue"}, 404)
                self._json({"i": i, "ligne": ligne, **contexte(ligne, reponses, textes), **etat()})
            else:
                self._json({"erreur": "introuvable"}, 404)

        def do_POST(self):
            if self.path != "/api/avis":
                return self._json({"erreur": "introuvable"}, 404)
            n = int(self.headers.get("Content-Length", 0))
            try:
                d = json.loads(self.rfile.read(n) or b"{}")
                i, avis = int(d["i"]), AVIS[d["avis"]]
                if not 0 <= i < len(df):
                    raise IndexError
            except (ValueError, KeyError, IndexError, json.JSONDecodeError):
                return self._json({"erreur": "requête invalide"}, 400)
            with verrou:
                df.iat[i, df.columns.get_loc("mon_avis")] = avis
                df.iat[i, df.columns.get_loc("remarque")] = str(d.get("remarque", "")).strip()
                enregistrer(df, chemin)
            self._json({"ok": True, **etat()})

    return ThreadingHTTPServer(("127.0.0.1", port), Gestionnaire)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", type=int, default=8765)
    a = p.parse_args()
    from modedemploi.config import PROJECT_ROOT, load_config

    cfg = load_config()
    chemin = PROJECT_ROOT / "evaluation" / "verification_juge_dev.csv"
    if not chemin.exists():
        raise SystemExit(f"Fichier absent : {chemin} (exécuter d'abord le notebook 14)")
    df = charger_lignes(chemin)
    print("Chargement des réponses et des passages…")
    reponses, textes = charger_donnees(cfg)
    serveur = creer_serveur(df, chemin, reponses, textes, a.port)
    adresse = f"http://127.0.0.1:{a.port}"
    faites = int((df["mon_avis"].str.strip() != "").sum())
    print(f"{len(df)} lignes, {faites} déjà remplies. Page : {adresse}  (Ctrl+C pour arrêter)")
    webbrowser.open(adresse)
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        print("\nArrêté. Tout est enregistré dans", chemin)


# ---------- La page ----------

PAGE = r"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Vérification du juge</title>
<style>
:root{--fond:#f6f6f4;--carte:#fff;--texte:#1d1d1b;--doux:#6b6b66;--bord:#deddd8;--vert:#1f7a4d;--vert-f:#e3f2ea;
--rouge:#b3261e;--rouge-f:#fbe7e5;--accent:#2f5bd3;--surl:#fff1a8}
@media (prefers-color-scheme:dark){:root{--fond:#161615;--carte:#20201e;--texte:#ecebe6;--doux:#a3a29c;--bord:#3a3a36;
--vert:#6fcf97;--vert-f:#1d3328;--rouge:#f2958d;--rouge-f:#3a2220;--accent:#8aa8ff;--surl:#5a4d10}}
*{box-sizing:border-box}body{margin:0;background:var(--fond);color:var(--texte);font:15px/1.5 system-ui,sans-serif}
header{display:flex;gap:16px;align-items:center;padding:10px 20px;border-bottom:1px solid var(--bord);background:var(--carte)}
header b{font-size:16px}.barre{flex:1;height:8px;background:var(--bord);border-radius:4px;overflow:hidden}
.barre div{height:100%;background:var(--accent);width:0}
main{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.2fr);gap:16px;padding:16px 20px}
@media (max-width:900px){main{grid-template-columns:1fr}}
.carte{background:var(--carte);border:1px solid var(--bord);border-radius:10px;padding:14px 16px}
.etiq{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--doux);margin:10px 0 2px}
.etiq:first-child{margin-top:0}.aff{font-size:18px;font-weight:600;padding:10px 12px;border-left:4px solid var(--accent);background:var(--fond);border-radius:4px}
.verdict{display:inline-block;padding:2px 10px;border-radius:12px;font-weight:600}
.oui{background:var(--vert-f);color:var(--vert)}.non{background:var(--rouge-f);color:var(--rouge)}
.rep{color:var(--doux);font-size:14px;max-height:9em;overflow:auto}
.passage{white-space:pre-wrap;font-size:14px;max-height:60vh;overflow:auto;border-top:1px solid var(--bord);padding-top:8px;margin-top:6px}
mark{background:var(--surl);color:inherit;border-radius:2px}
.aide{font-size:13px;color:var(--doux);margin:8px 0}
.actions{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-top:12px}
button{font:inherit;padding:8px 14px;border-radius:8px;border:1px solid var(--bord);background:var(--carte);color:var(--texte);cursor:pointer}
button.d{background:var(--vert);color:#fff;border:0}button.p{background:var(--rouge);color:#fff;border:0}
input{font:inherit;flex:1;min-width:200px;padding:8px;border:1px solid var(--bord);border-radius:8px;background:var(--fond);color:var(--texte)}
.deja{font-weight:600}.msg{font-size:13px;color:var(--doux);min-height:1.2em}
</style></head><body>
<header><b>Vérification du juge</b><span id="pos"></span><div class="barre"><div id="prog"></div></div><span id="score"></span></header>
<main>
<section class="carte">
  <div class="etiq">Question <span id="qid"></span></div><div id="question"></div>
  <div class="etiq">Réponse du RAG</div><div class="rep" id="reponse"></div>
  <div class="etiq">Affirmation à vérifier</div><div class="aff" id="texte"></div>
  <div class="etiq">Verdict du juge</div><span id="verdict" class="verdict"></span> <span id="preuve" class="aide"></span>
  <p class="aide">« D'accord » = le juge a raison : l'idée <b>est</b> dans le passage s'il dit « appuyée », elle <b>n'y est pas</b> s'il dit « NON appuyée ».</p>
  <div class="etiq">Mon avis</div><div class="deja" id="deja"></div>
  <div class="actions"><button class="d" onclick="valider('d')">D'accord (D)</button>
    <button class="p" onclick="valider('p')">Pas d'accord (P)</button>
    <input id="remarque" placeholder="Remarque (facultative)…"></div>
  <div class="actions"><button onclick="aller(i-1)">← Précédente</button><button onclick="aller(i+1)">Suivante →</button>
    <button onclick="prochaine()">Prochaine non remplie</button></div>
  <div class="msg" id="msg"></div>
</section>
<section class="carte"><div class="etiq">Passage(s) à lire</div><div id="passages"></div></section>
</main>
<script>
let i=0,total=0,ligne=null;
const sans=s=>s.normalize("NFD").replace(/[̀-ͯ]/g,"").toLowerCase();
const echap=s=>s.replace(/[&<>]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;"}[c]));
const vides=new Set(["avec","dans","pour","sont","votre","vous","cette","leur","elle","doit","peut","plus","tout","tous","entre"]);
function surligner(t,aff){const mots=[...new Set(sans(aff).match(/[a-z0-9]{4,}/g)||[])].filter(m=>!vides.has(m));
  const base=sans(t);let marques=new Array(t.length).fill(false);
  for(const m of mots){let k=base.indexOf(m);while(k>=0){if(k===0||!/[a-z0-9]/.test(base[k-1])){for(let j=k;j<k+m.length;j++)marques[j]=true;}k=base.indexOf(m,k+1);}}
  let out="",dans=false;for(let j=0;j<t.length;j++){if(marques[j]!==dans){out+=marques[j]?"<mark>":"</mark>";dans=marques[j];}out+=echap(t[j]);}
  return out+(dans?"</mark>":"");}
function maj(e){total=e.total;document.getElementById("prog").style.width=(100*e.faites/e.total)+"%";
  document.getElementById("score").textContent=`${e.faites}/${e.total} remplies`+(e.faites?` · accord ${Math.round(100*e.accord/e.faites)} %`:"");}
async function aller(n){if(n<0||(total&&n>=total))return;const r=await fetch("/api/ligne/"+n);if(!r.ok)return;const d=await r.json();
  i=d.i;ligne=d.ligne;maj(d);document.getElementById("pos").textContent=`Ligne ${i+1} / ${d.total}`;
  document.getElementById("qid").textContent="("+ligne.id+")";document.getElementById("question").textContent=ligne.question;
  document.getElementById("reponse").textContent=d.reponse||"(réponse introuvable)";document.getElementById("texte").textContent=ligne.texte;
  const v=document.getElementById("verdict"),ok=ligne.verdict_juge.startsWith("appuy");v.textContent=ligne.verdict_juge;v.className="verdict "+(ok?"oui":"non");
  document.getElementById("preuve").textContent=ligne.preuve?"preuve : "+ligne.preuve:"pas de preuve : tous les passages cités sont affichés";
  document.getElementById("deja").textContent=ligne.mon_avis?"Déjà rempli : "+ligne.mon_avis:"";document.getElementById("remarque").value=ligne.remarque||"";
  document.getElementById("passages").innerHTML=d.passages.map(p=>`<div class="etiq">${echap(p.id)}</div><div class="passage">${surligner(p.texte,ligne.texte)}</div>`).join("")||"<p class='aide'>Aucun passage.</p>";
  document.getElementById("msg").textContent="";}
async function valider(a){const r=await fetch("/api/avis",{method:"POST",headers:{"Content-Type":"application/json"},
  body:JSON.stringify({i,avis:a,remarque:document.getElementById("remarque").value})});
  const d=await r.json();if(!d.ok){document.getElementById("msg").textContent="Erreur : non enregistré";return;}
  maj(d);if(i+1<total)aller(i+1);else{document.getElementById("msg").textContent="Dernière ligne enregistrée. Tu peux fermer la page et arrêter le terminal (Ctrl+C).";aller(i);}}
async function prochaine(){for(let n=0;n<total;n++){const k=(i+1+n)%total;const d=await (await fetch("/api/ligne/"+k)).json();if(!d.ligne.mon_avis){aller(k);return;}}
  document.getElementById("msg").textContent="Toutes les lignes sont remplies.";}
document.addEventListener("keydown",e=>{if(e.target.tagName==="INPUT"){if(e.key==="Enter")e.target.blur();return;}
  if(e.key==="d"||e.key==="D")valider("d");else if(e.key==="p"||e.key==="P")valider("p");
  else if(e.key==="ArrowRight")aller(i+1);else if(e.key==="ArrowLeft")aller(i-1);});
aller(0);
</script></body></html>"""


if __name__ == "__main__":
    main()
