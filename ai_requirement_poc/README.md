
# AI Requirement POC — Document Generator

This repository is a proof-of-concept for generating requirement-style documents using local utilities and LLM integrations. It includes small utilities to produce `.docx`, `.pdf`, and Excel outputs, plus a minimal app for interactive use.

## Goals

- Demonstrate end-to-end document generation with LLM-driven content and templates.
- Provide modular utilities for document export (PDF, DOCX, Excel).
- Make it easy to iterate on prompts, templates, and model configuration.

## Repository layout

- `app.py` — entry point / web UI (Streamlit or CLI runner).
- `llm.py` — thin adapter to call the chosen LLM backend.
- `models.py` — model configuration and helper classes.
- `prompts.py` — canonical prompts & helpers to render prompts.
- `pdf_generator.py`, `docx_to_pdf.py`, `lh_docx_generator.py`, `excel_generator.py` — exporters and converters.
- `test_llm.py` — lightweight tests/exercises for LLM calls.
- `models/` — prompt assets and `system_prompt.txt`.
- `templates/` — document templates used by generators.
- `requirements.txt` — pinned Python dependencies.
- `output/` — generated outputs (gitignored in normal workflows).

## Prerequisites

- Python 3.8+ (3.10 or 3.11 recommended)
- A virtual environment to isolate dependencies
- Optional: API keys / credentials if using a remote LLM provider (see Configuration)

## Quick setup

Windows PowerShell (project root = repository root):

```powershell
python -m venv venv
venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

macOS / Linux:

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Configuration

1. Environment variables

- `OPENAI_API_KEY` (or equivalent) — store your LLM provider key if required.
- `MODEL_NAME` — optional; set a default model used by `llm.py`.

Export example (PowerShell):

```powershell
$env:OPENAI_API_KEY = 'sk-...'
$env:MODEL_NAME = 'gpt-4o-mini'
```

2. Local model files

If the project uses local model artifacts, they live under `models/` and `Modelfile`. Keep `system_prompt.txt` up to date — it's used as the system prompt default.

## Running the app

If `app.py` is a Streamlit app:

```powershell
streamlit run app.py
```

If it's a plain Python runner:

```powershell
python app.py
```

The UI (when available) allows you to select templates, adjust prompts, and generate outputs to `output/`.

## Typical workflows

- Generate a requirement document from a prompt template via the web UI.
- Programmatically call the generator from `llm.py` for batch generation.
- Convert generated `.docx` to `.pdf` using `docx_to_pdf.py`.

## Development notes

- Prompt iteration: edit `models/system_prompt.txt` or `prompts.py` for structured prompt templates.
- Template changes: update files under `templates/` (DOCX templates, styles).
- Exporters: `pdf_generator.py` and `lh_docx_generator.py` contain the core logic; prefer extending these rather than copying logic elsewhere.

## LLM integration details

- `llm.py` is intentionally thin: it prepares the prompt, calls the provider, handles retries/timeouts, and returns structured content.
- Keep provider-specific code isolated so you can swap backends easily.

Example usage (pseudo):

```python
from llm import generate
from prompts import build_requirements_prompt

prompt = build_requirements_prompt(data)
resp = generate(prompt, model_name=os.getenv('MODEL_NAME'))
```

## Tests

- Run unit / smoke tests with pytest:

```powershell
python -m pytest -q
```

- `test_llm.py` contains a simple integration check for your configured LLM provider.

## Troubleshooting

- Missing dependencies: re-run `pip install -r requirements.txt`.
- LLM auth errors: verify `OPENAI_API_KEY` (or provider variable) is set and valid.
- Template rendering issues: inspect `templates/` and logs printed by the app.

## Contributing

- Keep changes small and focused. Add tests for new behaviors.
- Update `requirements.txt` if adding packages.

## License

MIT-style — adapt to your needs.

---

If you'd like, I can also:

- Add example prompts and a sample generated document in `output/`.
- Create a quick `run_local.ps1` helper script to set env vars and start Streamlit.

