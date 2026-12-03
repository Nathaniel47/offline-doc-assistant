# Offline Document Assistant on a Small LLM

Ask questions about the 1992 Constitution of Ghana and get a cited answer from a small quantized model, with no network, on a laptop and an Android phone.

> **Status:** data pipeline (Step 3, in progress): the text is processed, the question set is not built yet. The assistant does not answer questions yet. See [PLAN.md](PLAN.md).

## Planned features

- Local retrieval-augmented answers with document and page citations
- A comparison of four small models and several quantization formats
- Latency, memory and answer-quality benchmarks per device
- An Android app with on-device inference and no `INTERNET` permission

## Run it locally

Needs Python 3.11 or newer. Installing the packages needs a network connection once; the assistant is designed to run without one.

### Windows (PowerShell)

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.example .env
python -m offlinedoc.cli doctor
pytest
```

### macOS

Use a Python that can load SQLite extensions; `doctor` shows whether yours can.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
python -m offlinedoc.cli doctor
pytest
```

### Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
python -m offlinedoc.cli doctor
pytest
```

Windows is the development machine. The macOS and Linux commands have not been tried on those systems.

### Docker

```bash
docker compose run --rm --build assistant
```

The build needs a network connection; the container runs without one. For now it only runs `doctor`.

## Data pipeline

```bash
python -m offlinedoc.ingest.download          # lists the file and downloads nothing
python -m offlinedoc.ingest.download --yes    # downloads it and checks its SHA-256
python -m offlinedoc.ingest.pipeline
python -m offlinedoc.questions.split sections
python -m offlinedoc.ingest.report            # writes results/data_report.md
python -m offlinedoc.questions.draft prompts
```

Then run `notebooks/draft_questions.ipynb` on a Colab or Kaggle T4 GPU, save its output as `data/interim/drafts_raw.jsonl`, and:

```bash
python -m offlinedoc.questions.draft filter
python -m offlinedoc.questions.review
python -m offlinedoc.questions.split questions
```

The notebook has not completed a drafting run yet.

## llama.cpp and models

Neither is in this repository. `doctor` lists them as missing until you set `OFFLINEDOC_LLAMA_SERVER` and put `.gguf` files in `models/`. Download instructions, licences and checksums come with the step that first uses them; the candidates are in [PLAN.md](PLAN.md), section 6.

## Development

```bash
ruff check .
ruff format --check .
pytest
pre-commit install
```

## Licences of documents and models

The document is the Constitution of the Republic of Ghana, 1992, as amended to 1996. The copy used is [ConstitutionNet's PDF](https://constitutionnet.org/sites/default/files/Ghana%20Constitution.pdf). The reuse basis is [section 8 of the Copyright Act, 2005 (Act 690)](https://www.wipo.int/wipolex/en/text/493475), under which copyright does not vest in anyone in an enactment. Whether that covers the Constitution is not confirmed, and the host's terms are not checked. The copy has some transcription errors. Details are in [PLAN.md](PLAN.md), section 6. The PDF is not in this repository.

This demo is not legal advice, and its text may not reflect later amendments.
