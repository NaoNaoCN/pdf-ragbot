import requests
from io import BytesIO

from utils.config import API_URL


def handle_response(response):
  try:
    json_data = response.json()
    if json_data["status"] == "success":
      return json_data.get("data")
    else:
      raise Exception(json_data.get("message", "Unknown error occurred."))
  except Exception as e:
    raise Exception(f"API Error: {str(e)}")

def get_supported_llm() -> list[str]:
  response = requests.get(f"{API_URL}/llm")
  return handle_response(response)

def get_supported_models(model_provider) -> list[str]:
  response = requests.get(f"{API_URL}/llm/{model_provider}")
  return handle_response(response)

def get_vectorstore_colllection_count(model_provider) -> int:
  response = requests.get(f"{API_URL}/vector_store/count/{model_provider}")
  return handle_response(response)

def get_vectorstore_similarity_search(model_provider, query, active_sources=None, top_k=4) -> list[dict]:
  payload = {
    "model_provider": model_provider,
    "query": query,
    "active_sources": active_sources or [],
    "top_k": top_k
  }
  response = requests.post(f"{API_URL}/vector_store/search", json=payload)
  return handle_response(response)

def _build_upload_files_payload(uploaded_files):
  files = []
  for file in uploaded_files:
    if hasattr(file, "data"):
      files.append(("files", (file.name, BytesIO(file.data), file.type)))
    else:
      files.append(("files", (file.name, file.read(), file.type)))
  return files

def create_upload_job(model_provider, uploaded_files, client_id) -> dict:
  files = _build_upload_files_payload(uploaded_files)
  data = {
    "model_provider": model_provider,
    "client_id": client_id
  }
  response = requests.post(f"{API_URL}/upload_jobs", files=files, data=data)
  return handle_response(response)

def get_upload_job(job_id) -> dict:
  response = requests.get(f"{API_URL}/upload_jobs/{job_id}")
  return handle_response(response)

def upload_and_process_pdfs(model_provider, uploaded_files) -> str:
  files = _build_upload_files_payload(uploaded_files)

  data = {
    "model_provider": model_provider
  }

  # Send the POST request with multiple files
  response = requests.post(f"{API_URL}/upload_and_process_pdfs", files=files, data=data)
  return handle_response(response)

def get_stored_documents(model_provider) -> list[str]:
  response = requests.get(f"{API_URL}/vector_store/documents/{model_provider}")
  return handle_response(response)

def delete_stored_document(model_provider, filename) -> str:
  payload = {"model_provider": model_provider, "filename": filename}
  response = requests.delete(f"{API_URL}/vector_store/document", json=payload)
  return handle_response(response)

def chat(model_provider, model_name, user_input, chat_history=None, active_sources=None) -> str:
  payload = {
    "model_provider": model_provider,
    "model_name": model_name,
    "message": user_input,
    "chat_history": chat_history or [],
    "active_sources": active_sources or []
  }

  response = requests.post(f"{API_URL}/chat", json=payload)
  return handle_response(response)
