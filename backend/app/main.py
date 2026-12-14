"""FastAPI entrypoint for the Local Philosophy AI Chat backend."""

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .database import (
    conversation_exists,
    delete_conversation,
    get_conversation,
    get_recent_context_messages,
    init_db,
    list_conversations,
    save_turn,
)
from .llm_client import LocalLLMClient, LocalLLMServiceError, create_local_llm_client
from .prompts import build_ollama_messages
from .schemas import (
    ChatRequest,
    ChatResponse,
    ConversationDetail,
    ConversationSummary,
    HealthResponse,
    MessageOut,
)

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""

    @asynccontextmanager
    async def lifespan(application: FastAPI):
        init_db(settings.resolved_database_path)
        application.state.llm_client = create_local_llm_client(settings)
        yield

    application = FastAPI(
        title="Sophia — Local Philosophy AI Chat API",
        description=(
            "FastAPI backend connecting a React chat UI to a strictly local inference "
            "backend (Canonical Ubuntu Inference Snap or local Ollama) with SQLite "
            "persistence and Socratic persona enforcement."
        ),
        version="1.1.0",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    @application.get("/health", response_model=HealthResponse, tags=["System"])
    async def health_check() -> HealthResponse:
        """Report API health and active local inference server reachability."""
        client: LocalLLMClient = application.state.llm_client
        reachable = await client.is_reachable()
        return HealthResponse(
            status="ok",
            provider=client.provider_name,
            llm_url=client.base_url,
            model=client.model,
            reachable=reachable,
            database_path=str(settings.resolved_database_path),
        )

    @application.post("/chat", response_model=ChatResponse, tags=["Chat"])
    async def chat_endpoint(payload: ChatRequest) -> ChatResponse:
        """Process a user prompt using the enforced system prompt, last N turns, and local LLM."""
        db_path = settings.resolved_database_path

        if payload.conversation_id is not None and not conversation_exists(
            db_path, payload.conversation_id
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Conversation '{payload.conversation_id}' was not found.",
            )

        recent_history = (
            get_recent_context_messages(
                db_path,
                payload.conversation_id,
                max_turns=settings.max_context_turns,
            )
            if payload.conversation_id is not None
            else []
        )

        formatted_messages = build_ollama_messages(
            history=recent_history,
            user_message=payload.message,
        )

        client: LocalLLMClient = application.state.llm_client
        try:
            reply = await client.chat(formatted_messages)
        except LocalLLMServiceError as exc:
            logger.warning("Local LLM call failed (%s): %s", client.provider_name, exc.message)
            raise HTTPException(
                status_code=exc.status_code,
                detail=exc.message,
            ) from exc

        conversation_id, title = save_turn(
            db_path=db_path,
            conversation_id=payload.conversation_id,
            user_message=payload.message,
            assistant_message=reply,
        )
        conversation = get_conversation(db_path, conversation_id)
        if conversation is None:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to reload persisted conversation.",
            )

        return ChatResponse(
            conversation_id=conversation_id,
            title=title,
            reply=reply,
            model=client.model,
            context_turns_used=len(recent_history) // 2,
            history=[MessageOut(**msg) for msg in conversation["messages"]],
        )

    @application.get(
        "/conversations",
        response_model=list[ConversationSummary],
        tags=["Conversations"],
    )
    async def get_conversations_endpoint() -> list[ConversationSummary]:
        """List saved conversations ordered by latest activity."""
        rows = list_conversations(settings.resolved_database_path)
        return [ConversationSummary(**row) for row in rows]

    @application.get(
        "/conversations/{conversation_id}",
        response_model=ConversationDetail,
        tags=["Conversations"],
    )
    async def get_conversation_detail_endpoint(conversation_id: str) -> ConversationDetail:
        """Fetch a saved conversation and its complete message history."""
        conversation = get_conversation(settings.resolved_database_path, conversation_id)
        if conversation is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Conversation '{conversation_id}' was not found.",
            )
        return ConversationDetail(
            id=conversation["id"],
            title=conversation["title"],
            created_at=conversation["created_at"],
            updated_at=conversation["updated_at"],
            messages=[MessageOut(**msg) for msg in conversation["messages"]],
        )

    @application.delete(
        "/conversations/{conversation_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["Conversations"],
    )
    async def delete_conversation_endpoint(conversation_id: str) -> None:
        """Delete a conversation and all of its persisted messages."""
        deleted = delete_conversation(settings.resolved_database_path, conversation_id)
        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Conversation '{conversation_id}' was not found.",
            )

    return application


app = create_app()
