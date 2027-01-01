from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError

from app.accounts import audit
from app.deps import CurrentUser, Db, Editor
from app.models import (
    Company,
    ContactKind,
    ContactPoint,
    ContactStatus,
    Person,
    Position,
    Review,
    ReviewKind,
    ReviewStatus,
    SubjectType,
    Suppression,
    SuppressionKind,
)
from app.privacy import erase_person, is_suppressed, person_key, suppress
from app.profile import proof_out
from app.research.contacts import add_contact
from app.research.extract import Proof
from app.research.people import add_position, make_current, mark_left, rerank
from app.research.store import add_manual
from app.review import CannotApply, decide
from app.routers.companies import FoundCompany
from app.schemas import (
    EraseIn,
    PersonIn,
    ReviewOut,
    ReviewPage,
    SuppressionIn,
    SuppressionOut,
)

router = APIRouter(tags=["people"])


# --- Contacts ---------------------------------------------------------------


@router.post("/companies/{company_id}/people", status_code=status.HTTP_201_CREATED)
def add_person(body: PersonIn, user: Editor, company: FoundCompany, db: Db) -> dict[str, UUID]:
    if is_suppressed(db, SuppressionKind.PERSON, person_key(body.name, company)):
        raise HTTPException(status.HTTP_409_CONFLICT, "This person asked not to be listed")
    position, person = add_position(db, company, body.name, body.title, current=False)
    evidence = add_manual(
        db, company, user, {"title": body.title}, (SubjectType.POSITION, position.id)
    )
    make_current(db, company, position, person, evidence, tell=False)
    if body.linkedin_url:
        person.linkedin_url = body.linkedin_url
        add_manual(db, company, user, {"linkedin_url": body.linkedin_url},
                   (SubjectType.PERSON, person.id))  # fmt: skip
    if body.email:
        proof = Proof(evidence.source, f"Entered by {user.name}")
        added = add_contact(
            db, company, ContactKind.EMAIL, body.email, ContactStatus.PUBLISHED, proof,
            by="human", person=person,
        )  # fmt: skip
        if added is None:
            raise HTTPException(status.HTTP_409_CONFLICT, "The owner of this email opted out")
    rerank(db, company)
    audit(db, user, "person.added", "position", position.id, company=str(company.id))
    try:
        db.commit()
    except IntegrityError as exc:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Someone else already has this LinkedIn address"
        ) from exc
    return {"id": position.id}


def find_position(position_id: UUID, db: Db) -> Position:
    position = db.get(Position, position_id)
    if position is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Contact not found")
    return position


FoundPosition = Annotated[Position, Depends(find_position)]


@router.post("/positions/{position_id}/left", status_code=status.HTTP_204_NO_CONTENT)
def person_left(user: Editor, position: FoundPosition, db: Db) -> None:
    if not position.is_current:
        return
    company = db.get_one(Company, position.company_id)
    add_manual(db, company, user, {"is_current": False}, (SubjectType.POSITION, position.id))
    mark_left(db, company, position, db.get_one(Person, position.person_id))
    audit(db, user, "person.left", "position", position.id, company=str(company.id))
    db.commit()


@router.post("/positions/{position_id}/erase", status_code=status.HTTP_204_NO_CONTENT)
def erase(body: EraseIn, user: Editor, position: FoundPosition, db: Db) -> None:
    """Honour a request to be forgotten: delete the person and never add them again."""
    company = db.get_one(Company, position.company_id)
    # The log must not name them, or they would not really be erased.
    audit(db, user, "person.erased", "company", company.id)
    erase_person(db, company, db.get_one(Person, position.person_id), user, body.reason)
    rerank(db, company)
    db.commit()


# --- Reviews ----------------------------------------------------------------


@router.get("/reviews", response_model=ReviewPage)
def list_reviews(
    db: Db,
    _: CurrentUser,
    company_id: UUID | None = None,
    kind: ReviewKind | None = None,
    page: Annotated[int, Query(ge=1, le=100_000)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> ReviewPage:
    query = (
        select(Review, Company)
        .join(Company, Company.id == Review.company_id)
        .where(Review.status == ReviewStatus.PENDING)
    )
    if company_id:
        query = query.where(Review.company_id == company_id)
    if kind:
        query = query.where(Review.kind == kind)
    total = db.scalar(select(func.count()).select_from(query.subquery(name="r"))) or 0
    rows = db.execute(
        query.order_by(Review.created_at, Review.id).offset((page - 1) * page_size).limit(page_size)
    )
    return ReviewPage(items=[_review_out(db, r, c) for r, c in rows], total=total, page=page)


def _review_out(db: Db, review: Review, company: Company) -> ReviewOut:
    evidence = review.evidence
    current = person_name = None
    if review.kind is ReviewKind.SECTOR:
        current = next((s.sector.name for s in company.sectors if s.is_primary), None)
    elif review.kind is ReviewKind.VALUE:
        value = getattr(company, evidence.field, None)
        current = None if value is None else str(value)
    else:
        person_name = db.scalar(
            select(Person.full_name)
            .join(Position, Position.person_id == Person.id)
            .where(Position.id == UUID(evidence.subject_id))
        )
    return ReviewOut(
        id=review.id,
        kind=review.kind,
        reason=review.reason,
        created_at=review.created_at,
        company_id=company.id,
        company_name=company.name,
        field=evidence.field,
        proposed=evidence.value,
        current=current,
        person_name=person_name,
        proof=proof_out(evidence),
    )


def _decide(review_id: UUID, user: Editor, db: Db, approve: bool) -> None:
    review = db.get(Review, review_id, with_for_update={"of": Review})
    if review is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Review not found")
    if review.status is not ReviewStatus.PENDING:
        raise HTTPException(status.HTTP_409_CONFLICT, "Someone has already decided this")
    try:
        decide(db, review, user, approve=approve)
    except CannotApply as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    audit(db, user, f"review.{review.status}", "review", review.id, kind=review.kind.value)
    db.commit()


@router.post("/reviews/{review_id}/approve", status_code=status.HTTP_204_NO_CONTENT)
def approve_review(review_id: UUID, user: Editor, db: Db) -> None:
    _decide(review_id, user, db, True)


@router.post("/reviews/{review_id}/reject", status_code=status.HTTP_204_NO_CONTENT)
def reject_review(review_id: UUID, user: Editor, db: Db) -> None:
    _decide(review_id, user, db, False)


# --- Opt-outs ---------------------------------------------------------------


@router.get("/suppressions", response_model=list[SuppressionOut])
def list_suppressions(db: Db, _: Editor) -> list[Suppression]:
    """Values are stored as hashes, so only the kind, reason and date can be shown."""
    return list(db.scalars(select(Suppression).order_by(Suppression.created_at.desc()).limit(200)))


@router.post("/suppressions", status_code=status.HTTP_204_NO_CONTENT)
def add_suppression(body: SuppressionIn, user: Editor, db: Db) -> None:
    suppress(db, SuppressionKind(body.kind), body.value, reason=body.reason, user=user)
    if body.kind != "domain":
        db.execute(delete(ContactPoint).where(func.lower(ContactPoint.value) == body.value.lower()))
    audit(db, user, "suppression.added", "suppression", body.kind)
    db.commit()
