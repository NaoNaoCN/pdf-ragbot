import streamlit as st

from uuid import uuid4


def setup_session_state():
  default_state = {
    "chat_history": [],             # Stores tuples of (question, answer, provider, model, pdfs, timestamp)
    "chat_ready": False,            # Tracks whether chat is ready to receive user input
    "pdf_files": [],                # Currently submitted PDF files
    "last_provider": None,          # Tracks last selected provider for dynamic reloading
    "unsubmitted_files": False,     # Tracks whether new files were uploaded but not submitted
    "uploader_key": 0,              # Used to reset file_uploader widget
    "active_sources": [],           # Filenames to filter retrieval (empty = all)
    "upload_job_id": None,          # Active upload job id
    "upload_job_status": None,      # Active upload job status
    "upload_progress": 0,           # Upload progress (0-100)
    "upload_step": None,            # Current upload step
    "upload_error": None,           # Upload job error details
    "upload_completion_handled": False,  # Guards one-time completion logic
    "pending_files": [],            # Filenames currently being processed
    "pending_file_objects": [],     # File objects currently being processed
    "client_session_id": str(uuid4()), # Per-session identifier for backend idempotency
    "inspector_top_k": 4            # Number of chunks to return in inspector search
  }

  for key, default in default_state.items():
    if key not in st.session_state:
      st.session_state[key] = default

def is_chat_ready():
  has_uploaded = bool(st.session_state.get(f"uploaded_files_{st.session_state.uploader_key}", []))
  has_active_sources = bool(st.session_state.get("active_sources", []))
  return (
    (st.session_state.get("chat_ready") or has_active_sources)
    and (has_uploaded or has_active_sources)
    and not st.session_state.get("unsubmitted_files")
  )
