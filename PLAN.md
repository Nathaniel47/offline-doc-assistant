# PLAN.md: Offline Document Assistant on a Small LLM

A question-and-answer assistant over the 1992 Constitution of Ghana that runs with no network at all, on a Windows laptop and an Android phone: a quantized 1-3B-class model, local retrieval, cited answers, and a benchmark of model, quantization and device.
Budget: 7 weeks of evenings and weekends, free compute (Colab/Kaggle), free hosting.

## Scope

| Area | Decision |
|---|---|
| Corpus | **The 1992 Constitution of the Republic of Ghana, as amended to 1996** (the owner's choice, 2026-11-26). It replaces the earlier list of handbooks and service guides. The pipeline still accepts any manifest of documents. |
| Pipeline | **Plain Python.** Ingest, chunk, embed, retrieve, prompt, answer, score. No LangChain or LlamaIndex: every retrieved chunk and prompt must be visible and logged, and the Kotlin app has to repeat the same steps. |
| Runtime | **llama.cpp with GGUF on both devices.** Laptop: the prebuilt `llama-server` binary, called over localhost with the standard library (no compiling). Android: llama.cpp built with the NDK behind a small Kotlin interface. **MLC LLM and ExecuTorch are dropped** (see Simplifications). |
| Generation models | Four candidates, all Apache-2.0 and ungated: Qwen3.5-0.8B, Granite-4.0-1B, SmolLM2-1.7B-Instruct, Qwen3.5-2B (table in section 6). Qwen3.5-0.8B is below the 1-3B target and is included as the low-memory option. |
| Quantization | Q4_K_M for all four. Q4_0 and Q8_0 added for the two best. Eight configurations instead of a full 4x4 grid. |
| Embeddings | **bge-small-en-v1.5** (MIT, 384 dimensions) as a GGUF run by llama.cpp on **both** devices, so query and index vectors come from the same code. `sentence-transformers` is used only on the laptop, as a reference to check that conversion. |
| Vector store | One SQLite file built on the laptop and copied to the phone: chunks, metadata and float32 vectors in ordinary tables. The laptop searches it with `sqlite-vec` distance functions. The phone computes cosine similarity in Kotlin over the same rows (a few thousand chunks). A parity test requires the same top-k. Loading `sqlite-vec` on Android is optional, not a dependency. |
| Answers | Answer only from the retrieved chunks, cite document and page, and say "not in these documents" otherwise. Single turn, English only, no chat history. |
| Question set | **240 items** (the brief asks for 200+), about 20% unanswerable from the corpus, split by document section into 60 dev and 180 test. |
| Scoring | **Automatic key-fact matching, no LLM judge as the headline number**, checked against hand labels on real model output (section 3). |
| Where quality is measured | The full question set runs on **Colab/Kaggle** (same GGUF files, same llama.cpp release, recorded). Speed and memory are measured **only on the laptop and the phone**. A 30-item parity subset runs on both devices to check that answer quality carries over. |
| Android app | Kotlin + Jetpack Compose, one screen: question, answer, cited chunks, timing. **No `INTERNET` permission in the manifest**, so offline operation can be checked from the APK itself. Models and index are not bundled; they are pushed with adb or picked with the file picker. |
| Secrets | The assistant needs none. Optional values come only from `OFFLINEDOC_*` environment variables; `.env` is git-ignored and `.env.example` has names with empty values. |
| Out of scope | Fine-tuning, OCR of scanned PDFs, tables and figures as structured data, GPU/NPU acceleration on the phone, iOS, Play Store release, advice use (the app is a demo, not legal advice). |

Environment variables: `OFFLINEDOC_DATA_DIR`, `OFFLINEDOC_MODELS_DIR`, `OFFLINEDOC_LLAMA_SERVER` (path to the binary), and, only if a hosted API is chosen to draft questions, `OFFLINEDOC_GEN_API_KEY`. All candidate models are ungated, so no Hugging Face token is needed.

## 1. Architecture

```mermaid
flowchart TB
  subgraph BUILD[Build time: laptop, network used once for downloads]
    PDF[Public PDFs<br/>manifest: URL, SHA-256, licence] --> EX[Extract and clean<br/>text per page]
    EX --> CH[Chunker<br/>by article, ~300 tokens]
    CH --> EMB1[Embedder<br/>bge-small GGUF]
    EMB1 --> DB[(index.sqlite<br/>chunks, pages, vectors)]
  end

  subgraph LAPTOP[Laptop runtime: offline]
    Q1[CLI question] --> RET1[Retriever<br/>sqlite-vec top-k]
    DB --> RET1
    RET1 --> PR1[Prompt builder] --> GEN1[llama-server<br/>GGUF model] --> A1[Answer + citations]
  end

  subgraph PHONE[Android app: offline, no INTERNET permission]
    Q2[Compose UI] --> RET2[Retriever<br/>cosine in Kotlin]
    DB -. copied once .-> RET2
    RET2 --> PR2[Prompt builder] --> GEN2[llama.cpp via JNI<br/>same GGUF files] --> A2[Answer + citations]
  end

  QS[Question set<br/>240 items, dev/test] --> EVAL[Eval runner<br/>Colab/Kaggle]
  DB --> EVAL
  EVAL --> SC[Scorer<br/>key facts, refusal, retrieval]
  LAB[Hand labels on real outputs] --> SC
  SC --> RES[results/ tables, charts, run_meta.json]
  GEN1 --> BENCH[Benchmarks<br/>latency, memory]
  GEN2 --> BENCH
  BENCH --> RES
```

- **Ingest** (`offlinedoc/ingest/`): downloads the files listed in `data/manifest.json` (only after the user approves them), checks each SHA-256, extracts text page by page, removes repeated headers, footers and hyphenation breaks. PDFs are not committed.
- **Chunker** (`offlinedoc/ingest/articles.py`, `chunk.py`): splits the text into the preamble, articles, transitional-provision sections and oaths, then cuts long ones at clause boundaries to about 300 tokens with a small overlap. A chunk never crosses an article, and keeps its article heading, chapter and page for citations. The size leaves room under the embedder's 512-token limit.
- **Index** (`offlinedoc/index/`): embeds the chunks, writes `index.sqlite` plus a meta table (embedder file hash, dimensions, chunker settings, git commit). Both runtimes refuse an index whose embedder hash differs from theirs.
- **Retriever** (`offlinedoc/retrieval/`): dense top-k, plus a BM25 keyword retriever as the baseline.
- **LLM client** (`offlinedoc/llm/`): starts or connects to `llama-server` on localhost, fixed seed, temperature 0, thinking mode off, records timings. A fake backend keeps tests and CI free of model files.
- **RAG** (`offlinedoc/rag/`): one prompt template stored as a data file that both Python and Kotlin read; context budget, citation parsing, refusal phrase.
- **Question set** (`offlinedoc/questions/`): drafting, automatic filters, review tool, split.
- **Scorer** (`offlinedoc/scoring/`): number and text normalisation, key-fact matching, refusal and citation checks, agreement with hand labels.
- **Benchmarks** (`offlinedoc/bench/`): fixed prompt set, warm-up, repeats, laptop timing and memory; imports the CSV the Android app exports.
- **Android** (`android/`): UI, Kotlin retriever and prompt builder, native llama.cpp wrapper, benchmark screen.

## 2. Android toolchain on this laptop

Checked on 2026-11-26: Windows 11 Pro, Dell Latitude 7480, Intel i5-7300U (2 cores, 4 threads, AVX2, no AVX-512), 15.9 GB RAM (only 1.1 GB free at the moment of checking), Intel HD 620, 51 GB free on C:.

| Piece | Found | Needed |
|---|---|---|
| Android Studio | Installed | Confirm it syncs the llama.cpp sample project (not yet tried) |
| SDK platforms, build-tools | Platforms up to 36.1, build-tools up to 36.0.0 | The sample's library module uses `compileSdk 36`: present |
| NDK | 28.2.13676358 | The sample pins **29.0.13113456**: download, 822 MB |
| CMake | 3.22.1 | The sample pins **3.31.6**: download, 20 MB |
| JDK | Studio's bundled JDK 21; system Java 23; `JAVA_HOME` unset | The sample targets Java 17 bytecode; build with Studio's JDK |
| `ANDROID_HOME` | Unset (SDK is at `%LOCALAPPDATA%\Android\Sdk`) | Set it, or use `local.properties` |
| adb | The one on PATH ships with scrcpy | Use the SDK's `platform-tools\adb.exe` so versions do not clash |
| Gradle | Not on PATH | The project's Gradle wrapper downloads it and the Android plugins (size not measured) |
| Emulator images | None | Not planned: use the real phone. An emulator on 2 cores would say nothing about phone speed. |
| Phone | `adb devices` lists none | **Ask: model, RAM, Android version, free storage, and whether USB debugging can be enabled** |

The upstream sample [`examples/llama.android`](https://github.com/ggml-org/llama.cpp/tree/master/examples/llama.android) sets `minSdk 33` (Android 13) and builds for `arm64-v8a` and `x86_64`. An older phone means lowering `minSdk` or writing our own JNI wrapper; upstream's command-line cross-compile example targets `android-28`. The sample's public interface is small, and it is not yet checked whether it exposes what we need (embeddings, a second loaded model, seed and temperature, token timings). Expect to write a thin JNI layer of our own.

Rough memory guide, **an estimate to be replaced by measurement**: model file, plus a few hundred MB for context, embedder and app. A 1.4 GB model wants about 2 GB free, so 6 GB of phone RAM or more should be comfortable and 4 GB may limit the app to the 0.8B and 1B models.

## 3. Question set and answer scoring

**Item format** (`data/questions/*.jsonl`): `id`, `split`, `type` (single fact, short list, yes/no with condition, unanswerable), `question`, `reference_answer`, `key_facts` (groups that must all appear, each with accepted variants), `evidence` (document, page, verbatim quote).

**Building it**
1. Sample chunks across documents and sections with a fixed seed.
2. A larger model drafts question, answer, key facts and evidence quote. It should not come from a candidate's model family, to avoid favouring that family. In use: Mistral-7B-Instruct-v0.3, loaded in 4-bit (bitsandbytes nf4) on a Colab T4; at 16-bit it did not fit the GPU and drafting was too slow. The settings are saved with every draft.
3. Automatic filters: the quote appears verbatim in the source; the key facts appear in the quote; no "according to this passage" wording; near-duplicates removed.
4. A person reviews **every** kept item (about 2 minutes each, roughly 8 hours for 240). Unanswerable items are checked by searching the whole corpus.
5. Split by section, so dev and test never share evidence.

**Metrics**
- **Answer correctness (headline):** every key-fact group matches after normalisation (case, punctuation, currency symbols, thousands separators, number words, percentages, dates, units). An answer with an extra conflicting number is flagged for review.
- **Unanswerable handling:** refusal rate on unanswerable items and **false-refusal rate** on answerable ones, always reported together.
- **Retrieval, scored separately from generation:** evidence hit@k and MRR, matched on the evidence quote so that a change of chunking does not invalidate labels.
- **Grounding diagnostics:** share of answers citing the evidence chunk, and share containing a number that appears in neither the retrieved text nor the question.
- **Secondary only:** token F1 and embedding similarity to the reference.
- **Baselines:** closed book (no retrieval), BM25 retrieval, and a no-LLM extractive baseline (return the best sentence of the top chunk).
- **Uncertainty:** bootstrap 95% intervals over items and paired comparisons between configurations. With 180 test items an interval is about ±7 points, so smaller gaps are reported as ties. Temperature 0 gives one answer per item; a prompt-order or paraphrase check, not extra seeds, shows how stable it is.

**Checking the scorer on real output, early**
- Week 3: as soon as one real model answers, read at least 30 dev answers next to the scorer's verdicts, from **at least two model families** and all question types.
- Week 4: hand-label about 150 dev answers drawn from all four models, then report scorer precision, recall and Cohen's kappa. Target: at least 90% agreement overall, with no model much worse than the rest. Fix the scorer on dev only, then **freeze it before any test run**.
- Week 6: hand-label a random 60 test answers blind to the model and report agreement again, without changing the scorer.
- A fault found on one example is checked across all saved outputs before any rule changes.

**Benchmarks per device:** model load time, query embedding and retrieval time, time to first token, prompt and generation tokens per second, end-to-end time, peak memory (Windows working set; Android PSS), file size on disk, and on the phone thermal status and battery change over a long run. A fixed set of 20 prompts, warm-up discarded, 5 repeats, median and spread, cold and warm start reported apart, with thread count, context size, power state and background load recorded. Memory-mapped model files make memory figures easy to misread, so the measurement method is written next to every number.

**Compute estimate (unmeasured guess):** on this 2-core CPU one question with about 1,500 prompt tokens might take around a minute, so 180 items across 8 configurations would be about a day of continuous running. That is why quality runs go to Colab/Kaggle. Measured in week 3.

## 4. Repo structure

```
offline-doc-assistant/
├── offlinedoc/
│   ├── ingest/       # download.py, extract.py, clean.py, articles.py, chunk.py
│   ├── index/        # embed.py, build.py, schema.py
│   ├── retrieval/    # dense.py, bm25.py
│   ├── llm/          # server.py, client.py, fake.py
│   ├── rag/          # prompt.py, answer.py
│   ├── questions/    # draft.py, filters.py, review.py, split.py
│   ├── scoring/      # normalise.py, match.py, retrieval.py, agreement.py
│   ├── bench/        # prompts.py, laptop.py, import_android.py, report.py
│   ├── meta.py       # run_meta.json: model IDs, quantization, settings, git commit
│   ├── config.py
│   └── cli.py        # python -m offlinedoc.cli ask "..."
├── android/          # Gradle project: app/ (Compose UI, retriever), llm/ (JNI + CMake)
├── shared/           # prompt template and parity test vectors used by Python and Kotlin
├── data/             # manifest.json, licence notes, questions/ (raw PDFs git-ignored)
├── models/           # git-ignored; models.json (repo, revision, file, SHA-256) lives in data/
├── notebooks/        # Colab/Kaggle eval runner (thin wrapper over the package)
├── demo/             # small web demo (Step 7)
├── results/          # tables, charts, run_meta.json, sample answers
├── docs/             # write-up
├── tests/
├── Dockerfile, docker-compose.yml, pyproject.toml, requirements*.txt
├── .pre-commit-config.yaml, .github/workflows/tests.yml
├── .env.example      # OFFLINEDOC_DATA_DIR=  OFFLINEDOC_MODELS_DIR=  OFFLINEDOC_LLAMA_SERVER=
└── README.md, PLAN.md, CLAUDE.md, BUILD_STEPS.md, LEARNING.md, DEPLOY.md, PORTFOLIO.md
```

## 5. Week-by-week

The Android spike comes first because it is the least certain part.

| Week | Goal | Done when |
|---|---|---|
| 1 | Setup (Step 2) and **Android spike** | Repo, CI, gitleaks, `.env.example`. Phone details known. NDK and CMake installed. The sample app, or a command-line llama.cpp build, generates text on the real phone with a 0.8-1B model in airplane mode, with a first speed and memory reading. The same model file also runs under `llama-server` on the laptop. |
| 2 | Data (Step 3) | Constitution copy checked and frozen with its reuse basis recorded, ingest and chunker, data report. Question drafting and filters working; review started. |
| 3 | Core feature (Step 4) | Index, retriever, cited answers from the CLI. Scorer v1. **First scorer check on real output** from two model families. Laptop time per question measured. |
| 4 | Model comparison (Step 5, part 1) | All four models at Q4_K_M on dev, 240 items reviewed, ~150 hand labels, scorer agreement reported and scorer frozen, two finalists chosen and extra quantizations added. |
| 5 | Benchmarks and Android app (Step 5, parts 2-3) | Laptop benchmarks. App with retrieval, answers, citations and benchmark export; Python/Kotlin parity tests pass; signed APK. |
| 6 | Evaluation (Step 6) | Frozen test run, baselines, phone benchmarks, parity subset, tables and charts, limitations. |
| 7 | Ship (Steps 7-8) | Web demo, demo video recorded in airplane mode, README, write-up, portfolio card. No new features. |

Cut order if time runs short: web demo extras, `sqlite-vec` on Android, the third quantization, then the fourth model. The phone benchmarks, the test split and the scorer check are not cut.

Step 7 note: the product is offline, so a hosted demo can only show the pipeline on a server with the smallest model. Free-tier hosting terms and speed are checked in week 6, before one is chosen.

## 6. Licences and downloads

Nothing has been downloaded. **Each download needs the user's yes first.** Licence tags and sizes below were read from the Hugging Face API, GitHub and Google's SDK index on 2026-11-26 (MB = 10^6 bytes). Full licence texts and model cards are still to be read in Step 3, and the exact file revision and SHA-256 go into `data/models.json`.

**Models**

| Model | Licence tag | GGUF source | Q4_0 | Q4_K_M | Q8_0 |
|---|---|---|---|---|---|
| Qwen3.5-0.8B | Apache-2.0 | `bartowski/Qwen_Qwen3.5-0.8B-GGUF` | 538 MB | 580 MB | 835 MB |
| Granite-4.0-1B | Apache-2.0 | `ibm-granite/granite-4.0-1b-GGUF` | 975 MB | 1,024 MB | 1,738 MB |
| SmolLM2-1.7B-Instruct | Apache-2.0 | `bartowski/SmolLM2-1.7B-Instruct-GGUF` | 994 MB | 1,056 MB | 1,820 MB |
| Qwen3.5-2B | Apache-2.0 | `bartowski/Qwen_Qwen3.5-2B-GGUF` | 1,297 MB | 1,396 MB | 2,080 MB |
| bge-small-en-v1.5 (embedder) | MIT | `ggml-org/bge-small-en-v1.5-Q8_0-GGUF` | | | 37 MB |
| bge-small-en-v1.5 (reference weights) | MIT | `BAAI/bge-small-en-v1.5` | | | 133 MB (safetensors) |

- The bartowski files are third-party conversions of the original Apache-2.0 models.
- First round (four Q4_K_M models and the GGUF embedder): about **4.1 GB**. Adding Q4_0 and Q8_0 for two finalists: about 4.1 to 6.2 GB more, depending on which two. The 133 MB reference weights are extra.
- Qwen3.5 is a newer architecture with a thinking mode. Week 1 checks that the chosen llama.cpp release loads it on both devices and that thinking can be switched off. Fallback: Qwen3-1.7B (Apache-2.0; `unsloth/Qwen3-1.7B-GGUF`, Q4_K_M 1,107 MB).
- Considered and left out: Llama 3.2 1B and Gemma 3 1B (custom licences with use conditions, gated official repos), Gemma 4 E2B (tagged Apache-2.0, but the Q4_K_M file checked is 3.1 GB, heavy for a phone).

**Tools**

| Item | Source | Size | Licence |
|---|---|---|---|
| llama.cpp Windows CPU build | GitHub release `b12774`, `llama-b12774-bin-win-cpu-x64.zip` | 25 MB | MIT |
| llama.cpp source (Android build) | `github.com/ggml-org/llama.cpp`, same tag | not measured | MIT |
| Android NDK 29.0.13113456 | Google SDK repository | 822 MB | Android SDK terms (the user accepts them) |
| CMake 3.31.6 | Google SDK repository | 20 MB | Android SDK terms |
| Gradle and Android dependencies | Gradle and Google Maven | not measured | various |
| sqlite-vec 0.1.9 | PyPI / GitHub | Android arm64 archive 0.06 MB | Apache-2.0 (GitHub tag) |

The release shown is the newest on the day of checking. One tag is chosen in week 1 and used for the laptop, Colab/Kaggle and the phone.

**Document**

One document: the **Constitution of the Republic of Ghana, 1992, as amended to 1996**. Copy to be used: [ConstitutionNet's PDF](https://constitutionnet.org/sites/default/files/Ghana%20Constitution.pdf), 0.62 MB, Downloaded with the owner's approval on 2026-11-26; its SHA-256 is pinned in `data/manifest.json`.

- **What the file contains:** 161 pages. All 299 articles are present in number order, with 37 transitional-provision sections and 12 oaths. Nine articles (8, 9, 112, 114, 166, 199, 201, 206, 211) carry bracketed 1996 changes. The cover mentions the amendment Act and a background paper, but neither text is in this file. The file also has an editor's note, contents lists, the 1992 promulgation law and endnotes, and its last page names Oceana, a legal publisher. Only the preamble, articles, schedule sections and oaths are used.
- **Errors seen in this copy:** the headings over articles 128 and 286 are wrong (both are replaced with the titles in the copy's own contents list, set in `data/manifest.json`); article 56 stops mid-sentence, so no question is drafted from it, although it stays searchable; article 141 has no closing full stop; at least one pair of words is run together ("levywar"). The rest of the text is used as it stands. It has not been compared with an official printed copy, so there may be errors that no check here finds.
- **Second copy compared and not used:** the [Ghana Audit Service PDF](https://audit.gov.gh/files/publications/The_1992_Constitution_of_the_Republic_of_Ghana635603143.pdf) (634,448 bytes, SHA-256 `56fb5823137af7044de30491c1fc427065ad3968d3f1f5447ec28bfd048f7f02`; downloaded with the owner's approval on 2026-11-26; the site footer says "All Rights Reserved"). All nine amended articles have the wording from before 1996. It also lacks the numbers of articles 86 and 161, prints the Prisons articles before the Police ones and has many typing errors. Of the other 327 articles and transitional-provision sections, a one-off script (not kept in the repo) found no wording difference in 225 and some in 102, ignoring spacing and headings that follow an article; not every difference was resolved, and the preamble and oaths were not compared. The text of articles 128 and 286 matched. Article 56 stops at the same place and article 141 also lacks its full stop, so the two copies may share a source and agreement between them does not prove the text is right.
- **Reuse:** [section 8 of the Copyright Act, 2005 (Act 690), on WIPO Lex](https://www.wipo.int/wipolex/en/text/493475) says copyright does not vest in anyone in an enactment, and makes the President trustee for the public. No condition of use appears in that section. **Not confirmed:** that "enactment" in this Act includes the Constitution (no definition was found in the text read), and whether the host website adds terms. The file states no terms of use. The Oceana name suggests that a publisher prepared this edition; its added material is left out, and whether it claims any rights in the edition is unknown. This is a reading of the sources, not legal advice.
- **Copies not used:** Constitute Project (its site terms prohibit commercial use). GhaLII refused the fetch (403) and the Local Government Service site had an expired certificate, so neither was read. The Judicial Service site shows the text as separate web pages and states "All Rights Reserved".
- **Currency:** a search on 2026-11-26 found a constitutional review in progress and no sign that an amendment has been enacted since 1996, which is not proof. The app and README name the version and say it is not legal advice.
- **What changes in the design:** chunk and cite by **article** (and page), and split dev and test by article. Articles that refer to each other ("subject to article ...") and near-identical rules for different offices make retrieval and drafting harder. Numbers are often written as words, which the scorer must handle. Models may have seen this text in training, so the closed-book baseline matters more.
- **Limit:** results from one legal text do not show how the assistant handles other documents.

The PDF is not committed. The index and question set quote it.

## 7. The 3 biggest risks and first checks

1. **The phone and the Android runtime.** The phone is unknown, the sample needs Android 13 and a newer NDK and CMake than are installed, building native code on 2 cores is slow, the sample's interface may not be enough, and a 2B model may be too slow or be killed for memory. *Check first:* the phone's model, RAM, Android version and free storage; then in week 1 get a 0.8-1B model answering on the phone before building anything else. Fallback: our own thin JNI over the llama.cpp C API, smaller models only on the phone, or a Termux command-line benchmark while the app is finished.
2. **Question set and scorer validity.** Small models answer in free text, and a scorer that passes hand-written tests can still fail on how a real model writes numbers, lists and refusals. Drafted questions can be wrong, trivially copyable from the passage, or have more than one valid answer. *Check first:* run real output from two model families through the scorer in week 3, review every question, and measure agreement with hand labels before freezing.
3. **Compute and time on this laptop.** Two cores, little free RAM at check time, 51 GB of free disk shared with the Android builds, and seven weeks covering an eval, benchmarks and a mobile app. *Check first:* time 10 real questions on the laptop with the other apps closed, and confirm that the chosen llama.cpp release runs on Colab/Kaggle. Mitigation: quality runs off the laptop, cached and resumable by item, an 8-configuration matrix, and the cut order above.

A related first check on data: confirm each document's terms and that its text extracts cleanly (columns and tables) **before** writing any questions from it.

## 8. Simplifications

- llama.cpp only. MLC LLM and ExecuTorch each need their own model conversion and Android integration, and their formats would not be a like-for-like quantization comparison. They are future work.
- The prebuilt `llama-server` on the laptop instead of compiling Python bindings.
- One embedder, run by llama.cpp on both devices, instead of running `sentence-transformers` on the phone.
- Brute-force cosine search on the phone instead of depending on a native SQLite extension.
- Eight model and quantization configurations instead of every combination.
- Quality measured off-device, with a parity subset on the devices.
- Text-only ingest, no OCR. The parser is written for this document's layout and stops if the article, schedule or oath counts differ from the manifest.
- No chat history, no reranker and no hybrid search unless dev retrieval results show they are needed.

## Concepts (plain language + one reading each)

- **Retrieval-augmented generation.** Reading: Lewis et al., "Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks" (2020).
- **Quantization.** Reading: the llama.cpp `quantize` tool README; Dettmers et al., "LLM.int8()" (2022) for the underlying idea.
- **Text embeddings.** Reading: Reimers and Gurevych, "Sentence-BERT" (2019).
- **BM25.** Reading: Robertson and Zaragoza, "The Probabilistic Relevance Framework: BM25 and Beyond" (2009).
- **Grounding and refusal.** Reading: Rajpurkar et al., "Know What You Don't Know: Unanswerable Questions for SQuAD" (2018).
- **On-device inference.** Reading: llama.cpp `docs/android.md`.
