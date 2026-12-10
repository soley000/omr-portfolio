"""Vérification du branchement LLM, sans jamais afficher une clé.

    python -m modedemploi.llm.check                 # modèles déclarés dans configs/llm.yaml, clé présente ou non
    python -m modedemploi.llm.check --appel NOM     # un tout petit appel réel (hors cache) : latence et jetons
"""

from __future__ import annotations

import argparse
import os

from dotenv import load_dotenv

from modedemploi.config import PROJECT_ROOT
from modedemploi.llm.client import LLM_CONFIG_PATH, LLMClient, load_llm_config


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--appel", metavar="NOM", help="nom d'un modèle de llm.yaml à appeler une fois")
    args = p.parse_args()

    if not LLM_CONFIG_PATH.exists():
        raise SystemExit(f"Fichier absent : {LLM_CONFIG_PATH} (copier celui de ChargeDesk)")
    cfg = load_llm_config()
    load_dotenv(PROJECT_ROOT / cfg.get("env_file", ".env"))
    print(f"Fichier .env présent : {(PROJECT_ROOT / cfg.get('env_file', '.env')).exists()}")
    for nom, spec in cfg["models"].items():
        prov = cfg["providers"][spec["provider"]]
        cle = "oui" if os.environ.get(prov["key_env"]) else "NON"
        print(f"- {nom:20} fournisseur={spec['provider']:8} modèle={spec['model']:35} "
              f"rpm={spec['rpm']} tpm={spec['tpm']} clé={cle}")

    if args.appel:
        client = LLMClient.from_config(args.appel, cfg, use_cache=False)
        r = client.chat([{"role": "user", "content": "Réponds seulement : OK"}])
        print(f"\nAppel {args.appel} : réponse={r.content!r} latence={r.latency_s} s "
              f"jetons={r.prompt_tokens}+{r.completion_tokens}")


if __name__ == "__main__":
    main()
