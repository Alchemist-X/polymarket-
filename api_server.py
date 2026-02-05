"""FastAPI server for username checker frontend."""

import asyncio
import logging
from pathlib import Path
from typing import List, Optional

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from db import (
    DB_PATH,
    get_available_usernames,
    get_stats,
    get_all_scan_progress,
    get_unchecked_usernames,
    init_db,
)

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Polymarket Username Checker API",
    description="API for checking and displaying available Polymarket usernames",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class StatsResponse(BaseModel):
    total: int
    checked: int
    available: int
    taken: int
    unchecked: int
    progress_percent: float
    by_type: List[dict]


class UsernameResponse(BaseModel):
    username: str
    length: int
    type: str
    category: str
    available: Optional[bool]
    checked_at: Optional[str]


class UsernameListResponse(BaseModel):
    usernames: List[UsernameResponse]
    total: int
    page: int
    page_size: int
    has_more: bool


class ProgressResponse(BaseModel):
    category: str
    total_count: int
    checked_count: int
    available_count: int
    last_username: Optional[str]
    updated_at: Optional[str]


@app.on_event("startup")
async def startup_event():
    init_db(DB_PATH)
    logger.info("Database initialized")


@app.get("/api/stats", response_model=StatsResponse)
async def get_statistics():
    """Get overall scanning statistics."""
    stats = get_stats(DB_PATH)
    return StatsResponse(**stats)


@app.get("/api/usernames/available", response_model=UsernameListResponse)
async def list_available_usernames(
    length: Optional[int] = Query(None, ge=3, le=4, description="Filter by length"),
    type: Optional[str] = Query(None, description="Filter by type: numeric, alpha, alphanumeric"),
    category: Optional[str] = Query(None, description="Filter by category: phase1, phase2"),
    page: int = Query(1, ge=1, description="Page number"),
    page_size: int = Query(50, ge=1, le=500, description="Items per page"),
):
    """Get list of available usernames with pagination and filters."""
    offset = (page - 1) * page_size
    
    usernames = get_available_usernames(
        length=length,
        username_type=type,
        category=category,
        limit=page_size + 1,
        offset=offset,
        db_path=DB_PATH,
    )
    
    has_more = len(usernames) > page_size
    if has_more:
        usernames = usernames[:page_size]
    
    stats = get_stats(DB_PATH)
    
    return UsernameListResponse(
        usernames=[UsernameResponse(**u) for u in usernames],
        total=stats["available"],
        page=page,
        page_size=page_size,
        has_more=has_more,
    )


@app.get("/api/usernames/unchecked")
async def list_unchecked_usernames(
    category: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=1000),
):
    """Get list of unchecked usernames."""
    usernames = get_unchecked_usernames(category=category, limit=limit, db_path=DB_PATH)
    return {"usernames": usernames, "count": len(usernames)}


@app.get("/api/progress", response_model=List[ProgressResponse])
async def get_progress():
    """Get scanning progress for all categories."""
    progress = get_all_scan_progress(DB_PATH)
    return [ProgressResponse(**p) for p in progress]


@app.get("/api/export/csv")
async def export_csv(
    length: Optional[int] = Query(None, ge=3, le=4),
    type: Optional[str] = Query(None),
):
    """Export available usernames as CSV."""
    from fastapi.responses import StreamingResponse
    import io
    
    usernames = get_available_usernames(
        length=length,
        username_type=type,
        limit=100000,
        db_path=DB_PATH,
    )
    
    output = io.StringIO()
    output.write("username,length,type,category,checked_at\n")
    
    for u in usernames:
        output.write(f"{u['username']},{u['length']},{u['type']},{u['category']},{u['checked_at']}\n")
    
    output.seek(0)
    
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=available_usernames.csv"}
    )


@app.get("/api/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "ok"}


def run_server(host: str = "0.0.0.0", port: int = 8000):
    """Run the FastAPI server."""
    import uvicorn
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_server()
