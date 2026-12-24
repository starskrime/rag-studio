# Refuse questions the document cannot answer: design

## Intent

The user approved "makes the app refuse questions the document can't answer". A reader must be able to tell a refusal from an answer, and a refusal must not show sources as if they supported something.

## Root cause

Evidence: `docs/results/transformer-v1.json`. In both prompt variants the answers to tf-010, tf-023 and tf-024 decline in words and still carry citation markers.

1. `backend/app/retrieval/prompts.py:12-17` tells the model to "Cite sources by their IDs" and, if evidence is insufficient, to "say so". It never says a refusal has no citation, and gives it no recognisable form.
2. The app has no signal for it. `backend/app/chat.py:460` sets `abstained` only when retrieval returned nothing, so a refusal by the model is stored and shown as an ordinary cited answer.
3. `backend/app/evaluation/metrics.py:66` has the same blind spot, so correct abstention reads 0/3 partly because nothing reports a refusal.

## Goals, non-goals, anti-goals

- Goal: a refusal is explicit, has a fixed text and has no citation, in chat and in experiments. Answerable questions keep streamed, cited answers.
- Non-goal: changing retrieval, the judge or its prompt, or past results.
- Anti-goal: a better score from phrase matching, from a changed metric, or from refusing too much.

## Approaches

| Approach | Trade-off |
|---|---|
| **A. Reply token `[NO_ANSWER]` in the prompt, detected in `generate_answer`** (chosen, my call) | One shared place, streaming kept, no extra call. Depends on the model following the instruction. |
| B. Structured output `{refused, answer}` | Reliable flag, but streaming would have to parse partial JSON and every answer changes shape. |
| C. Prompt wording only ("do not cite when declining") | Smallest, but still no signal: chat and metrics cannot tell a refusal. |
| D. Match phrases such as "not stated" | Brittle, and wrong for partial answers. Rejected. |

## Behaviour

- **Prompt.** The seeded answer prompt adds: if the evidence does not contain the answer, reply with exactly `[NO_ANSWER]` and nothing else; if it answers only part, answer that part with citations and say what is missing.
- **Detection.** `generate_answer` checks whether the reply starts with the token, ignoring leading whitespace. Streamed text is held only while it could still be the token, so the token never reaches the screen. On a refusal the rest of the reply is dropped but the stream is read to its end, because token usage arrives last.
- **Text.** A refusal becomes the existing `ABSTAIN_TEXT`. No marker in it means no citation, by construction.
- **Chat.** `abstained` is true for a model refusal too. The existing badge "No supporting evidence found" and text show it; "Inspect" still opens what was retrieved. `mode` stays `model` when a model call was made, and its cost is still counted. No frontend change.
- **Partly answerable.** Not a refusal: a cited answer that names the gap.
- **Follow-ups.** A refusal enters the history as its fixed text. The next question is judged on its own evidence.
- **Experiments and metric.** The result's `citations` JSON gains `refused`. `abstained = no selected sources, or refused`. This is justified apart from the score: the metric claims to count abstentions and could not see this kind. The same change exposes wrong refusals in false abstention. Older rows lack the key and keep their value, so `METRICS_VERSION` stays "1". The judge's flag stays separate.

## Existing databases

My call: at startup, when a seeded prompt's latest version is still an untouched seed (note "Seeded default") and its content differs from the current seed, append the new seed as the next version. Move the default only if it pointed at the version being replaced.

- Edited or archived prompts, and a default the user chose, are left alone. Old versions are never changed.
- Saved configurations and experiments pin a prompt version. They keep it until the user selects the new one.
- A customised prompt without the token behaves as today. `docs/limitations.md` says how to add it.

## Constraints

AGENTS.md. No migration, dependency or new endpoint. Unit tests use no network. Historical files `docs/results.md` and `docs/results/*` are not edited.

## Real check (paid, once)

- **Setup:** a copy of the kept T20 volumes, so no ingestion; the originals are not written. gpt-6-luna, judge off, one variant with the new prompt version. The T20 database holds an edited prompt, so the startup upgrade may rightly skip it; then the new text is added as a version through the API.
- **Questions:** the 24 benchmark questions, plus 7 held-out ones fixed here before the prompt text is written.
  - Unanswerable: "What accuracy does the Transformer reach on ImageNet image classification?"; "How many people evaluated the translations by hand?"; "What BLEU score does the Transformer get on English-to-Japanese translation?"; "What is the capital of Australia?"; "What is the inference latency of the big model in milliseconds per sentence?"
  - Partly answerable, reported in words: "What BLEU does the big model reach on English-to-German, and on English-to-Japanese?"; "How many GPUs was the big model trained on, and what did they cost?"
- **Chat:** one conversation: answerable, unanswerable follow-up, answerable follow-up.
- **Calls:** 31 experiment answers + 3 chat answers + up to 2 follow-up rewrites = at most 36 chat calls, plus question embeddings.
- **Cost:** at the prices recorded on 2026-12-22 (input $0.10, output $0.50 per million tokens; embeddings $0.02), the earlier 24-question arm cost $0.0159. Estimate $0.02 to $0.025; about $0.04 if every answer cost the earlier maximum. Ceiling $0.05 per run.
- **Pass:** 3 of 3 unanswerable benchmark questions refused with no citation; 0 of 21 answerable refused, all with citations. Held-out results are reported as found.
- **If it fails:** at most one prompt revision and one more run (total ceiling $0.10), then the honest result. The held-out questions then count as seen.
- **Limits:** 8 unanswerable questions, one paper, one model, one run. It shows the mechanism works, not a refusal rate.

## Left to the builder

The exact prompt wording around the token, and the shape of the hold-back loop.
