from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.api.endpoints import router
import uvicorn


import os
import logging

app = FastAPI()


@app.get("/api/routes")
async def list_routes():
    routes = []
    for route in app.routes:
        routes.append(route.path)
    return {"routes": routes}


# Configure CORS origins from environment variable or default
origins_env = os.getenv("CORS_ALLOWED_ORIGINS", "http://localhost:3000")
origins = [origin.strip() for origin in origins_env.split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

# Setup basic logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
logger = logging.getLogger(__name__)

@app.get("/health")
async def health_check():
    return {"status": "ok"}

app.include_router(router, prefix="/api")

if __name__ == "__main__":
    import multiprocessing

    workers = multiprocessing.cpu_count() * 2 + 1

    logger.info(f"Starting server with {workers} workers")

    uvicorn.run(
        "backend.main:app",
        host="0.0.0.0",
        port=8000,
        workers=workers
    )
