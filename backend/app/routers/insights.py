"""Overview numbers, alerts, research activity and exports."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import case, func, select, update

from app.accounts import audit
from app.catalogue import Filters as F
from app.catalogue import Reach, filtered
from app.config import get_settings
from app.deps import CurrentUser, Db, Editor
from app.export import rows, to_csv, to_xlsx
from app.freshness import Freshness
from app.models import (
    Alert,
    Company,
    CompanySector,
    Job,
    JobStatus,
    Review,
    ReviewStatus,
    Sector,
    Severity,
)
from app.research.llm import providers
from app.routers.companies import CompanyFilters
from app.schemas import ActivityOut, AlertOut, AlertPage, CountOut, StatsOut, SystemOut

router = APIRouter(tags=["insights"])


@router.get("/stats", response_model=StatsOut)
def stats(db: Db, _: CurrentUser) -> StatsOut:
    def count(filters: F) -> int:
        query = filtered(filters).order_by(None).subquery()
        return db.scalar(select(func.count()).select_from(query)) or 0

    sectors = db.execute(
        select(Sector.id, Sector.name, func.count(CompanySector.company_id).label("n"))
        .join(CompanySector, CompanySector.sector_id == Sector.id)
        .where(CompanySector.is_primary)
        .group_by(Sector.id)
        .order_by(func.count(CompanySector.company_id).desc(), Sector.position)
    )
    adoption = db.execute(
        select(Company.ai_adoption, func.count()).group_by(Company.ai_adoption)
    ).all()
    return StatsOut(
        companies=db.scalar(select(func.count()).select_from(Company)) or 0,
        with_contact=count(F(reach=Reach.PERSON)),
        with_verified_email=count(F(reach=Reach.VERIFIED)),
        pending_reviews=db.scalar(
            select(func.count()).where(Review.status == ReviewStatus.PENDING)
        ),
        open_alerts=db.scalar(select(func.count()).where(Alert.resolved_at.is_(None))),
        sectors=[CountOut(id=str(i), label=name, count=n) for i, name, n in sectors],
        ai_adoption=[CountOut(id=a.value, label=a.value, count=n) for a, n in adoption],
        freshness=[
            CountOut(id=f.value, label=f.value, count=count(F(freshness=f))) for f in Freshness
        ],
    )


@router.get("/activity", response_model=list[ActivityOut])
def activity(
    db: Db, _: CurrentUser, limit: Annotated[int, Query(ge=1, le=100)] = 20
) -> list[ActivityOut]:
    """The latest research runs, unfinished ones first."""
    unfinished = case((Job.finished_at.is_(None), 0), else_=1)
    found = db.execute(
        select(Job, Company.name)
        .join(Company, Company.id == Job.company_id)
        .order_by(
            unfinished, Job.status.desc(), func.coalesce(Job.finished_at, Job.created_at).desc()
        )
        .limit(limit)
    )
    return [
        ActivityOut(
            id=job.id, status=job.status, stage=job.stage, error=job.error, log=job.log,
            created_at=job.created_at, started_at=job.started_at, finished_at=job.finished_at,
            company_id=job.company_id, company_name=name,
        )
        for job, name in found
    ]  # fmt: skip


@router.get("/system", response_model=SystemOut)
def system(db: Db, _: CurrentUser) -> SystemOut:
    """What is set up. Never includes the keys themselves."""
    s = get_settings()
    now = datetime.now(UTC)
    waiting = db.scalar(select(func.count()).where(Job.status == JobStatus.QUEUED)) or 0
    oldest = db.scalar(select(func.min(Job.created_at)).where(Job.status == JobStatus.QUEUED))
    running = db.scalar(select(func.count()).where(Job.status == JobStatus.RUNNING)) or 0
    return SystemOut(
        ai=[f"{p.name}: {p.model}" for p in providers()],
        web_search=bool(s.serper_api_key),
        email_checks=bool(s.hunter_api_key),
        browser=s.use_browser,
        recheck_days=s.recheck_days,
        waiting=waiting,
        running=running,
        worker_seems_off=bool(oldest and not running and now - oldest > timedelta(minutes=2)),
    )


# --- Alerts -----------------------------------------------------------------


@router.get("/alerts", response_model=AlertPage)
def list_alerts(
    db: Db,
    _: CurrentUser,
    resolved: bool = False,
    severity: Severity | None = None,
    company_id: UUID | None = None,
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> AlertPage:
    query = (
        select(Alert, Company.name)
        .join(Company, Company.id == Alert.company_id)
        .where(Alert.resolved_at.is_not(None) if resolved else Alert.resolved_at.is_(None))
    )
    if severity:
        query = query.where(Alert.severity == severity)
    if company_id:
        query = query.where(Alert.company_id == company_id)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    urgency = case({"critical": 0, "warning": 1}, value=Alert.severity, else_=2)
    found = db.execute(
        query.order_by(urgency, Alert.created_at.desc(), Alert.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = [
        AlertOut(
            id=a.id, severity=a.severity, message=a.message, created_at=a.created_at,
            resolved_at=a.resolved_at, company_id=a.company_id, company_name=name,
        )
        for a, name in found
    ]  # fmt: skip
    return AlertPage(items=items, total=total, page=page)


@router.post("/alerts/{alert_id}/resolve", status_code=status.HTTP_204_NO_CONTENT)
def resolve_alert(alert_id: UUID, db: Db, user: Editor) -> None:
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Alert not found")
    if alert.resolved_at is None:
        alert.resolved_at, alert.resolved_by = datetime.now(UTC), user.id
        audit(db, user, "alert.resolved", "alert", alert.id)
        db.commit()


@router.post("/alerts/resolve-info", status_code=status.HTTP_204_NO_CONTENT)
def resolve_info_alerts(db: Db, user: Editor) -> None:
    """Clear the routine ones in one go. Warnings have to be looked at one by one."""
    db.execute(
        update(Alert)
        .where(Alert.resolved_at.is_(None), Alert.severity == Severity.INFO)
        .values(resolved_at=datetime.now(UTC), resolved_by=user.id)
    )
    audit(db, user, "alert.resolved", "alert", "info")
    db.commit()


# --- Export -----------------------------------------------------------------

_TYPES = {
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


@router.get("/export/companies.{kind}")
def export_companies(
    kind: Literal["csv", "xlsx"],
    db: Db,
    user: CurrentUser,
    filters: CompanyFilters,
    contacts: Annotated[int, Query(ge=1, le=10)] = 1,
) -> Response:
    lines = rows(db, filtered(filters), contacts)
    content = to_csv(lines) if kind == "csv" else to_xlsx(lines)
    # Exports carry personal data out of the app, so who took what is recorded.
    used = {k: str(v) for k, v in vars(filters).items() if v}
    audit(db, user, "companies.exported", "export", kind, filters=used)
    db.commit()
    name = f"intelsync-companies-{datetime.now(UTC):%Y-%m-%d}.{kind}"
    return Response(
        content,
        media_type=_TYPES[kind],
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
