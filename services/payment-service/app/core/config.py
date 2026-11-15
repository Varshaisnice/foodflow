"""Service configuration loaded from environment variables.

Every FoodFlow service keeps its own copy of this module (no shared Python
packages between services). Secrets are never hard-coded: JWT_SECRET and
INTERNAL_API_KEY must be supplied through the environment (.env / compose).
"""
import os


def _required(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "on"}


class Settings:
    def __init__(self) -> None:
        self.SERVICE_NAME = os.getenv("SERVICE_NAME", "foodflow-service")
        self.DATABASE_URL = _required("DATABASE_URL")
        self.JWT_SECRET = _required("JWT_SECRET")
        self.JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
        self.JWT_EXPIRE_MINUTES = int(os.getenv("JWT_EXPIRE_MINUTES", "120"))
        self.INTERNAL_API_KEY = _required("INTERNAL_API_KEY")

        self.EVENTS_ENABLED = _bool("EVENTS_ENABLED", True)
        self.RABBITMQ_URL = os.getenv("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
        self.EVENT_MAX_RETRIES = int(os.getenv("EVENT_MAX_RETRIES", "3"))
        self.EVENT_RETRY_DELAY_MS = int(os.getenv("EVENT_RETRY_DELAY_MS", "5000"))

        # Synchronous service-to-service calls (only some services use these)
        self.AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "http://auth-service:8000")
        self.RESTAURANT_SERVICE_URL = os.getenv("RESTAURANT_SERVICE_URL", "http://restaurant-service:8000")
        self.INVENTORY_SERVICE_URL = os.getenv("INVENTORY_SERVICE_URL", "http://inventory-service:8000")
        self.PAYMENT_SERVICE_URL = os.getenv("PAYMENT_SERVICE_URL", "http://payment-service:8000")
        self.HTTP_TIMEOUT_SECONDS = float(os.getenv("HTTP_TIMEOUT_SECONDS", "5"))
        self.CIRCUIT_FAILURE_THRESHOLD = int(os.getenv("CIRCUIT_FAILURE_THRESHOLD", "3"))
        self.CIRCUIT_RESET_SECONDS = int(os.getenv("CIRCUIT_RESET_SECONDS", "30"))

        # Auth-service bootstrap admin (optional)
        self.ADMIN_EMAIL = os.getenv("ADMIN_EMAIL", "")
        self.ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")

        # Payment simulation
        self.PAYMENT_RANDOM_FAILURE_RATE = float(os.getenv("PAYMENT_RANDOM_FAILURE_RATE", "0"))

        # Order pricing
        self.TAX_RATE = float(os.getenv("TAX_RATE", "0.05"))

        cors = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://localhost:8080")
        self.CORS_ORIGINS = [o.strip() for o in cors.split(",") if o.strip()]


settings = Settings()
