# Offline Document Assistant on a Small LLM

Ask questions about the 1992 Constitution of Ghana and get a cited answer from a small quantized model, with no network, on a laptop and an Android phone.

> **Status:** repository setup (Step 2). The assistant does not answer questions yet. See [PLAN.md](PLAN.md).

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

The document is the Constitution of the Republic of Ghana, 1992, as amended to 1996. The basis for reusing it, and what is still unconfirmed, is in [PLAN.md](PLAN.md), section 6. The PDF is not in this repository.

This demo is not legal advice, and its text may not reflect later amendments.
