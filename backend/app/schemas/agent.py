"""Step 9 agent API schemas.

Public run view only — LangGraph checkpoint state is never exposed.
Stage list is derived server-side from recorded node events.
"""

from pydantic import BaseModel, Field


class AgentStageOut(BaseModel):
    key: str
    label: str
    state: str  # pending | running | completed | failed


class AgentEventOut(BaseModel):
    node: str
    label: str
    status: str  # completed | failed
    duration_ms: int | None = None
    retries: int = 0


class AgentRunOut(BaseModel):
    run_id: str
    status: str  # queued | running | completed | failed | interrupted
    graph_name: str
    request_type: str
    document_id: str
    analysis_id: str | None = None
    conversation_id: str | None = None
    current_stage: str | None = None
    reused_existing: bool = False
    error_message: str | None = None
    stages: list[AgentStageOut] = Field(default_factory=list)
    events: list[AgentEventOut] = Field(default_factory=list)
    created_at: str | None = None
    started_at: str | None = None
    finished_at: str | None = None
