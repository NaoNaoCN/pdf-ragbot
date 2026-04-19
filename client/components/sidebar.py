import streamlit as st

from types import SimpleNamespace

from state.session import is_chat_ready
from utils.helpers import (
  get_model_providers,
  get_models,
  start_upload_job,
  get_upload_job_status,
  get_knowledge_base_documents,
  remove_knowledge_base_document
)

RUNNING_UPLOAD_JOB_STATUSES = {"queued", "saving", "parsing", "splitting", "embedding", "indexing"}
TERMINAL_UPLOAD_JOB_STATUSES = {"completed", "failed"}


def is_upload_job_running() -> bool:
  return st.session_state.get("upload_job_status") in RUNNING_UPLOAD_JOB_STATUSES


def _start_upload_job(model_provider, file_objs):
  job = start_upload_job(
    model_provider,
    file_objs,
    st.session_state.get("client_session_id")
  )
  st.session_state.update(
    upload_job_id=job["job_id"],
    upload_job_status=job.get("status", "queued"),
    upload_progress=job.get("progress", 0),
    upload_step=job.get("step", "queued"),
    upload_error=None,
    upload_completion_handled=False,
    pending_files=[f.name for f in file_objs],
    pending_file_objects=file_objs,
    unsubmitted_files=False,
  )


def _mark_upload_completed(job_data):
  if st.session_state.get("upload_completion_handled"):
    return

  st.session_state.upload_completion_handled = True
  st.session_state.upload_job_status = "completed"
  st.session_state.upload_progress = 100
  st.session_state.upload_step = "completed"
  st.session_state.upload_error = None

  pending_files = st.session_state.get("pending_files", [])
  if pending_files:
    current_sources = st.session_state.get("active_sources", [])
    st.session_state.active_sources = list(dict.fromkeys(current_sources + pending_files))

  pending_file_objects = st.session_state.get("pending_file_objects", [])
  if pending_file_objects:
    existing_files = st.session_state.get("pdf_files", [])
    merged = {f.name: f for f in existing_files}
    for file_obj in pending_file_objects:
      merged[file_obj.name] = file_obj
    st.session_state.pdf_files = list(merged.values())

  st.session_state.pending_files = []
  st.session_state.pending_file_objects = []
  st.session_state.unsubmitted_files = False
  st.session_state.chat_ready = True
  get_knowledge_base_documents.clear()
  st.toast("PDFs processed successfully.")


def _mark_upload_failed(job_data):
  if st.session_state.get("upload_completion_handled"):
    return

  st.session_state.upload_completion_handled = True
  st.session_state.upload_job_status = "failed"
  st.session_state.upload_error = job_data.get("error") or job_data.get("message") or "Unknown error"
  st.session_state.pending_files = []
  st.session_state.pending_file_objects = []
  st.session_state.unsubmitted_files = False
  st.toast("PDF processing failed.")


def render_model_selector():
  model_provider = st.selectbox(
    "Model Provider",
    options=get_model_providers(),
    index=None,
    placeholder="Select a model provider",
    key="model_provider"
  )

  model = st.selectbox(
    "Select a model",
    options=get_models(model_provider),
    index=None,
    placeholder="Select a model",
    disabled=not model_provider,
    key="model"
  )

  return model_provider or "", model or ""


def render_upload_files_button():
  upload_running = is_upload_job_running()
  uploaded_files = st.file_uploader(
    "Upload PDFs",
    type=["pdf"],
    accept_multiple_files=True,
    disabled=not st.session_state.get("model") or upload_running,
    key=f"uploaded_files_{st.session_state.get('uploader_key')}"
  )

  uploaded_filenames = [f.name for f in uploaded_files] if uploaded_files else []
  session_filenames = [f.name for f in st.session_state.get("pdf_files", [])]
  if uploaded_files and uploaded_filenames != session_filenames:
    st.session_state.update(unsubmitted_files=True)

  submitted = st.button("Submit", disabled=not st.session_state.get("model") or upload_running)

  return uploaded_files, submitted


@st.fragment(run_every="2s")
def render_upload_job_status(model_provider):
  job_id = st.session_state.get("upload_job_id")
  if not job_id:
    return

  if st.session_state.get("upload_job_status") in TERMINAL_UPLOAD_JOB_STATUSES and st.session_state.get("upload_completion_handled"):
    if st.session_state.get("upload_job_status") == "completed":
      st.success("Background PDF processing completed.")
    else:
      st.error(f"Background PDF processing failed: {st.session_state.get('upload_error')}")
    return

  try:
    job = get_upload_job_status(job_id)
  except Exception as e:
    st.warning(f"Unable to fetch upload status: {str(e)}")
    return

  status = job.get("status", "queued")
  step = job.get("step") or status
  progress = int(job.get("progress", 0))
  message = job.get("message", "")

  st.session_state.upload_job_status = status
  st.session_state.upload_progress = progress
  st.session_state.upload_step = step

  if status in RUNNING_UPLOAD_JOB_STATUSES:
    pending_files = st.session_state.get("pending_files", [])
    if pending_files:
      st.info(f"Background processing: {', '.join(pending_files)}")
    if message:
      st.caption(f"Step: {step} | {message}")
    st.progress(progress / 100)
    return

  if status == "completed":
    _mark_upload_completed(job)
    st.success("Background PDF processing completed.")
    return

  if status == "failed":
    _mark_upload_failed(job)
    st.error(f"Background PDF processing failed: {st.session_state.get('upload_error')}")


def render_view_selector():
  with st.sidebar.expander("View Options", expanded=False):
    view_option = st.selectbox(
      "Select View",
      options=["Chat", "Inspector"],
      index=0,
      placeholder="Select the view",
      disabled=not is_chat_ready(),
      key="view"
    )
    return view_option


def sidebar_file_upload(model_provider):
  uploaded_files, submitted = render_upload_files_button()

  if submitted:
    if not uploaded_files:
      st.warning("No files uploaded.")
      return uploaded_files, submitted

    file_objs = [
      SimpleNamespace(name=f.name, type=f.type, data=f.read())
      for f in uploaded_files
    ]

    normalized_names = [f.name.strip().lower() for f in file_objs]
    if len(normalized_names) != len(set(normalized_names)):
      st.error("Duplicate filenames in one upload batch are not supported. Please rename one of the files and try again.")
      return uploaded_files, submitted

    try:
      _start_upload_job(model_provider, file_objs)
      st.toast("Upload accepted. Processing in background.")
    except Exception as e:
      st.error(f"Error: {str(e)}")

  return uploaded_files, submitted


def sidebar_provider_change_check(model_provider, model):
  last_provider = st.session_state.get("last_provider")
  if model_provider == last_provider:
    return

  if is_upload_job_running():
    st.info("An upload task is still running in background. Provider switch will not interrupt it.")
    st.session_state.update(last_provider=model_provider)
    return

  st.session_state.update(chat_ready=False)
  if model:
    st.session_state.update(last_provider=model_provider)
    if st.session_state.get("pdf_files"):
      try:
        _start_upload_job(model_provider, st.session_state.get("pdf_files"))
        st.toast(f"Reprocessing PDFs with {model_provider} in background.")
      except Exception as e:
        st.error(f"Error: {str(e)}")


def render_knowledge_base_selector(model_provider):
  if not model_provider:
    return
  try:
    docs = get_knowledge_base_documents(model_provider.lower())
  except Exception:
    return
  if not docs:
    return

  upload_running = is_upload_job_running()

  with st.expander("Knowledge Base", expanded=True):
    if upload_running:
      st.caption("Document deletion is disabled while upload indexing is running.")

    active = st.session_state.get("active_sources", [])
    if not active:
      st.session_state.active_sources = list(docs)
      active = st.session_state.active_sources

    updated = []
    for filename in docs:
      col1, col2 = st.columns([5, 2])
      checked = col1.checkbox(filename, value=(filename in active), key=f"kb_{filename}")
      if checked:
        updated.append(filename)

      if col2.button("del", key=f"del_{filename}", disabled=upload_running):
        try:
          remove_knowledge_base_document(model_provider.lower(), filename)
          get_knowledge_base_documents.clear()
          st.session_state.active_sources = [s for s in active if s != filename]
          st.rerun()
        except Exception as e:
          st.error(f"Error: {str(e)}")

    st.session_state.active_sources = updated


def sidebar_utilities():
  with st.expander("Utilities", expanded=False):
    col1, col2, col3 = st.columns(3)

    if col1.button("Reset"):
      st.session_state.clear()
      st.session_state["model_provider"] = None
      st.toast("Session reset.")
      st.rerun()

    if col2.button("Clear Chat"):
      st.session_state.chat_history = []
      st.session_state.update(pdf_files=[])
      st.session_state.uploader_key += 1
      st.toast("Chat and PDF cleared.")
      st.rerun()

    if col3.button("Undo") and st.session_state.get("chat_history"):
      st.session_state.chat_history.pop()
      st.toast("Last message removed.")
      st.rerun()
