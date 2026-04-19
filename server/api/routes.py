import asyncio

from io import BytesIO

from fastapi import APIRouter, UploadFile, File, Form
from langchain_core.messages import HumanMessage, AIMessage

from config.settings import MODEL_OPTIONS
from core.upload_jobs import upload_job_manager, ActiveUploadJobError
from core.vector_database import (
    get_collections_count,
    find_similar_chunks,
    upsert_vectorstore_from_pdfs,
    load_vectorstore,
    get_stored_documents,
    delete_document_chunks
)
from core.llm_chain_factory import build_llm_chain
from api.schemas import SearchQueryRequest, ChatRequest, StandardAPIResponse, DeleteDocumentRequest
from utils.logger import logger

router = APIRouter()

RUNNING_UPLOAD_STATUSES = {"queued", "saving", "parsing", "splitting", "embedding", "indexing"}


def _build_upload_file_objects(files_payload: list[dict]) -> list[UploadFile]:
  return [
    UploadFile(filename=file_item["filename"], file=BytesIO(file_item["data"]))
    for file_item in files_payload
  ]


async def run_upload_job(job_id: str, model_provider: str, files_payload: list[dict]):
  upload_files = _build_upload_file_objects(files_payload)
  logger.info(f"Running upload job {job_id} with {len(upload_files)} file(s)")
  try:
    def report_progress(step: str, progress: int, message: str):
      upload_job_manager.update_job(
        job_id,
        status=step,
        step=step,
        progress=progress,
        message=message
      )

    await upsert_vectorstore_from_pdfs(
      upload_files,
      model_provider,
      progress_callback=report_progress
    )

    upload_job_manager.update_job(
      job_id,
      status="completed",
      step="completed",
      progress=100,
      message="Upload processing completed"
    )
  except Exception as e:
    logger.exception(f"Upload job failed: {job_id}")
    upload_job_manager.update_job(
      job_id,
      status="failed",
      step="failed",
      message="Upload processing failed",
      error=str(e)
    )
  finally:
    for upload_file in upload_files:
      try:
        upload_file.file.close()
      except Exception:
        pass


@router.get("/health", response_model=StandardAPIResponse)
def health_check():
  logger.debug("Health check requested")
  return StandardAPIResponse(
    status="success",
    data="ok",
    message="Service is healthy"
  )

@router.get("/llm", response_model=StandardAPIResponse)
async def get_llm_options():
  logger.debug("Fetching LLM providers.")
  return StandardAPIResponse(
    status="success",
    data=[provider.title() for provider in MODEL_OPTIONS.keys()]
  )

@router.get("/llm/{model_provider}", response_model=StandardAPIResponse)
async def get_llm_models(model_provider: str):
  model_provider = model_provider.lower()
  if model_provider not in MODEL_OPTIONS:
    logger.warning(f"Invalid model provider: {model_provider}")
    return StandardAPIResponse(status="error", message="Invalid model provider.")

  logger.debug(f"Fetching models for provider: {model_provider}")
  return StandardAPIResponse(
    status="success",
    data=MODEL_OPTIONS[model_provider]["models"]
  )

@router.post("/upload_jobs", response_model=StandardAPIResponse)
async def create_upload_job(
  files: list[UploadFile] = File(...),
  model_provider: str = Form(...),
  client_id: str = Form("default-client")
):
  try:
    model_provider = model_provider.lower()
    if model_provider not in MODEL_OPTIONS:
      return StandardAPIResponse(status="error", message="Invalid model provider.")

    if not client_id:
      return StandardAPIResponse(status="error", message="Missing client_id.")

    files_payload = []
    accepted_files = []
    for file in files:
      data = await file.read()
      files_payload.append({
        "filename": file.filename,
        "data": data
      })
      accepted_files.append(file.filename)

    logger.info(f"Accepted upload job request with {len(accepted_files)} file(s): {accepted_files}")
    job = upload_job_manager.create_job(client_id, model_provider, accepted_files)
    asyncio.create_task(run_upload_job(job["job_id"], model_provider, files_payload))

    return StandardAPIResponse(
      status="success",
      data={
        "job_id": job["job_id"],
        "status": job["status"],
        "step": job["step"],
        "progress": job["progress"],
        "accepted_files": accepted_files
      }
    )
  except ActiveUploadJobError as e:
    existing_job = upload_job_manager.get_job(e.job_id)
    return StandardAPIResponse(
      status="success",
      message="An upload job is already running for this session.",
      data=existing_job
    )
  except Exception as e:
    logger.exception("Error creating upload job")
    return StandardAPIResponse(status="error", message=str(e))

@router.get("/upload_jobs/{job_id}", response_model=StandardAPIResponse)
async def get_upload_job(job_id: str):
  try:
    job = upload_job_manager.get_job(job_id)
    if not job:
      return StandardAPIResponse(status="error", message="Upload job not found.")
    return StandardAPIResponse(status="success", data=job)
  except Exception as e:
    logger.exception("Error fetching upload job")
    return StandardAPIResponse(status="error", message=str(e))

@router.post("/upload_jobs/{job_id}/cancel", response_model=StandardAPIResponse)
async def cancel_upload_job(job_id: str):
  job = upload_job_manager.get_job(job_id)
  if not job:
    return StandardAPIResponse(status="error", message="Upload job not found.")
  if job["status"] not in RUNNING_UPLOAD_STATUSES:
    return StandardAPIResponse(status="error", message="Upload job is not running.")
  return StandardAPIResponse(status="error", message="Cancel is not implemented in phase 1.")

@router.post("/upload_and_process_pdfs", response_model=StandardAPIResponse)
async def upload_and_process_pdfs(
  files: list[UploadFile] = File(...),
  model_provider: str = Form(...)
):
  try:
    model_provider = model_provider.lower()
    if model_provider not in MODEL_OPTIONS:
      return StandardAPIResponse(status="error", message="Invalid model provider.")
    logger.info(f"Received {len(files)} files for model provider: {model_provider}")
    await upsert_vectorstore_from_pdfs(files, model_provider)
    logger.info("Files processed successfully")
    return StandardAPIResponse(status="success", data="PDFs processed successfully.")
  except Exception as e:
    logger.exception("Error while uploading and processing files")
    return StandardAPIResponse(status="error", message=str(e))

@router.get("/vector_store/count/{model_provider}", response_model=StandardAPIResponse)
async def get_vectorstore_count(model_provider: str):
  try:
    model_provider = model_provider.lower()
    logger.info(f"Getting collection count for provider: {model_provider}")
    count = get_collections_count(model_provider)
    return StandardAPIResponse(status="success", data=count)
  except Exception as e:
    logger.exception("Error getting collection count")
    return StandardAPIResponse(status="error", message=str(e))

@router.post("/vector_store/search", response_model=StandardAPIResponse)
async def get_vectorstore_search(request: SearchQueryRequest):
  try:
    model_provider = request.model_provider.lower()
    logger.info(f"Search requested with query: {request.query} for provider: {request.model_provider}")
    results = find_similar_chunks(
      model_provider,
      request.query,
      request.active_sources or None,
      request.top_k
    )
    return StandardAPIResponse(status="success", data=results)
  except Exception as e:
    logger.exception("Error during similarity search")
    return StandardAPIResponse(status="error", message=str(e))

@router.get("/vector_store/documents/{model_provider}", response_model=StandardAPIResponse)
async def get_vectorstore_documents(model_provider: str):
  try:
    model_provider = model_provider.lower()
    filenames = get_stored_documents(model_provider)
    return StandardAPIResponse(status="success", data=filenames)
  except Exception as e:
    logger.exception("Error getting stored documents")
    return StandardAPIResponse(status="error", message=str(e))

@router.delete("/vector_store/document", response_model=StandardAPIResponse)
async def delete_vectorstore_document(request: DeleteDocumentRequest):
  try:
    model_provider = request.model_provider.lower()
    delete_document_chunks(model_provider, request.filename)
    return StandardAPIResponse(status="success", data=f"Deleted {request.filename}")
  except Exception as e:
    logger.exception("Error deleting document chunks")
    return StandardAPIResponse(status="error", message=str(e))

@router.post("/chat", response_model=StandardAPIResponse)
async def chat(request: ChatRequest):
  try:
    message = request.message
    model_name = request.model_name
    model_provider = request.model_provider.lower()
    logger.debug(f"Chat request for model: {request.model_name} (provider: {request.model_provider})")

    if model_provider not in MODEL_OPTIONS:
      logger.warning("Invalid model provider.")
      return StandardAPIResponse(status="error", message="Invalid model provider.")
    if model_name not in MODEL_OPTIONS[model_provider]["models"]:
      logger.warning("Invalid model name.")
      return StandardAPIResponse(status="error", message="Invalid model name.")

    vectorstore = load_vectorstore(model_provider)
    chain = build_llm_chain(model_provider, model_name, vectorstore, request.active_sources or None)

    if not chain:
      logger.error("Failed to build LLM chain.")
      return StandardAPIResponse(status="error", message="Failed to create LLM chain.")

    lc_history = []
    for msg in request.chat_history:
      if msg.role == "human":
        lc_history.append(HumanMessage(content=msg.content))
      else:
        lc_history.append(AIMessage(content=msg.content))

    response = chain.invoke({"input": message, "chat_history": lc_history})["answer"]
    logger.debug("Chat response generated successfully")
    return StandardAPIResponse(status="success", data=response)
  except Exception as e:
    logger.exception("Chat endpoint encountered an error")
    return StandardAPIResponse(status="error", message=str(e))
