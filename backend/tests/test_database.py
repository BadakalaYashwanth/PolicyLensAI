"""Database-level tests: constraints, relationships, status persistence."""

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.database.models.analysis import Analysis
from app.database.models.analysis_job import AnalysisJob
from app.database.models.document import Document
from app.database.models.user import User
from app.database.session import async_session
from tests.conftest import register_user, upload_pdf


async def test_unique_email_constraint(client):
    user = await register_user(client)
    async with async_session() as db:
        db.add(User(email=user["email"], password_hash="x"))
        with pytest.raises(IntegrityError):
            await db.commit()


async def test_document_owner_relationship_and_status_persistence(client):
    user = await register_user(client)
    uploaded = await upload_pdf(client, user["headers"], tag="dbrel1")

    async with async_session() as db:
        doc = await db.get(Document, uploaded["document_id"])
        assert doc.owner_id == user["user_id"]
        assert doc.processing_status == "uploaded"
        owner = await db.get(User, user["user_id"])
        assert owner.email == user["email"]

    resp = await client.post(
        f"/api/v1/documents/{uploaded['document_id']}/analyse", headers=user["headers"]
    )
    assert resp.status_code == 202

    import asyncio

    for _ in range(30):
        async with async_session() as db:
            doc = await db.get(Document, uploaded["document_id"])
            if doc.processing_status == "completed":
                break
        await asyncio.sleep(0.5)

    async with async_session() as db:
        doc = await db.get(Document, uploaded["document_id"])
        assert doc.processing_status == "completed"
        analyses = list(
            await db.scalars(select(Analysis).where(Analysis.document_id == doc.id))
        )
        assert len(analyses) == 1
        jobs = list(
            await db.scalars(select(AnalysisJob).where(AnalysisJob.analysis_id == analyses[0].id))
        )
        assert len(jobs) == 1 and jobs[0].job_status == "completed"
        assert analyses[0].overview is not None  # structured-empty, keys present
        assert set(analyses[0].overview.keys()) >= {"insurer", "sum_insured", "premium"}
