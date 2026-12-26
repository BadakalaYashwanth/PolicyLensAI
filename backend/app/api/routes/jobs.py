"""Job status endpoint."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.exceptions import not_found
from app.database.models.analysis_job import AnalysisJob
from app.database.models.user import User
from app.database.session import get_db
from app.schemas.job import JobPublic

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("/{job_id}", response_model=JobPublic)
async def get_job(
    job_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    job = await db.scalar(
        select(AnalysisJob).where(
            AnalysisJob.id == job_id, AnalysisJob.owner_id == current_user.id
        )
    )
    if job is None:
        raise not_found("Job")
    return JobPublic.model_validate(job)
