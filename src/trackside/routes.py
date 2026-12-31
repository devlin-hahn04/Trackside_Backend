"""HTTP adapters for native Trackside read handlers."""

from typing import Annotated

from fastapi import APIRouter, Path, Query

from trackside import handlers
from trackside.schemas import (
    CalendarEvent,
    Constructor,
    ConstructorDriver,
    Driver,
    DriverEntry,
    Envelope,
    ErrorResponse,
    Season,
    WCC,
    WDC,
)

SeasonQuery = Annotated[int, Query(ge=2014, le=32767)]
RoundQuery = Annotated[int | None, Query(ge=1, le=32767)]
Identity = Annotated[int, Path(ge=1, le=2147483647)]
router = APIRouter(prefix="/api/v1")
ERRORS = {404: {"model": ErrorResponse}, 503: {"model": ErrorResponse}}


@router.get("/seasons", response_model=Envelope[list[Season]], responses=ERRORS)
def seasons():
    return handlers.list_seasons()


@router.get("/standings/wdc", response_model=Envelope[list[WDC]], responses=ERRORS)
def wdc(season: SeasonQuery, round: RoundQuery = None):
    return handlers.get_wdc(season, round)


@router.get("/standings/wcc", response_model=Envelope[list[WCC]], responses=ERRORS)
def wcc(season: SeasonQuery, round: RoundQuery = None):
    return handlers.get_wcc(season, round)


@router.get("/races", response_model=Envelope[list[CalendarEvent]], responses=ERRORS)
def races(season: SeasonQuery):
    return handlers.get_calendar(season)


@router.get("/races/next", response_model=Envelope[CalendarEvent | None], responses=ERRORS)
def next_race(season: SeasonQuery):
    return handlers.get_next_race(season)


@router.get("/constructors", response_model=Envelope[list[Constructor]], responses=ERRORS)
def constructors(season: SeasonQuery):
    return handlers.list_constructors(season)


@router.get("/constructors/{constructor_id}/drivers", response_model=Envelope[list[ConstructorDriver]], responses=ERRORS)
def constructor_drivers(constructor_id: Identity, season: SeasonQuery, round: RoundQuery = None):
    return handlers.get_constructor_drivers(season, constructor_id, round)


@router.get("/drivers", response_model=Envelope[list[Driver]], responses=ERRORS)
def drivers(season: SeasonQuery):
    return handlers.list_drivers(season)


@router.get("/drivers/{driver_id}/entries", response_model=Envelope[list[DriverEntry]], responses=ERRORS)
def driver_entries(driver_id: Identity, season: SeasonQuery):
    return handlers.get_driver_entries(season, driver_id)
