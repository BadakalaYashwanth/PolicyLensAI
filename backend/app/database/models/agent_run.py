"""AgentRun + LangGraph checkpoint storage (Step 9).

`agent_runs` is the user-visible run record (status, stage events).
`agent_checkpoints` / `agent_checkpoint_writes` back the custom
LangGraph checkpointer and live in the SAME database as the rest of the
application (no separate checkpoint database).
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, LargeBinary, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, GUID, new_uuid, utcnow

RUN_STATUSES = ("queued", "running", "completed", "failed", "interrupted")
GRAPH_ANALYSIS = "analysis"
GRAPH_ASSISTANT = "assistant"


class AgentRun(Base):
    __tablename__ = "agent_runs"

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("users.id"), nullable=False, index=True
    )
    document_id: Mapped[str] = mapped_column(
        GUID, ForeignKey("documents.id"), nullable=False, index=True
    )
    analysis_id: Mapped[str | None] = mapped_column(
        GUID, ForeignKey("analyses.id"), nullable=True, index=True
    )
    conversation_id: Mapped[str | None] = mapped_column(
        GUID, ForeignKey("assistant_conversations.id"), nullable=True, index=True
    )
    graph_name: Mapped[str] = mapped_column(String(40), nullable=False, default=GRAPH_ANALYSIS)
    request_type: Mapped[str] = mapped_column(String(60), nullable=False, default="analyze")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued", index=True)
    current_stage: Mapped[str | None] = mapped_column(String(80), nullable=True)
    # Safe, user-facing error summary (never stack traces / internals).
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    reused_existing: Mapped[bool] = mapped_column(nullable=False, default=False)
    # Structured node events: [{node, label, status, duration_ms, retries, at, detail}]
    events_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AgentCheckpoint(Base):
    """One LangGraph checkpoint (serde-typed blob from JsonPlusSerializer)."""

    __tablename__ = "agent_checkpoints"
    __table_args__ = (
        UniqueConstraint("thread_id", "checkpoint_ns", "checkpoint_id", name="uq_agent_checkpoint"),
    )

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=new_uuid)
    thread_id: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    checkpoint_ns: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    checkpoint_id: Mapped[str] = mapped_column(String(200), nullable=False)
    parent_checkpoint_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    checkpoint_type: Mapped[str] = mapped_column(String(100), nullable=False)
    checkpoint_blob: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    metadata_type: Mapped[str] = mapped_column(String(100), nullable=False)
    metadata_blob: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class AgentCheckpointWrite(Base):
    """One pending write inside a checkpoint (task output channel value)."""

    __tablename__ = "agent_checkpoint_writes"

    id: Mapped[str] = mapped_column(GUID, primary_key=True, default=new_uuid)
    thread_id: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    checkpoint_ns: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    checkpoint_id: Mapped[str] = mapped_column(String(200), nullable=False)
    task_id: Mapped[str] = mapped_column(String(200), nullable=False)
    task_path: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    channel: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    write_index: Mapped[int] = mapped_column(nullable=False, default=0)
    write_type: Mapped[str] = mapped_column(String(100), nullable=False)
    write_blob: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
