"""Scheme, evidence and official source contracts."""

from datetime import date, datetime, timedelta, timezone
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel, ConfigDict, Field, HttpUrl, StringConstraints,
    field_validator, model_validator,
)

IST = timezone(timedelta(hours=5, minutes=30))
APPROVED_HOSTS = frozenset({
    "myscheme.gov.in", "www.myscheme.gov.in", "pmkisan.gov.in", "nha.gov.in",
    "pmjay.gov.in", "telangana.gov.in", "www.telangana.gov.in",
    "mahadbt.maharashtra.gov.in",
})
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]


class Record(BaseModel):
    """Refuse unknown fields and hide raw inputs in errors."""

    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class Source(Record):
    """A dated official source. Collection date is separate from publication date."""

    source_id: Slug
    source_url: HttpUrl
    language: Literal["en", "hi", "te"]
    date_scraped: date

    @field_validator("source_url")
    @classmethod
    def check_url(cls, url: HttpUrl) -> HttpUrl:
        """Allow only approved HTTPS destinations."""
        if (url.scheme != "https" or url.host not in APPROVED_HOSTS
                or url.username or url.password or url.port != 443):
            raise ValueError("Unapproved source")
        return url

    @field_validator("date_scraped", mode="before")
    @classmethod
    def check_date(cls, raw: object) -> date:
        """Accept only calendar dates through today in India."""
        if type(raw) is date:
            day = raw
        elif isinstance(raw, str) and len(raw) == 10:
            day = date.fromisoformat(raw)
        else:
            raise ValueError("Use YYYY-MM-DD")
        if day > datetime.now(IST).date():
            raise ValueError("Future collection date")
        return day


class Fact(Record):
    """An assertion with original evidence and a page or section locator."""

    text: Text
    quote: Text
    locator: Text
    source_id: Slug


class Scheme(Record):
    """Partial records are for retrieval experiments only."""

    schema_version: Literal["1.0"]
    scheme_id: Slug
    scheme_name: Text
    review_status: Literal["partial", "reviewed"] = "partial"
    scope: Literal["central", "state"]
    states: list[Text]
    categories: list[Slug] = Field(min_length=1)
    sources: list[Source] = Field(min_length=1)
    eligibility: list[Fact] = Field(min_length=1)
    benefits: list[Fact] = Field(min_length=1)
    documents_needed: list[Fact]

    @model_validator(mode="after")
    def relationships(self) -> Self:
        """Check scope, tag uniqueness and source references."""
        if self.scope == "state" and not self.states:
            raise ValueError("State scheme missing coverage")
        ids = [s.source_id for s in self.sources]
        for group in (ids, self.categories, [s.casefold() for s in self.states]):
            if len(set(group)) != len(group):
                raise ValueError("Duplicate metadata")
        for fact in self.eligibility + self.benefits + self.documents_needed:
            if fact.source_id not in ids:
                raise ValueError("Missing citation")
        return self
