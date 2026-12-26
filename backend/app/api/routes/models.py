"""Model metadata endpoint (Step 5): GET /models.

Returns public-safe metadata only — no internal paths, no secrets.
Authenticated (consistent with all other PolicyLens endpoints).
"""

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.database.models.user import User
from app.schemas.ml_results import ModelInfoOut
from ml.inference.service import get_model_metadata

router = APIRouter(tags=["models"])


@router.get("/models", response_model=ModelInfoOut)
async def list_models(current_user: User = Depends(get_current_user)):
    return ModelInfoOut(**get_model_metadata())
