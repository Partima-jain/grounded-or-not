# Grounded Support Copilot

A support team's AI assistant answers customers from a help document. Sometimes it adds things the document never says.

This project is a complete grounded RAG pipeline. A recruiter can open the live page, load one sample help doc, and use either the chat bot or the voice bot. Each turn:

- retrieves passages
- generates an answer from those passages
- cites the sources
- checks every sentence: supported, partial, unsupported, or contradicted
- refuses when retrieval is weak
- shows an eval panel with hit-rate, unsupported-claim rate, and p50 latency

Live demo: [https://partima-jain.github.io/grounded-or-not/](https://partima-jain.github.io/grounded-or-not/)

The public page runs in the browser, so it stays up at $0 with no API key. The FastAPI service is the backend version of the same flow.

## The problem

RAG demos often stop at "the model answered." This one asks a harder question: did the answer stay inside the source document?

`grounded-or-not` started as a claim checker. The copilot adds retrieval, citations, refusal, and a measured eval set.

## How it works

```
question or voice transcript
  -> BM25 retrieve over help-doc sections in SQLite
  -> refuse if the top passage is weak
  -> generate a cited answer from the retrieved passages
  -> check each answer sentence against the full document
  -> chat reply, or spoken reply in voice mode
```

Two generate modes:

- **Grounded generate, default.** The $0 generator writes a short support reply from retrieved evidence, including yes/no answers. This is what the public demo and the published eval use.
- **Gemini Flash-Lite, optional.** If `GEMINI_API_KEY` is set, the API asks `gemini-3.1-flash-lite` to generate only from the retrieved passages. A 429 or empty key falls back to grounded generate.

The chat bot keeps turn history, so a follow-up like "What about weekends?" can reuse the previous question. The voice bot uses the browser microphone and speech synthesis. No Twilio number is required.

The groundedness checker is deterministic. It looks at stemmed terms, numbers, and yes/no polarity. Details are in `grounded_or_not/checker.py`.

## Run it locally

Python 3.9+ works. The original checker still needs no third-party packages.

```bash
./run.sh
```

That runs the tests, the old claim-checker examples, and the 20-question eval.

API + UI:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn server.app:app --reload --port 8000
```

Then open [http://127.0.0.1:8000](http://127.0.0.1:8000). Health check: [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health).

Optional model key:

```bash
cp .env.example .env
# put a free Gemini key in GEMINI_API_KEY, then export it before starting uvicorn
```

## Eval

The 20 questions live in `eval/questions.json`. Sixteen are answerable. Four should be refused: student discount, CEO name, free overnight shipping, Chicago store.

Published numbers from the grounded-generate pipeline:

| Metric | Value |
| --- | --- |
| Questions | 20 |
| Retrieval hit-rate | 100% (16/16 answerable questions had the gold section in the top 3) |
| Decision accuracy | 100% (answered or refused correctly) |
| Unsupported-claim rate | 0% (0/19 answer sentences) |
| p50 latency | 1 ms locally |

These numbers are from `python3 eval/run_eval.py` on the grounded-generate path. They are not a Gemini faithfulness score. The generator stays close to source wording, so a lexical checker should rarely flag it. The useful failure cases are paraphrase, weak retrieval, and any future Gemini drift.

The live site does not rerun this eval, so a public demo cannot burn a free-model quota.

## Deploy

The current public URL is GitHub Pages. It does not need Render.

If you later host the API on Render's free tier:

1. Create a free Render web service from this repo, or use `render.yaml`.
2. Set `GEMINI_API_KEY` only if you want model answers.
3. Point the UI at that API with `window.COPILOT_API = "https://your-service.onrender.com"`.
4. Expect the first visit to take about a minute. Render free services sleep after 15 minutes.

The API rate-limits by IP, caches answers, and serves only the sample help doc.

## Where it gets it wrong

- **Paraphrase.** "You have two weeks to send it back" can miss a 14-day refund rule.
- **Query wording.** "Card" needed a small expansion, or refund timing lost to gift cards.
- **Lexical groundedness.** A sentence can look supported because its words appear in the doc, even if the doc never joined those facts.
- **Grounded generate stays close to the source.** It is safer than a free-form model, but the replies still sound like policy language.
- **Refusal is score-based.** A weakly related passage can still sneak through if it shares one rare word.

## What I would change with more time

I would judge each answer sentence against the retrieved passage only, then add a small Gemini eval so the unsupported-claim rate measures model drift instead of extractive copying.

## Layout

```
grounded_or_not/     claim checker
copilot/             retrieve, generate, cite, refuse
server/              FastAPI app
data/                sample help doc
eval/                20 questions, demo cache, published results
docs/                public browser demo
```
