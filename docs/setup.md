# Setup

Needs [uv](https://docs.astral.sh/uv/). It creates the virtual environment in the repo (`.venv/`, ignored by
git), installs Python 3.12 if missing, and installs the exact versions in `uv.lock`.

```bash
uv sync --extra dev
cp .env.example .env          # Windows: copy .env.example .env  (demo mode needs no key)
uv run pytest                 # all tests
uv run python -m streamlit run app/streamlit_app.py
```

- `--extra dev` adds pytest, ruff and pyyaml. Drop it to run the app only.
- `--extra audio` adds faster-whisper for m03 voice notes (optional; downloads a model on first use).
- `uv run` uses the project environment, so there is nothing to activate.
- CI installs the same way on a clean Ubuntu runner (`.github/workflows/ci.yml`).
