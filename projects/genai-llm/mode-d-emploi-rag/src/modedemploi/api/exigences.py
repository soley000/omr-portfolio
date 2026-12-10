"""Écrit requirements.txt pour Streamlit Cloud avec les versions exactes du venv local
(mêmes versions = même moteur que celui évalué). PyTorch en version CPU : sans GPU en ligne, et 10 fois plus léger.

Lancer :  python -m modedemploi.api.exigences
"""

from __future__ import annotations

import sys
from importlib.metadata import version

from modedemploi.config import PROJECT_ROOT

PAQUETS = ["torch", "sentence-transformers", "transformers", "tokenizers", "bm25s", "PyStemmer", "qdrant-client",
           "numpy", "pandas", "pyarrow", "pydantic", "PyYAML", "python-dotenv", "openai", "streamlit"]


def main() -> None:
    lignes = ["# Démo Streamlit Cloud : versions du venv local (écrit par python -m modedemploi.api.exigences)",
              "--extra-index-url https://download.pytorch.org/whl/cpu"]
    for p in PAQUETS:
        lignes.append(f"{p}=={version(p).split('+')[0]}")    # « 2.6.0+cpu » → « 2.6.0 »
    (PROJECT_ROOT / "requirements.txt").write_text("\n".join(lignes) + "\n", encoding="utf-8")
    print("\n".join(lignes[2:]))
    print(f"requirements.txt écrit ({len(PAQUETS)} paquets). Python local : {sys.version.split()[0]}")


if __name__ == "__main__":
    main()
