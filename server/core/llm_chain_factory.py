from config.settings import (
  OPENAI_API_KEY,
  OPENAI_BASE_URL,
  GROQ_API_KEY,
  GOOGLE_API_KEY,
  ANTHROPIC_API_KEY,
  ANTHROPIC_BASE_URL
)

from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_classic.chains.retrieval import create_retrieval_chain
from langchain_classic.chains.combine_documents import create_stuff_documents_chain
from langchain_classic.chains import create_history_aware_retriever

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from langchain_anthropic import ChatAnthropic
from langchain_openai import ChatOpenAI

from utils.logger import logger


def get_contextualize_prompt():
  return ChatPromptTemplate.from_messages([
    ("system", "Given a chat history and the latest user question which might reference context in the chat history, formulate a standalone question which can be understood without the chat history. Do NOT answer the question, just reformulate it if needed and otherwise return it as is."),
    MessagesPlaceholder("chat_history"),
    ("human", "{input}")
  ])

def get_qa_prompt():
  return ChatPromptTemplate.from_messages([
    ("system", "Answer as detailed as possible using the context below. If unknown, say 'I don't know.'.\n\nContext:\n{context}"),
    MessagesPlaceholder("chat_history"),
    ("human", "{input}")
  ])

def get_llm(model_provider: str, model: str):
  logger.debug(f"Initializing LLM for {model_provider} - {model}")
  if model_provider == "openai":
    kwargs = {
      "model": model,
      "api_key": OPENAI_API_KEY
    }
    if OPENAI_BASE_URL:
      kwargs["base_url"] = OPENAI_BASE_URL
    return ChatOpenAI(**kwargs)
  elif model_provider == "groq":
    return ChatGroq(model=model, api_key=GROQ_API_KEY)
  elif model_provider == "gemini":
    return ChatGoogleGenerativeAI(model=model, api_key=GOOGLE_API_KEY)
  elif model_provider == "anthropic":
    return ChatAnthropic(
        model=model,
        api_key=ANTHROPIC_API_KEY,
        base_url=ANTHROPIC_BASE_URL
    )
  else:
    logger.error(f"Unsupported LLM Provider: {model_provider}")
    raise ValueError(f"Unsupported LLM Provider: {model_provider}")

def build_llm_chain(model_provider: str, model: str, vectorstore, active_sources=None):
  logger.debug(f"Building LLM chain for provider: {model_provider}, model: {model}")
  llm = get_llm(model_provider, model)
  search_kwargs = {"k": 3}
  if active_sources:
    search_kwargs["filter"] = {"filename": {"$in": active_sources}}
  retriever = vectorstore.as_retriever(search_kwargs=search_kwargs)

  history_aware_retriever = create_history_aware_retriever(llm, retriever, get_contextualize_prompt())
  return create_retrieval_chain(
    history_aware_retriever,
    create_stuff_documents_chain(llm, prompt=get_qa_prompt())
  )
