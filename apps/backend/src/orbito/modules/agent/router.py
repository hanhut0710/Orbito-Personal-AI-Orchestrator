"""FastAPI REST + SSE router for the LangGraph + Google Gemini AI Agent (ADR-0004 & ADR-0005)."""

from __future__ import annotations

from fastapi import APIRouter, Request, status
from fastapi.responses import StreamingResponse

from orbito.modules.agent.runner import AgentRunManager
from orbito.modules.agent.schemas import (
    AgentDecisionRequest,
    AgentRunCreate,
    AgentRunStartResponse,
    AgentRunStateResponse,
    LLMHealthResponse,
)

router = APIRouter(prefix="/api/v1", tags=["agent"])


def _get_runner(request: Request) -> AgentRunManager:
    runner: AgentRunManager = request.app.state.agent_runner
    return runner


@router.get("/agent/llm/health", response_model=LLMHealthResponse)
async def llm_health(request: Request) -> LLMHealthResponse:
    return await _get_runner(request).check_llm_health()


@router.post(
    "/conversations/{conversation_id}/runs",
    response_model=AgentRunStartResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def start_agent_run(
    conversation_id: str,
    payload: AgentRunCreate,
    request: Request,
) -> AgentRunStartResponse:
    return await _get_runner(request).start_run(conversation_id, payload.prompt)


@router.get("/agent/runs/{run_id}", response_model=AgentRunStateResponse)
async def get_agent_run(run_id: str, request: Request) -> AgentRunStateResponse:
    return _get_runner(request).get_run_state(run_id)


@router.get("/agent/runs/{run_id}/events")
async def stream_agent_run_events(run_id: str, request: Request) -> StreamingResponse:
    runner = _get_runner(request)
    # Validate existence eagerly before opening stream headers.
    runner.get_run_state(run_id)
    return StreamingResponse(
        runner.stream_events(run_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


@router.post("/agent/runs/{run_id}/decision", response_model=AgentRunStateResponse)
async def submit_agent_decision(
    run_id: str,
    payload: AgentDecisionRequest,
    request: Request,
) -> AgentRunStateResponse:
    return await _get_runner(request).submit_decision(run_id, payload)


@router.post("/agent/runs/{run_id}/cancel", response_model=AgentRunStateResponse)
async def cancel_agent_run(run_id: str, request: Request) -> AgentRunStateResponse:
    return await _get_runner(request).cancel_run(run_id)
