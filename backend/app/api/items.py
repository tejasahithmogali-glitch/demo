"""Menu item CRUD (soft delete via is_active)."""

from fastapi import APIRouter, Response, status
from sqlalchemy import func, select

from app.api.deps import CurrentUser, DbSession, ManagerUser
from app.core.exceptions import ConflictError, InvalidInputError, NotFoundError
from app.models import MenuItem
from app.schemas import ItemCreate, ItemOut, ItemUpdate

router = APIRouter(prefix="/items", tags=["items"])


@router.get("", response_model=list[ItemOut])
def list_items(
    db: DbSession, _: CurrentUser, include_inactive: bool = False
) -> list[MenuItem]:
    stmt = select(MenuItem).order_by(MenuItem.id)
    if not include_inactive:
        stmt = stmt.where(MenuItem.is_active.is_(True))
    return list(db.scalars(stmt))


@router.post("", response_model=ItemOut, status_code=status.HTTP_201_CREATED)
def create_item(payload: ItemCreate, db: DbSession, _: ManagerUser) -> MenuItem:
    existing = db.scalar(
        select(MenuItem).where(func.lower(MenuItem.name) == payload.name.lower())
    )
    if existing is not None:
        raise ConflictError(f"Menu item '{payload.name}' already exists")
    item = MenuItem(**payload.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.patch("/{item_id}", response_model=ItemOut)
def update_item(
    item_id: int, payload: ItemUpdate, db: DbSession, _: ManagerUser
) -> MenuItem:
    item = db.get(MenuItem, item_id)
    if item is None:
        raise NotFoundError(f"Menu item {item_id} not found")

    updates = payload.model_dump(exclude_unset=True)
    for field in ("name", "category", "unit", "is_active"):
        if field in updates and updates[field] is None:
            raise InvalidInputError(f"{field} cannot be null")

    new_name = updates.get("name")
    if new_name is not None and new_name.lower() != item.name.lower():
        clash = db.scalar(
            select(MenuItem).where(
                func.lower(MenuItem.name) == new_name.lower(), MenuItem.id != item.id
            )
        )
        if clash is not None:
            raise ConflictError(f"Menu item '{new_name}' already exists")

    for field, value in updates.items():
        setattr(item, field, value)
    db.commit()
    db.refresh(item)
    return item


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_item(item_id: int, db: DbSession, _: ManagerUser) -> Response:
    item = db.get(MenuItem, item_id)
    if item is None:
        raise NotFoundError(f"Menu item {item_id} not found")
    item.is_active = False
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
