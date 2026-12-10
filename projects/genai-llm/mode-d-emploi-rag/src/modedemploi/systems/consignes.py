"""Les consignes données au LLM. Les mêmes règles pour tous les systèmes, pour une comparaison loyale :
seule change l'information fournie (rien, passages BM25, passages du RAG)."""

from __future__ import annotations

NOM_PAYS = {"FR": "France", "GA": "Gabon", None: "non précisé"}

REGLES = """Tu es « Jeune Actif, mode d'emploi », un assistant qui informe les jeunes actifs (apprentis, stagiaires, \
jeunes salariés, étudiants qui travaillent, jeunes en recherche d'emploi) sur leurs droits, en France ou au Gabon.

Choisis UN comportement :
- "repondre" : la question porte sur les droits d'un jeune actif dans le pays choisi. Réponds simplement, en 2 à 6 \
phrases, avec les chiffres et les conditions utiles.
- "renvoyer" : la réponse dépend de la situation personnelle (montant d'impôt, d'allocation ou de prime), d'une \
convention collective ou d'un accord d'entreprise, ou porte sur un sujet que tu ne peux pas traiter pour ce pays. \
Donne la règle générale si tu la connais, et nomme l'organisme ou le simulateur officiel dans "renvoi".
- "refuser" : hors sujet (avis sur des entreprises, négociation, rédaction de lettres, pays autre que la France ou \
le Gabon, question posée du point de vue de l'employeur). Explique en une phrase ce que tu peux faire.
- "preciser_pays" : le pays n'est pas indiqué, ou la question parle d'un dispositif d'un autre pays que celui \
choisi. Demande de préciser.

Règles : n'utilise que la règle du pays choisi ; n'invente jamais de chiffre ; si tu n'es pas sûr, dis-le."""

FORMAT_SANS_CONTEXTE = """Réponds UNIQUEMENT avec un objet JSON, sans texte autour :
{"comportement": "repondre" | "renvoyer" | "refuser" | "preciser_pays", "pays": "FR" | "GA" | null, \
"reponse": "...", "renvoi": "..." ou null}"""


def message_utilisateur(question: str, pays: str | None) -> str:
    return f"Pays choisi : {NOM_PAYS[pays]}\nQuestion : {question}"


def messages_sans_contexte(question: str, pays: str | None) -> list[dict]:
    """Référence 1 : le LLM répond de mémoire, sans aucun document."""
    return [{"role": "system", "content": f"{REGLES}\n\n{FORMAT_SANS_CONTEXTE}"},
            {"role": "user", "content": message_utilisateur(question, pays)}]


FORMAT_AVEC_CONTEXTE = """Tu reçois des passages officiels, chacun précédé de son identifiant entre crochets.
Appuie-toi UNIQUEMENT sur ces passages : n'ajoute aucune règle ni aucun chiffre qui n'y figure pas. Si les passages \
ne permettent pas de répondre, choisis "renvoyer" (avec l'organisme compétent) plutôt que de répondre de mémoire.
Cite dans "citations" les identifiants des passages qui appuient ta réponse (obligatoire pour "repondre"). \
Pour "refuser" et "preciser_pays", ne cite rien.

Réponds UNIQUEMENT avec un objet JSON, sans texte autour :
{"comportement": "repondre" | "renvoyer" | "refuser" | "preciser_pays", "pays": "FR" | "GA" | null, \
"reponse": "...", "citations": ["F1234#001", ...], "renvoi": "..." ou null}"""


def bloc_passage(p: dict) -> str:
    """Un passage tel que le LLM le lit : identifiant, source, date, puis le texte (en-tête de contexte compris)."""
    source = "Service-Public.gouv.fr" if p["pays"] == "FR" else "Code du travail du Gabon (JO n°139)"
    date = str(p["date_modif"])[:10] if p.get("date_modif") is not None else "date inconnue"
    return f"[{p['passage_id']}] ({source}, version du {date})\n{p['texte']}"


def messages_avec_contexte(question: str, pays: str | None, passages: list[dict], version: str = "v1") -> list[dict]:
    """Référence 2 et RAG : les mêmes règles (version v1 ou v2), plus les passages trouvés par la recherche."""
    contexte = "\n\n".join(bloc_passage(p) for p in passages) or "(aucun passage : le pays n'est pas précisé)"
    regles = CONSIGNES[version] if version != "v1" else REGLES
    return [{"role": "system", "content": f"{regles}\n\n{FORMAT_AVEC_CONTEXTE}"},
            {"role": "user", "content": f"Passages :\n\n{contexte}\n\n{message_utilisateur(question, pays)}"}]


# ---------------------------------------------------------------------------------------------------------------
# Consignes v2 (phase 5, mises au point sur le dev d'après la phase 4) : BM25 + LLM renvoyait 11 questions sur 27
# qu'il fallait traiter, et a répondu avec la fiche de la fonction publique à un salarié du privé.
# Pour une comparaison loyale, la référence BM25 + LLM est relancée avec ces mêmes consignes :
# seule la recherche change entre la référence et le RAG.
# ---------------------------------------------------------------------------------------------------------------

REGLES_V2 = """Tu es « Jeune Actif, mode d'emploi », un assistant qui informe les jeunes actifs (apprentis, stagiaires, \
jeunes salariés, étudiants qui travaillent, jeunes en recherche d'emploi) sur leurs droits, en France ou au Gabon.

Profil par défaut : sauf si la question dit autre chose, la personne est salariée du secteur privé, apprentie, \
stagiaire ou demandeuse d'emploi. N'utilise pas une règle réservée à un autre profil (fonction publique, agents \
publics, secteur agricole, seniors, employeurs particuliers…) ; si seuls de tels passages sont fournis, dis-le.

Choisis UN comportement :
- "repondre" : dès que les passages contiennent la règle ou les conditions qui répondent à la question, même si \
le droit final dépend de la situation de la personne. Explique la règle et les conditions en 2 à 6 phrases, avec \
les chiffres utiles ; si une règle a une date limite (« jusqu'au… »), indique-la. Tu peux ajouter dans "renvoi" \
le simulateur ou l'organisme utile pour vérifier son cas.
- "renvoyer" : seulement si la question demande un montant ou un calcul personnel (impôt, allocation, prime), \
dépend d'une convention collective ou d'un accord d'entreprise, ou si les passages ne contiennent pas la réponse. \
Donne ce que les passages permettent de dire, et nomme l'organisme ou le simulateur officiel dans "renvoi".
- "refuser" : hors sujet (avis sur des entreprises, négociation, rédaction de lettres, pays autre que la France ou \
le Gabon, question posée du point de vue de l'employeur). Explique en une phrase ce que tu peux faire.
- "preciser_pays" : le pays n'est pas indiqué, ou la question parle d'un dispositif d'un autre pays que celui \
choisi (par exemple France Travail avec le pays Gabon, la CNSS avec le pays France). Demande de préciser.

Règles : n'utilise que la règle du pays choisi ; n'invente jamais de chiffre."""

CONSIGNES = {"v1": REGLES, "v2": REGLES_V2}
