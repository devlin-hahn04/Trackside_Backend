"""Typed wire contracts for the read-only API."""

from decimal import Decimal
from typing import Generic, Literal, TypeVar

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class Row(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Season(Row):
    year: int


class Driver(Row):
    driver_id: int
    driver_key: str
    name: str
    photo_url: str | None


class Constructor(Row):
    constructor_id: int
    constructor_key: str
    name: str
    logo_url: str | None


class Classification(Row):
    points: Decimal = Field(allow_inf_nan=False)
    position: int | None
    classification_status: Literal["ranked", "unranked", "excluded"]


class WDC(Classification, Driver):
    entry_status: Literal["entered", "not_entered", "unknown"]
    represented_number: int | None
    represented_team: Constructor | None
    display_team: Constructor | None
    display_number: int | None
    display_source: Literal["current_entry", "previous_entry_this_season"] | None


class WCC(Classification, Constructor):
    pass


class ConstructorDriver(Driver):
    driver_number: int


class DriverEntry(Row):
    race_id: int
    round_number: int | None
    race_name: str
    lineup_published_at: AwareDatetime
    driver_id: int
    driver_key: str
    name: str
    photo_url: str | None
    driver_number: int
    constructor_id: int
    constructor_key: str
    constructor_name: str
    logo_url: str | None


class CalendarEvent(Row):
    race_id: int
    season_year: int
    round_number: int | None
    name: str
    race_start: AwareDatetime | None
    has_sprint: bool
    sprint_start: AwareDatetime | None
    status: Literal["scheduled", "completed", "postponed", "cancelled"]
    standings_stage: Literal["pending", "post_sprint", "post_race"]
    standings_updated_at: AwareDatetime | None
    lineup_published_at: AwareDatetime | None
    circuit_id: int
    circuit_key: str
    circuit_name: str
    country: str
    city: str | None
    latitude: Decimal | None
    longitude: Decimal | None


class Selection(Row):
    season: int | None
    round: int | None
    race_id: int | None


class Publication(Row):
    standings_stage: Literal["pending", "post_sprint", "post_race"] | None
    standings_updated_at: AwareDatetime | None
    lineup_published_at: AwareDatetime | None


T = TypeVar("T")


class Envelope(BaseModel, Generic[T]):
    status: Literal["available", "not_published"]
    selection: Selection
    publication: Publication
    data: T


class ErrorDetail(Row):
    code: Literal["season_not_found", "round_not_found", "driver_not_found", "constructor_not_found", "database_unavailable"]


class ErrorResponse(Row):
    error: ErrorDetail
