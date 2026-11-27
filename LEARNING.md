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
- **Ingest.** The download script only lists files unless given `--yes`, and records the file's SHA-256 fingerprint, so a silently replaced file is caught.
- **Splitting by article.** The first version guessed where sections began from short capitalised lines. Real legal text has numbered articles, so the parser now follows the numbers and insists they run from 1 to 299 with no gaps. If a heading is missed, ingest stops instead of quietly gluing two articles together. A wrapped line such as "(2) of this article" is the kind of thing that fools simpler patterns.
- **What is left out.** The cover, editor's note, contents lists, promulgation law and endnotes are not the Constitution. Chapter titles and subheadings are removed from article text, and the brackets marking 1996 changes are removed but remembered.
- **Reading the real file mattered.** Made-up test text did not predict subheadings that wrap or end in a full stop, and the copy itself has mistakes (two wrong headings, one article cut off mid-sentence). Passing counts show every article was found, not that every word is right.
- **Checking against a second copy.** A government website's copy turned out to be the older text: dual citizenship was still banned in it. An official-looking address does not tell you which version you have, so the check is to look for wording that a known amendment changed. The comparison also showed that two wrong headings in our copy sit over correct text. Where both copies share a fault, comparing them cannot fix it. We kept the first copy, corrected the two headings and draft no question from the cut-off article.
- **Chunks.** 444 chunks from 349 sections, median about 143 estimated tokens. Many articles are very short, so drafting now accepts chunks from 40 tokens (it was 120, which would have left too few).
- **Questions.** A model that is not being tested drafts them, automatic checks drop weak drafts (for example, a quote that is not really in the source, or a question that names an article number, which would turn retrieval into number matching), and a person reviews the rest.
- **Fitting the drafting model.** The first run loaded the model at 16 bits per number. Colab warned that part of it did not fit on the GPU, and about 10 prompts finished in about 9 minutes, which pointed to roughly 6 hours for 410 (an estimate from one reading). The session disconnected and that output was lost. The notebook now loads it in 4-bit, which stores the weights in about a quarter of the space, possibly at some cost in draft quality. This is only the drafting tool, not a model being compared, and every kept draft is still reviewed.
- **Why split by section.** If dev and test questions came from the same article, tuning on dev would quietly teach the system the test.
- **A risk with one document.** A drafted "unanswerable" question may be answered by some other article. The review tool shows the closest passages, but word overlap can miss one, so the reviewer needs to search before accepting.

Concept to read: how to build a question set with unanswerable items. Reading: Rajpurkar et al., "Know What You Don't Know: Unanswerable Questions for SQuAD" (2018).

How to check: `pytest`, then the pipeline commands in the README and `results/data_report.md`. The pipeline has run on the real file. The drafting notebook has not completed a run, so no questions exist yet and the automatic filters have not seen real model output.
