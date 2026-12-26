"""Model registry: list evaluated model versions, trigger a baseline retrain."""

from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import AdminUser, DbSession
from app.ml.backtest import retrain_baseline
from app.models import ModelVersion
from app.schemas import ModelVersionOut

router = APIRouter(prefix="/models", tags=["models"])


@router.get("", response_model=list[ModelVersionOut])
def list_models(db: DbSession, _: AdminUser) -> list[ModelVersion]:
    return list(
        db.scalars(
            select(ModelVersion).order_by(ModelVersion.created_at.desc(), ModelVersion.id.desc())
        )
    )


@router.post("/retrain", response_model=ModelVersionOut)
def retrain(db: DbSession, _: AdminUser) -> ModelVersion:
    return retrain_baseline(db)
