# RAG PDFBot Server (FastAPI)

This is the FastAPI backend for RAG PDFBot.

## Responsibilities

- Accept PDF uploads and build/update provider-specific Chroma vector stores.
- Serve model options and health endpoints.
- Execute retrieval + LLM chat chain.
- Expose vector-store inspector and document management APIs.
- Manage asynchronous upload job lifecycle (Phase 1 in-memory job manager).

## Latest Backend Change: Upload Jobs

`POST /upload_and_process_pdfs` is still supported for backward compatibility.

New default flow:
- `POST /upload_jobs`: accept files and enqueue background processing.
- `GET /upload_jobs/{job_id}`: query status/progress.

### Job status lifecycle

`queued -> saving -> parsing -> splitting -> embedding -> indexing -> completed | failed`

### Single-session concurrency protection

`UploadJobManager` prevents multiple active jobs for the same `client_id`.

## Key Modules

- `main.py`: FastAPI startup and app creation.
- `api/routes.py`: all API endpoints.
- `api/schemas.py`: request/response models.
- `core/upload_jobs.py`: in-memory upload job manager.
- `core/document_processor.py`: validation, save, parse, split.
- `core/vector_database.py`: embeddings, Chroma load/write/search.
- `core/llm_chain_factory.py`: prompt and retrieval chain construction.

## Setup

```bash
cd server
pip install -r requirements.txt
```

Configure environment in root `.env`:

```env
GROQ_API_KEY=your-groq-key
GOOGLE_API_KEY=your-google-key
ANTHROPIC_API_KEY=your-anthropic-key
ANTHROPIC_BASE_URL=your-anthropic-base-url-if-needed
```

Run:

```bash
uvicorn main:app --reload
```

## API Endpoints

### Health and model metadata
- `GET /health`
- `GET /llm`
- `GET /llm/{model_provider}`

### Async upload jobs (new)
- `POST /upload_jobs`
  - form-data: `files[]`, `model_provider`, `client_id`
  - returns: `job_id`, `status`, `step`, `progress`, `accepted_files`
- `GET /upload_jobs/{job_id}`
- `POST /upload_jobs/{job_id}/cancel` (placeholder, not implemented in Phase 1)

### Legacy sync upload (compat)
- `POST /upload_and_process_pdfs`

### Vector store and document management
- `GET /vector_store/count/{model_provider}`
- `POST /vector_store/search`
- `GET /vector_store/documents/{model_provider}`
- `DELETE /vector_store/document`

### Chat
- `POST /chat`

## Performance Notes

- Heavy upload steps in `upsert_vectorstore_from_pdfs` are executed with `asyncio.to_thread` for better event-loop responsiveness.
- Job state storage is in-memory for Phase 1 (single-instance assumption).
- A multi-instance deployment should replace the job manager with shared state/queue (for example Redis + worker).
