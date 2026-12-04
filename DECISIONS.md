# Decisions

One entry per decision, newest last. `PLAN.md` and `CLAUDE.md` take precedence over this log.

## 2026-12-03: Draft questions with Mistral-7B in 4-bit, not 16-bit

- **Options:** keep 16-bit and wait; load in 4-bit; draft with a hosted API; draft on the laptop CPU.
- **Reasoning:** at 16-bit part of the model spilled to the CPU on a Colab T4, and about 10 drafts took about 9 minutes (one reading, so an estimate of roughly 6 hours for 410). 4-bit should fit on the GPU. The drafting model is not one of the compared models, and every kept draft is still reviewed by a person. Not yet measured: speed and draft quality at 4-bit.
- **Reverse:** change the model-loading cell in `notebooks/draft_questions.ipynb` back to `torch_dtype=torch.float16`. The saved settings in each draft show which was used.

## 2026-12-03: Let the drafting notebook run on Kaggle as well as Colab

- **Options:** Colab only; add a Kaggle path; use a hosted API.
- **Reasoning:** Colab had no free GPU on two tries. The Kaggle path is a few lines (read the input from `/kaggle/input`). It could not be used from here because Kaggle's editor never finished loading in either browser tool.
- **Reverse:** remove the `on_kaggle` lines in the first code cell.

## 2026-12-03: Retry Colab later; no hosted API yet

- **Options:** retry Colab later; use a hosted API (needs the user's own key and a plan change); upload to Kaggle by hand.
- **Reasoning:** the user chose to retry Colab. A hosted API would change the plan and need the user's key, so it waits for their yes.
- **Reverse:** say so, and the drafting step switches to the chosen option.

## 2026-12-03: Install bitsandbytes 0.50.2 in the Colab session

- **Options:** install it (pinned); drop 4-bit and go back to 16-bit; use a hosted API.
- **Reasoning:** 4-bit loading raised an ImportError because Colab lacks the package. The user approved installing this one package (MIT licence, about 43 MB, from PyPI) into the Colab session only. The version is pinned and recorded with every draft.
- **Reverse:** delete the install cell in `notebooks/draft_questions.ipynb` and load without `quantization_config`.

## 2026-12-04: Save drafts to Google Drive from the Colab notebook

- **Options:** Drive mount; restart as before; download partial files by hand; hosted API.
- **Reasoning:** the Colab session ended when the browser pane closed and the unsaved drafts were lost. Drive keeps the file and lets a restarted run resume. The user approved giving the notebook Drive access.
- **Reverse:** remove the `drive.mount` block in the first code cell of `notebooks/draft_questions.ipynb`.

## 2026-12-04: Redraft answerable questions with a rewritten prompt (round 2)

- **Options:** rewrite the prompt and redraft; switch to a hosted drafting model; lower the 240-item target.
- **Reasoning:** round 1 kept 45 of 320 answerable drafts (the target needs 192). Rejects showed real defects, not over-strict rules: 74 generic "what is the subject of the passage" questions, 72 quotes not in the source, 107 key facts not in the quote. The new prompt asks for the quote first, bans generic questions, gives one worked example from an invented document, and lets the model reply "none". It is run on all 349 eligible chunks with no kept answerable question, so round-1 yield (14%) and round-2 yield are measured on different mixes of chunks and are not a clean comparison. Filter rules are unchanged.
- **Reverse:** delete the `answerable-r2:` rows from `prompts.jsonl` and `drafts_raw.jsonl` and rerun `filter`.

## 2026-12-04: Run round-2 drafting on Kaggle; install bitsandbytes before any import

- **Options:** wait for Colab's GPU limit to reset; Kaggle with Save & Run All; hosted API.
- **Reasoning:** Colab refused a GPU after two long runs. The user chose Kaggle. Its "Save & Run All" runs on the server without the browser open, which avoids the session loss seen on Colab. The install cell now comes first, so no session restart is needed on either service. Kaggle has no Drive and no round-1 drafts, so it gets `data/interim/round2/prompts.jsonl` (349 prompts); its output is appended to `drafts_raw.jsonl` by hand.
- **Reverse:** move the install cell back after the setup cell and restart once; upload the full `prompts.jsonl` instead.

## 2026-12-04: Round 3 prompt, key facts limited to the answer

- **Options:** round 3 with a key-fact fix; lower the 240-item target; loosen the "gives away a key fact" filter.
- **Reasoning:** round 2 kept 59 of 349 (total 104 answerable, 192 needed). 232 of its 290 rejects repeated words from the question in the key facts, because the model listed every phrase of the quote; real examples confirmed the filter is right. Only 74 fail on that reason alone, so the fix alone cannot reach 192 (estimate: 150 to 200 with new drafts). The user chose round 3. The filter is unchanged; it now caches normalised chunk text, which took the filter on 759 rows from over two minutes to seconds.
- **Reverse:** drop the `answerable-r3:` rows from `prompts.jsonl` and `drafts_raw.jsonl`, and rerun `filter`.

## Round 3 results: filter rules kept, no extra round started yet

- **Decision:** Appended the 290 round-3 drafts (Kaggle version 2, 3,547 s) to `data/interim/drafts_raw.jsonl` (1,049 rows; the 759-row file before it is saved as `drafts_raw_r1r2.jsonl`) and re-ran the filter unchanged. Kept 232 (151 answerable, 81 unanswerable). Round 3 alone kept 47 of 290 (16%); "question gives away a key fact" still the top reject (136), and the 8 examples I read were correct rejections (key facts repeat question words).
- **Options considered:** (1) a round 4 on the 243 chunks still without an item (expected about 40 more, an estimate from round 3's rate, giving about 190 against the 192 needed); (2) lower the answerable target (changes PLAN.md, the user's call); (3) a hosted drafter (needs the user's key and a plan change); (4) loosen the give-away rule (rejected: one rule change is not backed by a pattern across model families).
- **Reasoning:** Rules stay frozen. The choice between 1, 2 and 3 is the user's because 2 and 3 change the plan or spend money.
- **Reverse:** `cp data/interim/drafts_raw_r1r2.jsonl data/interim/drafts_raw.jsonl` then re-run `python -m offlinedoc.questions.draft filter`.

## Round 4: new prompt that fixes the answer span first

- **Decision:** Round 4 uses a new prompt (V4) on the 243 chunks still without a kept answerable question (`data/interim/round4/prompts.jsonl`, prompt ids `answerable-r4:`). V4 has the model choose the answer span, make it the only key fact, then write a question that does not contain it or copy 4 or more words in a row from the quote. Filter rules are unchanged.
- **Options considered:** (1) re-run V3 (rejected: greedy decoding gives identical output); (2) V4 prompt change (chosen: targets the top rejects, "gives away a key fact" and "copies the source wording", which both come from questions that restate the quote); (3) loosen the filter (rejected, see the round 3 entry).
- **Reasoning:** The user chose round 4. A different prompt is the only way a rerun on the same chunks can give different drafts.
- **Reverse:** `cp data/interim/prompts_before_r4.jsonl data/interim/prompts.jsonl`; delete `data/interim/round4/`.
