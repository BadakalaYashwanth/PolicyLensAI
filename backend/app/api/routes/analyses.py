"""Analysis endpoints: detail, history list."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.database.models.user import User
from app.database.session import get_db
from app.schemas.analysis import AnalysisHistoryItem, AnalysisPublic
from app.services import analysis_service

router = APIRouter(prefix="/analyses", tags=["analyses"])


@router.get("", response_model=list[AnalysisHistoryItem])
async def list_analyses(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return await analysis_service.list_history(db, owner_id=current_user.id)


@router.get("/{analysis_id}", response_model=AnalysisPublic)
async def get_analysis(
    analysis_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    analysis = await analysis_service.get_owned_analysis(
        db, analysis_id=analysis_id, owner_id=current_user.id
    )
    return AnalysisPublic.model_validate(analysis)
