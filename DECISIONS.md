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
