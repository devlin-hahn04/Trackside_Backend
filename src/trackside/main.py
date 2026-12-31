"""Trackside read-only HTTP application."""

import psycopg
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from trackside.handlers import ResourceNotFound
from trackside.routes import router

app = FastAPI(title="Trackside API", version="1.0.0")
app.include_router(router)


def resource_not_found(request: Request, error: ResourceNotFound):
    return JSONResponse(status_code=404, content={"error": {"code": error.code}})


def database_unavailable(request: Request, error: Exception):
    return JSONResponse(status_code=503, content={"error": {"code": "database_unavailable"}})


app.add_exception_handler(ResourceNotFound, resource_not_found)
for database_error in (psycopg.OperationalError, psycopg.InterfaceError):
    app.add_exception_handler(database_error, database_unavailable)
