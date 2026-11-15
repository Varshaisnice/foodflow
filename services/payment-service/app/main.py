import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.messaging import EventConsumer
from app.consumers import QUEUE, ROUTING_KEYS, handle_event
from app.routes import internal_router, router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [%(name)s] %(message)s")


consumer: EventConsumer | None = None


@asynccontextmanager
async def lifespan(_: FastAPI):
    global consumer
    if settings.EVENTS_ENABLED:
        consumer = EventConsumer(QUEUE, ROUTING_KEYS, handle_event)
        consumer.start()
    yield
    if consumer:
        consumer.stop()


app = FastAPI(
    title="FoodFlow · Payment Service",
    description="Simulated UPI / card / cash-on-delivery payments, transactions and refunds. Owns payment_db.",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=settings.CORS_ORIGINS, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.include_router(router)
app.include_router(internal_router)


@app.get("/health", tags=["Health"])
def health():
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
    # Report unhealthy until the RabbitMQ consumer is bound, so no events are missed at startup.
    if consumer is not None and not consumer.ready.is_set():
        return JSONResponse(status_code=503, content={"status": "starting", "service": settings.SERVICE_NAME, "rabbitmq": "disconnected"})
    return {"status": "ok", "service": settings.SERVICE_NAME, "rabbitmq": "consuming" if consumer else "disabled"}
