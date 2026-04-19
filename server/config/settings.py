import os
from dotenv import load_dotenv


load_dotenv()

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")
GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
ANTHROPIC_BASE_URL = os.getenv("ANTHROPIC_BASE_URL")

TEMPFILE_UPLOAD_DIRECTORY = "./temp/uploaded_files"

MODEL_OPTIONS = {
  "groq": {
    "playground": "https://console.groq.com",
    "models": ["llama-3.1-8b-instant", "llama3-70b-8192"]
  },
  "gemini": {
    "playground": "https://ai.google.dev",
    "models": ["gemini-2.0-flash", "gemini-2.5-flash"]
  },
  "openai": {
    "playground": "https://platform.openai.com/playground",
    "models": ["gpt-5.4", "gpt-5.3-codex", "gpt-5.2", "gpt-4.1-mini"]
  },
  "anthropic": { # 新增
    "playground": "https://console.anthropic.com/",
    "models": ["claude-sonnet-4-6", "claude-opus-4-6", "claude-haiku-4-5-20251001"] # 根据第三方支持的模型填写
  }
}

VECTORSTORE_DIRECTORY = {
  key.lower(): f"./data/{key.lower()}_vector_store"
  for key in MODEL_OPTIONS.keys()
}
