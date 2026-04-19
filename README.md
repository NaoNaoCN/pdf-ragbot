# RAG PDFBot (FastAPI + Streamlit)

This project is a production-oriented RAG PDF chat app with a split architecture:
- `client/`: Streamlit UI
- `server/`: FastAPI backend

Users can upload PDFs, build vector knowledge bases, chat with selected sources, inspect retrieval chunks, and manage knowledge base files.

## Documentation

- 架构与实践文档（异步处理 + 缓存优化）：[`docs/async-cache-ux-guide.md`](docs/async-cache-ux-guide.md)

## What Changed (Latest)

The PDF upload flow is now asynchronous.

Before:
- Frontend waited for full backend processing (`save -> parse -> split -> embed -> index`) before returning.

Now:
- Frontend submits upload and gets a `job_id` immediately.
- Backend processes in background and exposes job status.
- Frontend polls status every 2s and shows progress.
- Users can continue chatting with existing knowledge while new files are indexing.
- Document deletion is disabled during active indexing jobs.

## Core Features

- Multi-PDF upload and retrieval-augmented chat.
- Provider/model selection from backend-supported options.
- Source-level filtering via knowledge-base selector (`active_sources`).
- Inspector mode for similarity-search transparency.
- Downloadable chat history CSV.
- Async upload jobs with progress tracking.

## Architecture Overview

### Frontend
- Streamlit entry: `client/app.py`
- Sidebar orchestration: `client/components/sidebar.py`
- Chat UI: `client/components/chat.py`
- Inspector UI: `client/components/inspector.py`
- API wrappers: `client/utils/api.py`, `client/utils/helpers.py`

### Backend
- FastAPI entry: `server/main.py`
- API routes: `server/api/routes.py`
- Schemas: `server/api/schemas.py`
- Upload job manager: `server/core/upload_jobs.py`
- Document processing: `server/core/document_processor.py`
- Vector store operations: `server/core/vector_database.py`
- LLM chain building: `server/core/llm_chain_factory.py`

## Quick Start

### 1) Clone and install

```bash
git clone https://github.com/Zlash65/rag-bot-fastapi.git
cd rag-bot-fastapi

python -m venv venv
# Windows
venv\\Scripts\\activate
# Linux/macOS
# source venv/bin/activate

cd client
pip install -r requirements.txt
cd ../server
pip install -r requirements.txt
```

### 2) Configure API keys

Create `.env` in project root:

```env
GROQ_API_KEY=your-groq-key
GOOGLE_API_KEY=your-google-key
ANTHROPIC_API_KEY=your-anthropic-key
ANTHROPIC_BASE_URL=your-anthropic-base-url-if-needed
```

### 3) Run backend

```bash
cd server
uvicorn main:app --reload
```

### 4) Run frontend

```bash
cd client
streamlit run app.py
```

## End-to-End User Flow

1. Select model provider and model.
2. Upload one or more PDFs and click `Submit`.
3. Frontend calls `POST /upload_jobs` and immediately receives `job_id`.
4. Sidebar polls `GET /upload_jobs/{job_id}` every 2s and displays current step/progress.
5. During processing, users can continue chatting with already available sources.
6. After job completion, newly uploaded filenames are merged into selectable sources.

## API Summary

### Model / health
- `GET /health`
- `GET /llm`
- `GET /llm/{model_provider}`

### Upload jobs (new async flow)
- `POST /upload_jobs`
  - form-data: `files[]`, `model_provider`, `client_id`
  - returns: `job_id`, `status`, `step`, `progress`, `accepted_files`
- `GET /upload_jobs/{job_id}`
  - returns: job state and progress
- `POST /upload_jobs/{job_id}/cancel`
  - placeholder in Phase 1 (not implemented)

### Knowledge base
- `GET /vector_store/documents/{model_provider}`
- `DELETE /vector_store/document`
- `GET /vector_store/count/{model_provider}`
- `POST /vector_store/search`

### Chat
- `POST /chat`

### Backward compatibility
- `POST /upload_and_process_pdfs` is still available for legacy clients.

## Upload Job Status Machine

`queued -> saving -> parsing -> splitting -> embedding -> indexing -> completed | failed`

## Project Structure

```bash
rag-bot-fastapi/
|-- client/
|   |-- app.py
|   |-- components/
|   |-- state/
|   `-- utils/
|-- server/
|   |-- api/
|   |-- core/
|   |-- config/
|   `-- utils/
|-- assets/
`-- README.md
```

## Notes

- Default frontend backend URL is in `client/utils/config.py` (`API_URL`).
- Upload job tracking in Phase 1 uses in-memory state (single-instance deployment assumption).
- Service restart clears in-progress job tracking state.
