<div align="center">

# ⚗️ Aletheia

**Check a scientific claim against published papers, with citations you can open.**

[![CI](https://github.com/srikarjy/Aletheia/actions/workflows/ci.yml/badge.svg)](https://github.com/srikarjy/Aletheia/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/API-FastAPI-009688?logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/web-Next.js-000000?logo=nextdotjs&logoColor=white)
![PostgreSQL + pgvector](https://img.shields.io/badge/db-pgvector-4169E1?logo=postgresql&logoColor=white)
![Status: research prototype](https://img.shields.io/badge/status-research%20prototype-orange)

</div>

## 🔍 Problem

Checking whether a scientific claim is backed by published research is slow, and a chatbot's
answer does not show you which paper supports it.

## 💡 Solution

Give Aletheia a claim. It searches the literature and returns a verdict (supported, refuted or
unresolved), a confidence score and the papers it used. Citations that were not retrieved are
rejected, and if nothing is found it says there is not enough evidence.

Research prototype. Not for medical or clinical decisions.

## 🚀 How to use

You need Docker, Python 3.12 and Poetry. These steps use **demo mode**: no API keys, and the
answers and papers are fake placeholders.

```bash
poetry install
docker compose up -d db
poetry run python scripts/mint_token.py gen-keys      # first time only

export MOCK_LLM=true MOCK_RETRIEVAL=true MOCK_EMBEDDINGS=true
export DATABASE_URL=postgresql://aletheia:aletheia@localhost:55432/aletheia
export AUTH_JWT_PUBLIC_KEY_FILE=.auth/public.pem
poetry run uvicorn app.main:app --port 8000
```

In a second terminal:

```bash
TOKEN=$(poetry run python scripts/mint_token.py mint --sub me --role student)
curl -X POST localhost:8000/debate \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"claim": "Statins reduce mortality"}'
```

**Real answers** (costs API credit): leave out the three `MOCK_` variables, set
`ANTHROPIC_API_KEY` and `OPENAI_API_KEY`, and point `BIOLAB_PROJECT_PATH` and `BIOLAB_DB_PATH`
at a checkout of [Biolab MCP Server](https://github.com/srikarjy/Biolab-mcp-server) (commit
`8b55e4d`) with its own `.venv`. Set `BIOLAB_LEDGER=true` to also
record each answer as a Biolab claim linked to the papers it retrieved.

## 📄 License

MIT
