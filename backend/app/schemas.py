"""Pydantic schemas for request validation and API responses."""

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ChatRequest(BaseModel):
    """Payload accepted by POST /chat. Extra fields are rejected to protect persona integrity."""

    model_config = ConfigDict(extra="forbid")

    message: str = Field(..., min_length=1, max_length=8000, description="User message text.")
    conversation_id: str | None = Field(
        default=None,
        min_length=1,
        max_length=128,
        description="Existing conversation ID, or omitted/null to start a new conversation.",
    )

    @field_validator("message")
    @classmethod
    def strip_and_require_non_empty(cls, value: str) -> str:
        """Ensure user messages contain non-whitespace content."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Message cannot be empty or whitespace only.")
        return cleaned


class MessageOut(BaseModel):
    """Serialized conversation message returned by history endpoints."""

    id: int
    role: str
    content: str
    created_at: str


class ChatResponse(BaseModel):
    """Response returned by POST /chat."""

    conversation_id: str
    title: str
    reply: str
    model: str
    context_turns_used: int
    history: list[MessageOut]


class ConversationSummary(BaseModel):
    """Summary metadata for a saved conversation."""

    id: str
    title: str
    created_at: str
    updated_at: str
    message_count: int


class ConversationDetail(BaseModel):
    """Full conversation record including all persisted messages."""

    id: str
    title: str
    created_at: str
    updated_at: str
    messages: list[MessageOut]


class HealthResponse(BaseModel):
    """Health check response reporting backend and active local LLM reachability."""

    status: str
    provider: str
    llm_url: str
    model: str
    reachable: bool
    database_path: str
