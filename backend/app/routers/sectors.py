from fastapi import APIRouter, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.accounts import audit
from app.deps import Admin, CurrentUser, Db
from app.models import CompanySector, Sector
from app.normalize import normalize_name
from app.schemas import SectorIn, SectorOut, SectorUpdate, SectorWithCount

router = APIRouter(prefix="/sectors", tags=["sectors"])

DUPLICATE = "A sector with this name already exists"


@router.get("", response_model=list[SectorWithCount])
def list_sectors(db: Db, _: CurrentUser) -> list[SectorWithCount]:
    counts = (
        select(CompanySector.sector_id, func.count().label("n"))
        .where(CompanySector.is_primary)
        .group_by(CompanySector.sector_id)
        .subquery()
    )
    rows = db.execute(
        select(Sector, func.coalesce(counts.c.n, 0))
        .outerjoin(counts, counts.c.sector_id == Sector.id)
        .order_by(Sector.position, Sector.id)
    )
    return [
        SectorWithCount(**SectorOut.model_validate(sector).model_dump(), company_count=count)
        for sector, count in rows
    ]


@router.post("", response_model=SectorOut, status_code=status.HTTP_201_CREATED)
def create_sector(body: SectorIn, db: Db, admin: Admin) -> Sector:
    slug = normalize_name(body.name).replace(" ", "-")[:64].strip("-")
    if not slug:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Enter a sector name")
    last = db.scalar(select(func.coalesce(func.max(Sector.position), 0)))
    sector = Sector(slug=slug, position=last + 1, **body.model_dump())
    db.add(sector)
    try:
        db.flush()
    except IntegrityError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, DUPLICATE) from exc
    audit(db, admin, "sector.created", "sector", sector.id, name=sector.name)
    db.commit()
    db.refresh(sector)
    return sector


@router.patch("/{sector_id}", response_model=SectorOut)
def update_sector(sector_id: int, body: SectorUpdate, db: Db, admin: Admin) -> Sector:
    """Sectors are switched off rather than deleted, so classified companies keep theirs."""
    sector = db.get(Sector, sector_id)
    if sector is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sector not found")
    changes = body.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(sector, field, value)
    audit(db, admin, "sector.updated", "sector", sector.id, **changes)
    try:
        db.commit()
    except IntegrityError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, DUPLICATE) from exc
    return sector
