
import os
import logging
import uvicorn
import multiprocessing

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.endpoints import router
from backend.api.gmail import router as gmail_router
from backend.api.auth import router as auth_router

from backend.database.mongodb import (
    connect_to_mongodb,
    close_mongodb_connection,
)


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await connect_to_mongodb()

    yield

    await close_mongodb_connection()


app = FastAPI(lifespan=lifespan)


@app.get("/api/routes")
async def list_routes():
    routes = []

    for route in app.routes:
        routes.append(route.path)

    return {"routes": routes}


origins_env = os.getenv(
    "CORS_ORIGINS",
    "http://localhost:3000"
)

origins = [
    origin.strip()
    for origin in origins_env.split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)


@app.get("/health")
async def health_check():
    return {"status": "ok"}


app.include_router(router, prefix="/api")
app.include_router(gmail_router, prefix="/api")
app.include_router(auth_router, prefix="/api")


if __name__ == "__main__":
    workers = multiprocessing.cpu_count() * 2 + 1

    logger.info(
        "Starting server with %s workers",
        workers
    )

    uvicorn.run(
        "backend.main:app",
        host="0.0.0.0",
        port=8000,
        workers=workers
    )
