"""La règle de décision (fixée le 20/11/2026 avant toute mesure, dans config.yaml : evaluation.regle_decision).

Le RAG final est retenu face à la référence (BM25 + LLM) si les cinq critères passent sur le jeu de test.
Si un critère échoue, on ne déplace pas la règle : on l'écrit, et on documente la décision prise.
"""

from __future__ import annotations

import pandas as pd


def decider(regle: dict, gain_hit: dict, candidat: dict) -> pd.DataFrame:
    """gain_hit : sortie de bootstrap_ecart sur hit@k (en proportion) ;
    candidat : mauvaise_juridiction (nombre), non_appuyees (taux), comportements_corrects (taux), latence_p95_s."""
    gain_pts = 100 * gain_hit["ecart"]
    ic = f"[{100 * gain_hit['bas']:+.1f} ; {100 * gain_hit['haut']:+.1f}]"
    lignes = [
        ("Taux de passage trouvé : gain ≥ "
         f"{regle['gain_hit_rate_min_points']} points" + (", IC excluant 0" if regle["ic_exclut_zero"] else ""),
         f"{gain_pts:+.1f} points {ic}",
         gain_pts >= regle["gain_hit_rate_min_points"] and (not regle["ic_exclut_zero"] or gain_hit["bas"] > 0)),
        (f"Mauvaise juridiction ≤ {regle['mauvaise_juridiction_max']}",
         str(candidat["mauvaise_juridiction"]), candidat["mauvaise_juridiction"] <= regle["mauvaise_juridiction_max"]),
        (f"Affirmations non appuyées ≤ {100 * regle['non_appuyees_max']:.0f} %",
         f"{100 * candidat['non_appuyees']:.1f} %", candidat["non_appuyees"] <= regle["non_appuyees_max"]),
        (f"Comportements corrects ≥ {100 * regle['comportements_corrects_min']:.0f} %",
         f"{100 * candidat['comportements_corrects']:.1f} %",
         candidat["comportements_corrects"] >= regle["comportements_corrects_min"]),
        (f"Latence p95 < {regle['latence_p95_max_s']} s",
         f"{candidat['latence_p95_s']:.1f} s", candidat["latence_p95_s"] < regle["latence_p95_max_s"]),
    ]
    df = pd.DataFrame(lignes, columns=["critere", "resultat", "ok"])
    df["verdict"] = df["ok"].map({True: "OK", False: "NON"})
    return df
