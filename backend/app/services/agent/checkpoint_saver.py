"""Async LangGraph checkpointer backed by the application's own database.

Implements the BaseCheckpointSaver protocol (aget_tuple / aput /
aput_writes / alist / adelete_thread) with tables in the SAME database
as the rest of PolicyLens — no separate checkpoint database. Thread ids
are namespaced by user (`user:{user_id}:…`) at the runner layer; API
routes additionally owner-check the AgentRun row before any access.

Serialization uses LangGraph's JsonPlusSerializer (msgpack), storing
the typed (type, bytes) pairs verbatim.
"""

import logging
from collections.abc import AsyncIterator, Sequence
from typing import Any

from langgraph.checkpoint.base import (
    BaseCheckpointSaver,
    Checkpoint,
    CheckpointMetadata,
    CheckpointTuple,
    ChannelVersions,
    get_checkpoint_id,
    get_checkpoint_metadata,
)
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langchain_core.runnables import RunnableConfig
from sqlalchemy import delete, select

from app.database.models.agent_run import AgentCheckpoint, AgentCheckpointWrite
from app.database.session import async_session

try:  # special channel write indices (error/resume channels collapse to one slot)
    from langgraph.checkpoint.base import WRITES_IDX_MAP
except Exception:  # noqa: BLE001
    WRITES_IDX_MAP: dict[str, int] = {}

logger = logging.getLogger("policylens.agent.checkpoint")


class SqlAlchemyCheckpointSaver(BaseCheckpointSaver):
    """Stores checkpoints in agent_checkpoints / agent_checkpoint_writes."""

    def __init__(self, serde: JsonPlusSerializer | None = None):
        super().__init__(serde=serde or JsonPlusSerializer())

    # -- helpers ------------------------------------------------------
    def _tuple_from_rows(self, row: AgentCheckpoint, writes: list[AgentCheckpointWrite]) -> CheckpointTuple:
        checkpoint = self.serde.loads_typed((row.checkpoint_type, bytes(row.checkpoint_blob)))
        metadata = self.serde.loads_typed((row.metadata_type, bytes(row.metadata_blob)))
        thread_id, ns = row.thread_id, row.checkpoint_ns
        return CheckpointTuple(
            config={"configurable": {
                "thread_id": thread_id,
                "checkpoint_ns": ns,
                "checkpoint_id": row.checkpoint_id,
            }},
            checkpoint=checkpoint,
            metadata=metadata,
            parent_config=(
                {"configurable": {
                    "thread_id": thread_id,
                    "checkpoint_ns": ns,
                    "checkpoint_id": row.parent_checkpoint_id,
                }}
                if row.parent_checkpoint_id
                else None
            ),
            pending_writes=[
                (w.task_id, w.channel, self.serde.loads_typed((w.write_type, bytes(w.write_blob))))
                for w in writes
            ],
        )

    async def _pending_writes(self, db, thread_id: str, ns: str, checkpoint_id: str) -> list[AgentCheckpointWrite]:
        rows = list(
            (
                await db.scalars(
                    select(AgentCheckpointWrite)
                    .where(
                        AgentCheckpointWrite.thread_id == thread_id,
                        AgentCheckpointWrite.checkpoint_ns == ns,
                        AgentCheckpointWrite.checkpoint_id == checkpoint_id,
                    )
                    .order_by(
                        AgentCheckpointWrite.task_path,
                        AgentCheckpointWrite.task_id,
                        AgentCheckpointWrite.write_index,
                    )
                )
            ).all()
        )
        return rows

    # -- protocol -----------------------------------------------------
    async def aget_tuple(self, config: RunnableConfig) -> CheckpointTuple | None:
        thread_id = config["configurable"]["thread_id"]
        ns = config["configurable"].get("checkpoint_ns", "")
        checkpoint_id = get_checkpoint_id(config)
        async with async_session() as db:
            stmt = (
                select(AgentCheckpoint)
                .where(
                    AgentCheckpoint.thread_id == thread_id,
                    AgentCheckpoint.checkpoint_ns == ns,
                )
                .order_by(AgentCheckpoint.created_at.desc(), AgentCheckpoint.id.desc())
            )
            if checkpoint_id:
                stmt = stmt.where(AgentCheckpoint.checkpoint_id == checkpoint_id)
            row = (await db.scalars(stmt.limit(1))).first()
            if row is None:
                return None
            writes = await self._pending_writes(db, thread_id, ns, row.checkpoint_id)
            return self._tuple_from_rows(row, writes)

    async def aput(
        self,
        config: RunnableConfig,
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: ChannelVersions,
    ) -> RunnableConfig:
        thread_id = config["configurable"]["thread_id"]
        ns = config["configurable"].get("checkpoint_ns", "")
        parent_id = config["configurable"].get("checkpoint_id")
        cp_type, cp_blob = self.serde.dumps_typed(checkpoint)
        md_type, md_blob = self.serde.dumps_typed(get_checkpoint_metadata(config, metadata))
        async with async_session() as db:
            existing = await db.scalar(
                select(AgentCheckpoint).where(
                    AgentCheckpoint.thread_id == thread_id,
                    AgentCheckpoint.checkpoint_ns == ns,
                    AgentCheckpoint.checkpoint_id == checkpoint["id"],
                )
            )
            if existing is None:
                db.add(AgentCheckpoint(
                    thread_id=thread_id,
                    checkpoint_ns=ns,
                    checkpoint_id=checkpoint["id"],
                    parent_checkpoint_id=parent_id,
                    checkpoint_type=cp_type,
                    checkpoint_blob=cp_blob,
                    metadata_type=md_type,
                    metadata_blob=md_blob,
                ))
                await db.commit()
        return {"configurable": {
            "thread_id": thread_id,
            "checkpoint_ns": ns,
            "checkpoint_id": checkpoint["id"],
        }}

    async def aput_writes(
        self,
        config: RunnableConfig,
        writes: Sequence[tuple[str, Any]],
        task_id: str,
        task_path: str = "",
    ) -> None:
        thread_id = config["configurable"]["thread_id"]
        ns = config["configurable"].get("checkpoint_ns", "")
        checkpoint_id = config["configurable"]["checkpoint_id"]
        async with async_session() as db:
            for idx, (channel, value) in enumerate(writes):
                write_index = WRITES_IDX_MAP.get(channel, idx)
                if write_index >= 0:
                    existing = await db.scalar(
                        select(AgentCheckpointWrite).where(
                            AgentCheckpointWrite.thread_id == thread_id,
                            AgentCheckpointWrite.checkpoint_ns == ns,
                            AgentCheckpointWrite.checkpoint_id == checkpoint_id,
                            AgentCheckpointWrite.task_id == task_id,
                            AgentCheckpointWrite.write_index == write_index,
                        )
                    )
                    if existing is not None:
                        continue
                w_type, w_blob = self.serde.dumps_typed(value)
                db.add(AgentCheckpointWrite(
                    thread_id=thread_id,
                    checkpoint_ns=ns,
                    checkpoint_id=checkpoint_id,
                    task_id=task_id,
                    task_path=task_path,
                    channel=channel,
                    write_index=write_index,
                    write_type=w_type,
                    write_blob=w_blob,
                ))
            await db.commit()

    async def alist(
        self,
        config: RunnableConfig | None,
        *,
        filter: dict[str, Any] | None = None,
        before: RunnableConfig | None = None,
        limit: int | None = None,
    ) -> AsyncIterator[CheckpointTuple]:
        if config is None:
            return
        thread_id = config["configurable"]["thread_id"]
        ns = config["configurable"].get("checkpoint_ns", "")
        before_id = get_checkpoint_id(before) if before else None
        async with async_session() as db:
            stmt = (
                select(AgentCheckpoint)
                .where(
                    AgentCheckpoint.thread_id == thread_id,
                    AgentCheckpoint.checkpoint_ns == ns,
                )
                .order_by(AgentCheckpoint.created_at.desc(), AgentCheckpoint.id.desc())
            )
            rows = list((await db.scalars(stmt)).all())
            # `before` cursor: stop when reaching that checkpoint
            seen: list[AgentCheckpoint] = []
            for r in rows:
                if before_id and r.checkpoint_id == before_id:
                    break
                seen.append(r)
            if limit is not None:
                seen = seen[:limit]
            tuples = []
            for row in seen:
                writes = await self._pending_writes(db, thread_id, ns, row.checkpoint_id)
                t = self._tuple_from_rows(row, writes)
                if filter and not all(t.metadata.get(k) == v for k, v in filter.items()):
                    continue
                tuples.append(t)
        for t in tuples:
            yield t

    async def adelete_thread(self, thread_id: str) -> None:
        async with async_session() as db:
            await db.execute(
                delete(AgentCheckpointWrite).where(AgentCheckpointWrite.thread_id == thread_id)
            )
            await db.execute(
                delete(AgentCheckpoint).where(AgentCheckpoint.thread_id == thread_id)
            )
            await db.commit()
