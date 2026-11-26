# LEARNING.md

Plain-English notes on what was built and why it matters.

## Step 1: Kickoff & plan

- **What the assistant does.** It cannot memorise a handbook, so it looks things up: it finds the few passages closest to your question and asks a small model to answer from those. This is retrieval-augmented generation (RAG). Reading: Lewis et al., "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks" (2020).
- **What quantization is.** A model is billions of numbers. Storing each in about 4 or 8 bits instead of 16 makes the file much smaller, usually at some cost in quality. Names like Q4_0, Q4_K_M and Q8_0 are different ways of doing this. Measuring the trade-off is the point of the comparison. Reading: the llama.cpp `quantize` README.
- **Why one runtime on both devices.** If the laptop and phone use the same engine and the same model files, a difference in results is mostly about the device.
- **Why score retrieval and answers separately.** A wrong answer can mean the right passage was never found, or the model misread it. The fixes differ.
- **Why check the scorer against real answers.** "£1,000", "1000 pounds" and "one thousand" mean the same thing, and models write all three. A scorer tested only on made-up examples can quietly mark correct answers wrong, and can do so more for one model than another.

## Step 2: Repo setup

- **Layout.** One package, `offlinedoc/`, with a folder for each stage in PLAN.md (ingest, index, retrieval, llm, rag, questions, scoring, bench). Most are empty until later steps. `shared/` is for files Python and Kotlin both read, so the two apps cannot drift apart unnoticed.
- **`config.py`** keeps the starting settings (seed 42, temperature 0, 300-token chunks, top 4 passages) in one place and reads only `OFFLINEDOC_*` variables. The chunk and retrieval numbers are first guesses, to be tuned on dev questions only.
- **`meta.py`** saves each run under its own ID with the git commit, and marks whether there were uncommitted changes. Without that mark, a result can point to code that did not produce it.
- **`doctor`** says what is missing on a machine. It always exits successfully, so a "missing" line is information, not a test failure.
- **Keeping secrets and large files out.** git ignores `.env`, signing keys (needed later for the APK), PDFs and model files. A gitleaks hook is configured to catch key-like text once `pre-commit install` is run.
- **Docker.** The container has no network at run time and a read-only filesystem, which is one way to show the laptop pipeline does not depend on the internet. It does not include llama.cpp yet.
- **CI** runs lint and tests, then builds the image and checks that `sqlite-vec` installed in it. It runs only after the repo is on GitHub.

Concept to read: reproducible research records. Reading: Sandve et al., "Ten Simple Rules for Reproducible Computational Research" (2013).

How to check: `ruff check .`, `ruff format --check .` and `pytest` (12 tests) pass on Windows. The first CI run (commit 7ba97b6) also passed on Linux: a fresh install of the requirements, lint, tests, the Docker build, and the container check with no network. Not yet run: a fresh install on Windows, a local Docker build and the pre-commit hooks. `sqlite-vec` is not installed on the development laptop yet.

## Step 3: Data pipeline (in progress)

- **Corpus.** The assistant now covers one document, the 1992 Constitution of Ghana as amended to 1996. A single legal text is a clear, useful demo, but results on it say little about other kinds of document.
- **Ingest.** The download script only lists files unless given `--yes`, and records each file's SHA-256 fingerprint, so a silently replaced file is caught. Text is cleaned (page headers, words split across lines), pages that are mostly tables or contents lists are marked, and the rest is cut into chunks that never cross a section.
- **Questions.** A model that is not being tested drafts them, automatic checks drop weak drafts (for example, a quote that is not really in the source), and a person reviews the rest.
- **Why split by section.** If dev and test questions came from the same passage, tuning on dev would quietly teach the system the test.

How to check: `pytest`. So far everything has run only on made-up text.
