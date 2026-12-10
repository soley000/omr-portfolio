<a id="top"></a>

# Jeune Actif, mode d'emploi: Cited Answers on Young Workers' Rights (France and Gabon)

> A retrieval-augmented assistant that answers young workers' questions with citations from official texts, for France and Gabon.

**[Live demo](#live-demo)** · **[Results](#results)** · **[Architecture](#architecture)** · **[How it works](#how-it-works)** · **[Limitations](#limitations)** · **[Run locally](#run-locally)** · **[Data and licences](#data-and-licences)**

<p align="center">
  <img src="../../../assets/images/jeuneactif_demo_france.png" alt="Demo: answer for France with its cited Service-Public.gouv.fr sheet" width="49%">
  <img src="../../../assets/images/jeuneactif_demo_gabon.png" alt="Demo: answer for Gabon citing the Labour Code" width="49%">
</p>

| | |
|---|---|
| **Problem** | Young employees, apprentices and interns struggle to find which rule applies to them. A general chatbot answers fluently, but without sources, and can apply the rules of the wrong country. |
| **Approach** | Retrieval-augmented generation over 2,922 Service-Public.gouv.fr fact sheets and the Gabon Labour Code (34,680 passages). The search combines keywords (BM25) and meaning (multilingual embeddings, Qdrant), merged by rank fusion and always filtered by the chosen country. An LLM writes the answer with mandatory citations, or refers or refuses when the texts do not answer. Evaluation used a frozen set of 70 questions (36 dev, 34 test), with an LLM judge checked by hand (97% agreement). |
| **Key result** | On the 34 test questions, opened once, the right sheet is found in the top 5 passages for 67.9% of questions, against 50% for keyword search (+17.9 points, 95% CI [+3.6; +32.1]). Key facts are present in 74% of answers, against 52%. No answer used the other country's rules. Only 2 of the 5 criteria fixed before measuring are met, so the tool is published as a demonstrator, not as legal advice. |
| **Stack** | Python, bm25s, sentence-transformers (multilingual-e5-small), Qdrant, Gemini Flash-Lite with a Groq fallback, Pydantic, FastAPI, Streamlit, pytest, GitHub Actions |
| **Context** | Open source, public data (Licence Ouverte v2.0; Gabon Official Journal no. 139) |

## Live demo

https://jeune-actif-mode-d-emploi.streamlit.app

The app sleeps after a few hours without visits: click the wake-up button and allow about one minute.

> **A demonstrator built on public texts, not legal advice: always check the cited source.**

## Results

<details open>
<summary>Decision rule fixed on 20 November 2026, before any measurement; test set opened once on 10 December 2026</summary>

| Criterion | Threshold | Result | Met |
|---|---|---|---|
| Retrieval gain over keyword search (paired bootstrap) | +10 points, CI above 0 | +17.9 points [+3.6; +32.1] | ✅ |
| Answers using the other country's rules | 0 | 0 | ✅ |
| Claims not supported by the cited passages (LLM judge) | at most 2% | 4.7% (6 of 128) | ❌ |
| Correct behaviour (answer, refer, refuse, ask the country) | at least 90% | 76% (keyword baseline: 65%) | ❌ |
| 95th percentile latency | under 10 s | 19.2 s (median 1.9 s) | ❌ |

Other measures, keyword baseline then RAG: cites an expected sheet 39% then 57%; right sheet in the context 50% then 68%; no invented citation for either.

A reranking model was tested on the dev set and rejected: no gain (89.3% in both cases) for 13 s per question.

</details>

## Architecture

```mermaid
flowchart LR
    A["Service-Public sheets<br/>+ Gabon Labour Code"] --> B["Passages<br/>(34,680)"]
    B --> C["BM25<br/>(keywords)"]
    B --> D["Embeddings<br/>(Qdrant)"]
    C --> E["Rank fusion<br/>+ country filter"]
    D --> E
    E --> F["LLM<br/>(Gemini, Groq fallback)"]
    F --> G["Cited answer, referral<br/>or refusal (Pydantic)"]
```

## How it works

<details>
<summary>From the official texts to a cited answer</summary>

1. **Collection**: dated download of the Service-Public.gouv.fr feed (format checked from the file signature, SHA-256 fingerprint and manifest), and extraction of the Gabon Labour Code from the Official Journal.
2. **Passages**: each sheet is split along its own structure (situation, chapter, case), with a context header so that every passage can be read on its own.
3. **Search**: BM25 with French stemming, plus multilingual-e5-small embeddings stored in Qdrant, merged by reciprocal rank fusion; the country filter is applied inside both searches.
4. **Answer**: the LLM receives the five best passages and must return a validated JSON answer (Pydantic): answer with citations, referral, refusal, or a question about the country.
5. **Evaluation**: hit@5 and MRR at sheet level, key facts, behaviour, citations, an LLM judge on each claim (checked by hand on 62 claims), and a paired bootstrap for the confidence interval.
6. **Demo**: the same service is served by FastAPI (local page) and Streamlit (online), with a timeout and a fallback model.

</details>

## Key Takeaways

- Hybrid search beats keyword search on retrieval: +17.9 points of hit@5 on the test set, with a confidence interval above 0.
- A reranker that brings no gain on the dev set is not worth 13 s per question.
- A rule tuned on the dev set can backfire on the test set, which is why the test set is opened only once.
- Filtering by country inside both searches is what kept the other country's rules out of every answer.
- A decision rule fixed before measuring turns 2 of 5 criteria met into an honest result, not a hidden one.

## Limitations

<details>
<summary>Known errors, kept as they are after the test</summary>

- **Retrieval misses one question in three.** For example, "Am I entitled to Christmas leave as an apprentice?" gets a correct answer for France (five weeks of paid leave, dates set by the employer), but a referral without source for Gabon, although article 222 of the Labour Code applies.
- **Some refusals are wrong.** "Must my three-month internship be paid?" is refused as out of scope for France, while Gabon gets a correct answer citing article 120.
- **A rule tuned on the dev set backfired on the test set:** the default private-sector profile made the assistant refuse a question on meal vouchers.
- **The latency tail comes from the LLM API:** the demo waits 5 s for the main model, then switches to the fallback model.
- The answers address the reader formally ("vous") while the page uses "tu": the instructions evaluated on the test were not modified.

</details>

## Run locally

<details>
<summary>Commands</summary>

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux and macOS: source .venv/bin/activate
pip install -r requirements.txt
pip install -e . pytest httpx fastapi "uvicorn[standard]"
python -m pytest -q
```

API keys go in a `.env` file at the project root (never committed): `GEMINI_API_KEY` and `GROQ_API_KEY`. Without local data, the demo downloads the published passages and vectors on first start (release `donnees-demo-2026-12-10`, fingerprint checked).

```bash
streamlit run streamlit_app.py                     # online version
uvicorn modedemploi.api.app:app --port 8000        # FastAPI page
```

</details>

## Data and licences

- France: Service-Public.gouv.fr / DILA, practical sheets for individuals, Licence Ouverte v2.0, download of 29 October 2026.
- Gabon: Law no. 022/2021 of 19 November 2021 on the Labour Code, Official Journal of the Gabonese Republic no. 139.
- Answers are generated by an LLM from these texts and may contain errors: always check the cited source.

## Author

**Rosette-Michèle Otounga**
Data & AI Engineer · Data Engineering · Applied AI

* [LinkedIn](https://linkedin.com/in/rosette-michele)
* [Portfolio](https://github.com/soley000/omr-portfolio)

<p align="right"><a href="#top">↑ Back to top</a></p>
