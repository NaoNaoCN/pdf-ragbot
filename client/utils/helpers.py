import streamlit as st

from utils.api import (
  chat,
  get_supported_llm,
  get_supported_models,
  create_upload_job,
  get_upload_job,
  upload_and_process_pdfs,
  get_vectorstore_colllection_count,
  get_vectorstore_similarity_search,
  get_stored_documents,
  delete_stored_document
)


def get_model_providers() -> list[str]:
  return get_supported_llm()

def get_models(model_provider) -> list[str]:
  if not model_provider:
    return []
  return get_supported_models(model_provider)

def process_uploaded_pdfs(model_provider, uploaded_files) -> str:
  return upload_and_process_pdfs(model_provider, uploaded_files)

def start_upload_job(model_provider, uploaded_files, client_id) -> dict:
  return create_upload_job(model_provider, uploaded_files, client_id)

def get_upload_job_status(job_id) -> dict:
  return get_upload_job(job_id)

def process_user_input(model_provider, model_name, user_input, chat_history=None, active_sources=None) -> str:
  return chat(model_provider, model_name, user_input, chat_history, active_sources)

@st.cache_data(ttl=30)
def get_knowledge_base_documents(model_provider) -> list[str]:
  return get_stored_documents(model_provider)

def remove_knowledge_base_document(model_provider, filename) -> str:
  return delete_stored_document(model_provider, filename)

def get_documents_count(model_provider) -> int:
  return get_vectorstore_colllection_count(model_provider)

def get_similar_chunks(model_provider, query, active_sources=None, top_k=4) -> list[dict]:
  return get_vectorstore_similarity_search(model_provider, query, active_sources, top_k)
