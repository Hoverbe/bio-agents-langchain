"""FastAPI entrypoint exposing the Bio-Agent via HTTP."""

from __future__ import annotations

import json
import sys
from typing import Any, Dict, Iterator, Optional, List

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from loguru import logger
from pydantic import BaseModel, Field

from agents.bio_agent import BioAgent

logger.add(
    sys.stderr,
    level="INFO",
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <4}</level> | <cyan>using_function:{function}</cyan> | <cyan>{file}:{line}</cyan> | <level>{message}</level>",
    colorize=True,
)


logger.add(
    sink=sys.stderr,
    level="ERROR",
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <4}</level> | <cyan>using_function:{function}</cyan> | <cyan>{file}:{line}</cyan> | <level>{message}</level>",
    colorize=True,
)


class ChatRequest(BaseModel):
    """Payload for sending a chat message."""

    username: str = Field(..., description="Username of the user")
    message: str = Field(..., description="Message content")


class ChatResponse(BaseModel):
    """HTTP response for chat messages."""

    response: str = Field(..., description="Agent response")


class TaskItem(BaseModel):
    """Individual task item in the task list."""

    id: int = Field(..., description="Task ID")
    step: int = Field(..., description="Step number")
    agent: str = Field(..., description="Agent name")
    task_description: str = Field(..., description="Task description")
    status: str = Field(default="pending", description="Task status: pending, in_progress, completed, error")
    result: Optional[str] = Field(default=None, description="Task result/summary")
    dependency: Optional[int] = Field(default=None, description="Dependency step ID")


class ResearchRequest(BaseModel):
    """Payload for triggering a research run."""

    username: str = Field(..., description="Username of the user")
    topic: str = Field(..., description="Research topic supplied by the user")
    history: Optional[List[Dict[str, str]]] = Field(
        default=None,
        description="Conversation history as a list of {'role': ..., 'content': ...}"
    )


class ResearchResponse(BaseModel):
    """HTTP response containing the generated report and structured tasks."""

    report_markdown: str = Field(
        ..., description="Markdown-formatted research report including sections"
    )
    todo_items: list[TaskItem] = Field(
        default_factory=list,
        description="Structured TODO items with summaries and sources",
    )


def create_app() -> FastAPI:
    app = FastAPI(title="Bio-Agent - 一阳生生物科技智能助手")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.on_event("startup")
    def log_startup_configuration() -> None:
        logger.info("Bio-Agent service started successfully")
        # 启动时初始化 BioAgent 单例，避免每次请求重复注册工具
        app.state.bio_agent = BioAgent()
        logger.info("Bio-Agent 单例初始化完成")

    @app.get("/healthz")
    def health_check() -> Dict[str, str]:
        return {"status": "ok"}

    @app.post("/chat", response_model=ChatResponse)
    def chat(payload: ChatRequest) -> ChatResponse:
        try:
            response = app.state.bio_agent.chat(payload.username, payload.message)
            return ChatResponse(response=response)
        except Exception as exc:
            logger.exception("Chat failed")
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @app.post("/research/stream")
    def stream_research(payload: ResearchRequest) -> StreamingResponse:

        def event_iterator() -> Iterator[str]:
            try:
                for event in app.state.bio_agent.run_research_stream(payload.username, payload.topic, payload.history):
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
            except Exception as exc:
                logger.exception("Streaming research failed")
                error_payload = {"type": "error", "detail": str(exc)}
                yield f"data: {json.dumps(error_payload, ensure_ascii=False)}\n\n"

        return StreamingResponse(
            event_iterator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
            },
        )

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )