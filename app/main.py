import logging
import logging.handlers
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from app.database import init_db
from app.services.scheduler_service import start_scheduler, shutdown_scheduler

# ── Logging ──────────────────────────────────────────────────────────────────
os.makedirs("logs", exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.handlers.RotatingFileHandler(
            "logs/app.log", maxBytes=5 * 1024 * 1024, backupCount=3
        ),
    ],
)
logger = logging.getLogger(__name__)


# ── App lifecycle ─────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Amazon Seller Hub...")
    os.makedirs("data", exist_ok=True)
    init_db()
    start_scheduler()
    logger.info("Amazon Seller Hub started")
    yield
    shutdown_scheduler()
    logger.info("Amazon Seller Hub stopped")


app = FastAPI(
    title="Amazon Seller Hub",
    version="1.0.0",
    description="Retail arbitrage scanner + Amazon listing tool",
    lifespan=lifespan,
)

# ── Routers ───────────────────────────────────────────────────────────────────
from app.routers import arbitrage, listings, dashboard  # noqa: E402

app.include_router(arbitrage.router)
app.include_router(listings.router)
app.include_router(dashboard.router)


# ── Health check ──────────────────────────────────────────────────────────────
@app.get("/health")
def health():
    return {"status": "ok"}


# ── Static files / SPA ────────────────────────────────────────────────────────
app.mount("/static", StaticFiles(directory="app/static"), name="static")


@app.get("/")
def serve_spa():
    return FileResponse("app/static/index.html")
