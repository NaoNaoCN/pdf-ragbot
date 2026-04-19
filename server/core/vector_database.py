import asyncio
import os
import threading

from typing import List
from fastapi import UploadFile

from config.settings import GOOGLE_API_KEY, VECTORSTORE_DIRECTORY, MODEL_OPTIONS
from core.document_processor import save_uploaded_file, load_documents_from_paths, split_documents_to_chunks

from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_community.vectorstores import Chroma
from langchain_google_genai import GoogleGenerativeAIEmbeddings

from utils.logger import logger


EMBEDDING_CACHE = {}
VECTORSTORE_CACHE = {}
CACHE_LOCK = threading.RLock()


def _append_documents(vectorstore, chunks):
  vectorstore.add_documents(chunks)
  return vectorstore

def _create_vectorstore(persist_path: str, embedding, chunks):
  return Chroma.from_documents(documents=chunks, embedding=embedding, persist_directory=persist_path)


def invalidate_vectorstore_cache(model_provider: str):
  with CACHE_LOCK:
    removed = VECTORSTORE_CACHE.pop(model_provider, None)
  if removed is not None:
    logger.debug(f"Vectorstore cache invalidated for provider: {model_provider}")

def vectorstore_exists(persist_path: str) -> bool:
  exists = os.path.exists(persist_path) and bool(os.listdir(persist_path))
  logger.debug(f"Vectorstore exists at {persist_path}: {exists}")
  return exists

def get_embeddings(model_provider: str):
  with CACHE_LOCK:
    cached = EMBEDDING_CACHE.get(model_provider)
  if cached is not None:
    logger.debug(f"Embedding cache_hit for provider: {model_provider}")
    return cached

  logger.debug(f"Embedding cache_miss for provider: {model_provider}")
  if model_provider in {"groq", "anthropic", "openai"}:
    embedding = HuggingFaceEmbeddings(model_name="sentence-transformers/all-MiniLM-L12-v2")
  elif model_provider == "gemini":
    embedding = GoogleGenerativeAIEmbeddings(
      model="models/embedding-001",
      google_api_key=GOOGLE_API_KEY
    )
  else:
    logger.error(f"Unsupported LLM Provider: {model_provider}")
    raise ValueError(f"Unsupported LLM Provider: {model_provider}")

  with CACHE_LOCK:
    EMBEDDING_CACHE[model_provider] = embedding
  return embedding

def initialize_empty_vectorstores():
  logger.info("Initializing empty vectorstores...")
  for provider in MODEL_OPTIONS.keys():
    persist_path = VECTORSTORE_DIRECTORY[provider]
    os.makedirs(persist_path, exist_ok=True)
    logger.debug(f"Ensured vectorstore directory for {provider} at {persist_path}")

  logger.info("Vectorstore initialization complete.")

async def upsert_vectorstore_from_pdfs(
  uploaded_files: List[UploadFile],
  model_provider: str,
  progress_callback=None
):
  logger.debug(f"Upserting vectorstore for {model_provider}")

  def report(step: str, progress: int, message: str):
    if progress_callback:
      progress_callback(step, progress, message)

  report("saving", 10, "Saving uploaded files")
  file_paths = await save_uploaded_file(uploaded_files)
  report("parsing", 30, "Parsing PDFs")
  docs = await asyncio.to_thread(load_documents_from_paths, file_paths)
  report("splitting", 50, "Splitting documents into chunks")
  chunks = await asyncio.to_thread(split_documents_to_chunks, docs)
  source_filenames = {os.path.basename(path) for path in file_paths}
  chunk_filenames = {chunk.metadata.get("filename") for chunk in chunks if chunk.metadata.get("filename")}
  missing_filenames = sorted(source_filenames - chunk_filenames)
  if missing_filenames:
    logger.warning(
      f"These files produced no retrievable chunks (likely image-only/scanned PDFs): {missing_filenames}"
    )
  report("embedding", 70, "Preparing embeddings")
  embedding = await asyncio.to_thread(get_embeddings, model_provider)

  persist_path = VECTORSTORE_DIRECTORY[model_provider]
  report("indexing", 85, "Indexing chunks into vector store")

  if vectorstore_exists(persist_path):
    logger.debug("Appending to existing vectorstore...")
    vectorstore = load_vectorstore(model_provider)
    vectorstore = await asyncio.to_thread(_append_documents, vectorstore, chunks)
    logger.debug(f"Added {len(chunks)} chunks to existing vectorstore.")
  else:
    vectorstore = await asyncio.to_thread(_create_vectorstore, persist_path, embedding, chunks)
    with CACHE_LOCK:
      VECTORSTORE_CACHE[model_provider] = vectorstore
    logger.debug(f"Created new vectorstore with {len(chunks)} chunks.")

  report("completed", 100, "Upload processing completed")
  return vectorstore

def load_vectorstore(model_provider: str):
  with CACHE_LOCK:
    cached = VECTORSTORE_CACHE.get(model_provider)
  if cached is not None:
    logger.debug(f"Vectorstore cache_hit for provider: {model_provider}")
    return cached

  persist_path = VECTORSTORE_DIRECTORY[model_provider]
  logger.debug(f"Vectorstore cache_miss for provider: {model_provider}; loading from {persist_path}")

  if vectorstore_exists(persist_path):
    logger.debug(f"Loading existing vectorstore for provider: {model_provider}")
    vectorstore = Chroma(persist_directory=persist_path, embedding_function=get_embeddings(model_provider))
    with CACHE_LOCK:
      VECTORSTORE_CACHE[model_provider] = vectorstore
    return vectorstore

  logger.debug(f"VectorStore not found for provider: {model_provider}")
  raise ValueError(f"VectorStore not found for provider: {model_provider}")

def get_stored_documents(model_provider: str) -> list[str]:
  vectorstore = load_vectorstore(model_provider)
  results = vectorstore._collection.get(include=["metadatas"])
  filenames = {m.get("filename") for m in results["metadatas"] if m.get("filename")}
  return sorted(filenames)

def delete_document_chunks(model_provider: str, filename: str):
  vectorstore = load_vectorstore(model_provider)
  vectorstore._collection.delete(where={"filename": filename})
  logger.debug(f"Deleted chunks for {filename} from {model_provider} vectorstore")
  invalidate_vectorstore_cache(model_provider)

def get_collections_count(model_provider: str):
  logger.debug(f"Getting collection count for provider: {model_provider}")
  vectorstore = load_vectorstore(model_provider)
  return vectorstore._collection.count()

def find_similar_chunks(
  model_provider: str,
  query: str,
  active_sources: list[str] | None = None,
  top_k: int = 4
):
  logger.debug(f"Searching for similar chunks for provider: {model_provider}")
  vectorstore = load_vectorstore(model_provider)
  k = max(1, min(20, int(top_k)))
  search_kwargs = {"k": k}
  if active_sources:
    search_kwargs["filter"] = {"filename": {"$in": active_sources}}
  return vectorstore.similarity_search(query, **search_kwargs)
