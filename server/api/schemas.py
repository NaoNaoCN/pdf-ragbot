from pydantic import BaseModel
from typing import Any, Optional, Literal


class SearchQueryRequest(BaseModel):
    model_provider: str
    query: str
    active_sources: list[str] = []
    top_k: int = 4

class ChatMessage(BaseModel):
    role: Literal["human", "ai"]
    content: str

class ChatRequest(BaseModel):
    model_provider: str
    model_name: str
    message: str
    chat_history: list[ChatMessage] = []
    active_sources: list[str] = []

class DeleteDocumentRequest(BaseModel):
    model_provider: str
    filename: str

class StandardAPIResponse(BaseModel):
    status: Literal["success", "error"]
    data: Optional[Any] = None
    message: Optional[str] = None
