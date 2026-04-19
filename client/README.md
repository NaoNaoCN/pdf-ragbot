# RAG PDFBot Client (Streamlit)

This is the Streamlit frontend for RAG PDFBot.

## Responsibilities

- Render model/provider selector and upload controls.
- Start async upload jobs and poll job progress.
- Render chat and inspector views.
- Manage session state (`chat_history`, `active_sources`, upload job state).

## Latest Behavior (Async Upload)

Upload no longer blocks the UI.

Flow:
1. User uploads PDFs and clicks `Submit`.
2. Client calls `POST /upload_jobs` and receives `job_id` immediately.
3. Client polls `GET /upload_jobs/{job_id}` every 2s using `st.fragment(run_every="2s")`.
4. Progress/step is shown in sidebar.
5. On completion, pending filenames are merged into `active_sources`.

During active upload job:
- Submit button is disabled to prevent duplicate job submission.
- File deletion in knowledge base is disabled.
- User can continue chat/inspector on existing indexed sources.

## Key Files

- `app.py`: app entry and layout orchestration.
- `components/sidebar.py`: async upload flow, polling, knowledge-base controls.
- `components/chat.py`: chat input/history and download.
- `components/inspector.py`: vector-store inspection UI.
- `state/session.py`: session defaults and readiness checks.
- `utils/api.py`: HTTP calls.
- `utils/helpers.py`: frontend helper wrappers.

## Setup

```bash
cd client
pip install -r requirements.txt
```

Set backend URL in `utils/config.py`:

```python
API_URL = "http://127.0.0.1:8000"
```

Run:

```bash
streamlit run app.py
```

## Main Frontend API Calls

- `GET /llm`
- `GET /llm/{model_provider}`
- `POST /upload_jobs`
- `GET /upload_jobs/{job_id}`
- `GET /vector_store/documents/{model_provider}`
- `DELETE /vector_store/document`
- `GET /vector_store/count/{model_provider}`
- `POST /vector_store/search`
- `POST /chat`

## Session Fields Added for Async Upload

- `upload_job_id`
- `upload_job_status`
- `upload_progress`
- `upload_step`
- `upload_error`
- `upload_completion_handled`
- `pending_files`
- `pending_file_objects`
- `client_session_id`

## Notes

- Legacy synchronous upload endpoint still exists on backend, but client now uses async job endpoints by default.
- If backend restarts, in-progress job states are lost (Phase 1 single-instance behavior).
