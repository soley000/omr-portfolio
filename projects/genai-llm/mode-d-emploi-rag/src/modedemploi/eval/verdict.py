"""Le verdict final : la règle de décision de la phase 2, appliquée au jeu de test ouvert une fois.

Cinq critères, fixés le 20/11 avant toute mesure (config.yaml, evaluation.regle_decision) :
1. taux de passage trouvé @5 : au moins +10 points sur la référence, ET intervalle de confiance qui exclut 0 ;
2. mauvaise juridiction : 0 ;
3. affirmations non appuyées (LLM juge) : au plus 2 % ;
4. comportements corrects : au moins 90 % ;
5. latence p95 : moins de 10 s.

L'intervalle de confiance du gain vient d'un bootstrap APPARIÉ : on retire au hasard des questions (avec remise),
on garde pour chacune le résultat des deux systèmes, et on recalcule l'écart 2 000 fois. Si 95 % de ces écarts
sont au-dessus de 0, le gain n'est pas un coup de chance lié au choix des questions.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def bootstrap_apparie(candidat: list[float], reference: list[float], n: int = 2000, seed: int = 42,
                      niveau: float = 0.95) -> tuple[float, float, float]:
    """Écart moyen candidat - référence (mêmes questions, même ordre) et son intervalle de confiance."""
    c, r = np.asarray(candidat, dtype=float), np.asarray(reference, dtype=float)
    if c.shape != r.shape or c.size == 0:
        raise ValueError("Les deux séries doivent porter sur les mêmes questions, dans le même ordre.")
    ecart = c - r
    rng = np.random.default_rng(seed)
    tirages = rng.integers(0, ecart.size, size=(n, ecart.size))
    moyennes = ecart[tirages].mean(axis=1)
    alpha = (1 - niveau) / 2
    return float(ecart.mean()), float(np.quantile(moyennes, alpha)), float(np.quantile(moyennes, 1 - alpha))


def verdict(regle: dict, gain: tuple[float, float, float], mauvaise_juridiction: int, non_appuyees: float,
            comportements: float, latence_p95: float) -> pd.DataFrame:
    """Une ligne par critère : seuil, valeur mesurée, atteint ou non. `gain` vient de bootstrap_apparie (en proportion)."""
    g, bas, haut = gain
    gain_ok = g * 100 >= regle["gain_hit_rate_min_points"] and (bas > 0 or not regle["ic_exclut_zero"])
    lignes = [
        ("Passage trouvé @5 : gain sur la référence",
         f"≥ +{regle['gain_hit_rate_min_points']} points, IC 95 % > 0",
         f"{g * 100:+.1f} points [IC {bas * 100:+.1f} ; {haut * 100:+.1f}]", gain_ok),
        ("Mauvaise juridiction", f"≤ {regle['mauvaise_juridiction_max']}", f"{mauvaise_juridiction}",
         mauvaise_juridiction <= regle["mauvaise_juridiction_max"]),
        ("Affirmations non appuyées (juge)", f"≤ {regle['non_appuyees_max']:.0%}", f"{non_appuyees:.1%}",
         non_appuyees <= regle["non_appuyees_max"]),
        ("Comportements corrects", f"≥ {regle['comportements_corrects_min']:.0%}", f"{comportements:.0%}",
         comportements >= regle["comportements_corrects_min"]),
        ("Latence p95", f"< {regle['latence_p95_max_s']} s", f"{latence_p95:.1f} s",
         latence_p95 < regle["latence_p95_max_s"]),
    ]
    df = pd.DataFrame(lignes, columns=["critère", "seuil", "mesure", "atteint"])
    df["atteint"] = df["atteint"].map({True: "✅", False: "❌"})
    return df
