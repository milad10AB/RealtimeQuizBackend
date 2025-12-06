#!/usr/bin/env python3
"""
Run script for the Quiz Game backend
"""
import uvicorn
from settings import settings

if __name__ == "__main__":
    print(f"Starting Quiz Game server on {settings.host}:{settings.port}")
    print(f"Database: {settings.database_url}")
    print(f"Redis: {settings.redis_url}")

    uvicorn.run(
        "api.main:app",
        host=settings.host,
        port=settings.port,
        reload=True,
        log_level="info"
    )
