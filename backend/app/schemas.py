from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    computed_field,
    field_validator,
)

from app.freshness import Freshness, company_freshness
from app.models import (
    AiAdoption,
    AssignedBy,
    CompanyStatus,
    ContactKind,
    ContactStatus,
    JobStatus,
    ReviewKind,
    Role,
    SourceKind,
    SuppressionKind,
)
from app.normalize import normalize_name, normalize_person, parse_website

Email = Annotated[EmailStr, AfterValidator(str.lower)]
Password = Annotated[str, Field(min_length=12, max_length=200)]
Token = Annotated[str, Field(min_length=20, max_length=200)]


def _text(max_length: int, min_length: int = 1):
    return Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=min_length, max_length=max_length),
    ]


Name = _text(200)


class Out(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Input(BaseModel):
    # Reject unknown fields, so a caller learns that e.g. "role" was not accepted.
    model_config = ConfigDict(extra="forbid")


class LoginIn(Input):
    email: Email
    password: Annotated[str, Field(max_length=200)]


class UserOut(Out):
    id: UUID
    email: str
    name: str
    designation: str | None
    role: Role
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None


class UserUpdate(Input):
    role: Role | None = None
    is_active: bool | None = None


class InviteIn(Input):
    email: Email
    role: Role


class InviteOut(Out):
    id: UUID
    email: str
    role: Role
    created_at: datetime
    expires_at: datetime


class LinkOut(BaseModel):
    """Shown once. Only a hash is stored, so the link cannot be read back later."""

    link: str
    expires_at: datetime


class TokenIn(Input):
    token: Token


class InviteDetails(BaseModel):
    email: str
    role: Role


class AcceptInviteIn(TokenIn):
    name: Name
    designation: Name | None = None
    password: Password


class ResetPasswordIn(TokenIn):
    password: Password


class SectorOut(Out):
    id: int
    slug: str
    name: str
    service_code: str | None
    description: str
    position: int
    is_active: bool


class SectorWithCount(SectorOut):
    company_count: int


class SectorIn(Input):
    name: Name
    service_code: _text(16) | None = None
    description: _text(2000, 0) = ""


class SectorUpdate(Input):
    name: Name | None = None
    service_code: _text(16) | None = None
    description: _text(2000, 0) | None = None
    is_active: bool | None = None

    @field_validator("name", "description", "is_active")
    @classmethod
    def not_null(cls, value):
        if value is None:
            raise ValueError("Cannot be empty")
        return value


class CompanyIn(Input):
    name: _text(300)
    website: _text(2000) | None = None
    country: Annotated[str, StringConstraints(to_upper=True, pattern=r"^[A-Za-z]{2}$")] | None = (
        None
    )
    sector_id: int | None = None

    @field_validator("name")
    @classmethod
    def name_has_letters(cls, value: str) -> str:
        if not normalize_name(value):
            raise ValueError("Enter a company name")
        return value

    @field_validator("website")
    @classmethod
    def website_is_valid(cls, value: str | None) -> str | None:
        if value is not None:
            parse_website(value)
        return value


class CompanySectorOut(Out):
    sector: SectorOut
    is_primary: bool
    assigned_by: AssignedBy
    confidence: float | None
    reason: str | None


class CompanyOut(Out):
    id: UUID
    name: str
    website_url: str | None
    website_domain: str | None
    country: str | None
    city: str | None
    status: CompanyStatus
    ai_adoption: AiAdoption
    last_enriched_at: datetime | None
    created_at: datetime
    sectors: list[CompanySectorOut]

    @computed_field
    @property
    def freshness(self) -> Freshness:
        return company_freshness(self.last_enriched_at)


class ProofOut(BaseModel):
    """Where a value came from, in the source's own words."""

    source: SourceKind
    url: str | None
    quote: str
    checked_at: datetime
    confidence: float
    by_person: bool
    outdated: bool


class NoteOut(BaseModel):
    field: str
    value: str
    proof: ProofOut


class JobOut(Out):
    id: UUID
    status: JobStatus
    stage: str | None
    error: str | None
    log: list[dict[str, str]]
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class ContactOut(Out):
    id: UUID
    kind: ContactKind
    value: str
    status: ContactStatus
    checked_at: datetime | None
    proof: ProofOut | None = None


class PersonOut(BaseModel):
    position_id: UUID
    name: str
    title: str
    rank: int | None  # 1 is the best person to contact
    is_current: bool
    linkedin_url: str | None
    last_verified_at: datetime | None
    proof: ProofOut | None
    contacts: list[ContactOut]


class CompanyDetail(CompanyOut):
    legal_name: str | None
    registration_number: str | None
    address: str | None
    description: str | None
    founded_year: int | None
    employee_range: str | None
    linkedin_url: str | None
    proofs: dict[str, ProofOut] = {}  # by field name
    notes: list[NoteOut] = []  # offerings, growth signals and other lists
    people: list[PersonOut] = []
    former_people: list[PersonOut] = []
    contacts: list[ContactOut] = []  # not tied to one person, such as info@
    open_reviews: int = 0
    job: JobOut | None = None  # the most recent research run


class CompanyPage(BaseModel):
    items: list[CompanyOut]
    total: int
    page: int
    pages: int


class PersonIn(Input):
    name: Name
    title: Name
    email: Email | None = None
    linkedin_url: (
        Annotated[
            str,
            StringConstraints(
                strip_whitespace=True,
                max_length=300,
                pattern=r"^https://([a-z]{2,3}\.)?linkedin\.com/in/[^\s/?#]+/?$",
            ),
        ]
        | None
    ) = None

    @field_validator("name")
    @classmethod
    def full_name(cls, value: str) -> str:
        if len(normalize_person(value).split()) < 2:
            raise ValueError("Enter a first and last name")
        return value


class EraseIn(Input):
    reason: _text(500)


class ReviewOut(BaseModel):
    id: UUID
    kind: ReviewKind
    reason: str
    created_at: datetime
    company_id: UUID
    company_name: str
    field: str
    proposed: str
    current: str | None
    person_name: str | None
    proof: ProofOut


class ReviewPage(BaseModel):
    items: list[ReviewOut]
    total: int
    page: int


class SuppressionIn(Input):
    kind: Literal["email", "phone", "linkedin", "domain"]
    value: _text(320, 3)
    reason: _text(500)


class SuppressionOut(Out):
    id: UUID
    kind: SuppressionKind
    reason: str | None
    created_at: datetime
