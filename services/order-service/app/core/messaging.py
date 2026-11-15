"""RabbitMQ event publishing and consuming.

Topology (declared idempotently by every service on startup):

  foodflow.events  (topic exchange)  -- routing key = event type, e.g. "PaymentSuccessful"
      └── <service>.events            (durable queue per consuming service)
              ├─ on handler error  -> <service>.events.retry  (TTL queue, dead-letters back to main queue)
              └─ after N retries    -> foodflow.dlx -> <service>.events.dlq   (dead-letter queue)

Every event is JSON:
  {event_id, event_type, order_id, timestamp, source, data}

Consumers are idempotent: each service records processed event IDs in its own
`processed_events` table inside the same DB transaction as the side effects.
"""
import json
import logging
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import Callable, Iterable, Optional

from app.core.config import settings

log = logging.getLogger("foodflow.messaging")

EVENTS_EXCHANGE = "foodflow.events"
DLX_EXCHANGE = "foodflow.dlx"
RETRY_HEADER = "x-retry-count"


def build_event(event_type: str, order_id: Optional[int] = None, data: Optional[dict] = None) -> dict:
    return {
        "event_id": str(uuid.uuid4()),
        "event_type": event_type,
        "order_id": order_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source": settings.SERVICE_NAME,
        "data": data or {},
    }


def _declare_exchanges(channel) -> None:
    channel.exchange_declare(exchange=EVENTS_EXCHANGE, exchange_type="topic", durable=True)
    channel.exchange_declare(exchange=DLX_EXCHANGE, exchange_type="direct", durable=True)


class EventPublisher:
    """Thread-safe publisher with lazy connection, publisher confirms and reconnect."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._connection = None
        self._channel = None
        # When events are disabled (unit tests) published events are kept here.
        self.published: list[dict] = []

    def _connect(self) -> None:
        import pika

        params = pika.URLParameters(settings.RABBITMQ_URL)
        params.heartbeat = 60
        params.blocked_connection_timeout = 30
        self._connection = pika.BlockingConnection(params)
        self._channel = self._connection.channel()
        _declare_exchanges(self._channel)
        self._channel.confirm_delivery()

    def _close(self) -> None:
        try:
            if self._connection and self._connection.is_open:
                self._connection.close()
        except Exception:  # noqa: BLE001
            pass
        self._connection = None
        self._channel = None

    def publish(self, event_type: str, order_id: Optional[int] = None, data: Optional[dict] = None) -> dict:
        event = build_event(event_type, order_id, data)
        self.publish_event(event)
        return event

    def publish_event(self, event: dict) -> None:
        if not settings.EVENTS_ENABLED:
            self.published.append(event)
            return
        import pika

        body = json.dumps(event, default=str).encode()
        props = pika.BasicProperties(
            content_type="application/json",
            delivery_mode=2,  # persistent
            message_id=event["event_id"],
            type=event["event_type"],
            headers={RETRY_HEADER: 0},
        )
        with self._lock:
            for attempt in range(1, 4):
                try:
                    if self._channel is None or self._connection is None or self._connection.is_closed:
                        self._connect()
                    self._channel.basic_publish(
                        exchange=EVENTS_EXCHANGE, routing_key=event["event_type"], body=body, properties=props
                    )
                    log.info("Published %s (%s) order=%s", event["event_type"], event["event_id"], event.get("order_id"))
                    return
                except Exception as exc:  # noqa: BLE001
                    log.warning("Publish attempt %s for %s failed: %s", attempt, event["event_type"], exc)
                    self._close()
                    time.sleep(0.5 * attempt)
        log.error("Giving up publishing %s %s", event["event_type"], event["event_id"])

    def publish_many(self, events: Iterable[tuple]) -> None:
        for ev in events:
            self.publish(*ev)


publisher = EventPublisher()


class EventConsumer(threading.Thread):
    """Background consumer with ack, delayed retry and dead-lettering."""

    def __init__(self, queue: str, routing_keys: list[str], handler: Callable[[dict], None]) -> None:
        super().__init__(daemon=True, name=f"consumer-{queue}")
        self.queue = queue
        self.retry_queue = f"{queue}.retry"
        self.dead_letter_queue = f"{queue}.dlq"
        self.routing_keys = routing_keys
        self.handler = handler
        self._stopping = threading.Event()
        self._connection = None
        self.ready = threading.Event()  # set while connected and consuming (used by /health)

    def _setup(self, channel) -> None:
        _declare_exchanges(channel)
        channel.queue_declare(
            queue=self.queue,
            durable=True,
            arguments={"x-dead-letter-exchange": DLX_EXCHANGE, "x-dead-letter-routing-key": self.queue},
        )
        channel.queue_declare(
            queue=self.retry_queue,
            durable=True,
            arguments={
                "x-message-ttl": settings.EVENT_RETRY_DELAY_MS,
                "x-dead-letter-exchange": "",
                "x-dead-letter-routing-key": self.queue,
            },
        )
        channel.queue_declare(queue=self.dead_letter_queue, durable=True)
        channel.queue_bind(queue=self.dead_letter_queue, exchange=DLX_EXCHANGE, routing_key=self.queue)
        for key in self.routing_keys:
            channel.queue_bind(queue=self.queue, exchange=EVENTS_EXCHANGE, routing_key=key)

    def _on_message(self, channel, method, properties, body) -> None:
        import pika

        headers = dict(properties.headers or {})
        retries = int(headers.get(RETRY_HEADER, 0) or 0)
        try:
            event = json.loads(body)
        except (ValueError, TypeError):
            log.error("Malformed message on %s -> DLQ", self.queue)
            channel.basic_nack(method.delivery_tag, requeue=False)
            return
        try:
            self.handler(event)
            channel.basic_ack(method.delivery_tag)
        except Exception as exc:  # noqa: BLE001
            if retries < settings.EVENT_MAX_RETRIES:
                headers[RETRY_HEADER] = retries + 1
                log.warning(
                    "Handler failed for %s (%s), retry %s/%s: %s",
                    event.get("event_type"), event.get("event_id"), retries + 1, settings.EVENT_MAX_RETRIES, exc,
                )
                channel.basic_publish(
                    exchange="",
                    routing_key=self.retry_queue,
                    body=body,
                    properties=pika.BasicProperties(
                        content_type="application/json", delivery_mode=2,
                        message_id=properties.message_id, type=properties.type, headers=headers,
                    ),
                )
                channel.basic_ack(method.delivery_tag)
            else:
                log.error("Event %s exhausted retries -> dead-letter queue: %s", event.get("event_id"), exc)
                channel.basic_nack(method.delivery_tag, requeue=False)

    def run(self) -> None:
        import pika

        while not self._stopping.is_set():
            try:
                params = pika.URLParameters(settings.RABBITMQ_URL)
                params.heartbeat = 60
                self._connection = pika.BlockingConnection(params)
                channel = self._connection.channel()
                self._setup(channel)
                channel.basic_qos(prefetch_count=10)
                channel.basic_consume(queue=self.queue, on_message_callback=self._on_message)
                self.ready.set()
                log.info("Consuming %s for %s", self.queue, self.routing_keys)
                channel.start_consuming()
            except Exception as exc:  # noqa: BLE001
                self.ready.clear()
                if self._stopping.is_set():
                    break
                log.warning("Consumer %s disconnected (%s); reconnecting in 5s", self.queue, exc)
                time.sleep(5)

    def stop(self) -> None:
        self._stopping.set()
        try:
            if self._connection and self._connection.is_open:
                self._connection.add_callback_threadsafe(self._connection.close)
        except Exception:  # noqa: BLE001
            pass


def idempotent_handler(session_factory, processed_model, handlers: dict[str, Callable]):
    """Wrap per-event-type handlers with idempotency and post-commit publishing.

    Each handler has signature ``fn(db, event) -> list[tuple] | None``. Returned
    tuples are ``(event_type, order_id, data)`` and are published only AFTER the
    database transaction (including the processed_events marker) commits.
    """
    from sqlalchemy.exc import IntegrityError

    def dispatch(event: dict) -> None:
        fn = handlers.get(event.get("event_type"))
        event_id = event.get("event_id")
        if fn is None or not event_id:
            return
        db = session_factory()
        try:
            if db.get(processed_model, event_id) is not None:
                log.info("Skipping duplicate event %s", event_id)
                return
            outgoing = fn(db, event) or []
            db.add(processed_model(event_id=event_id, event_type=event["event_type"]))
            db.commit()
        except IntegrityError:
            db.rollback()
            log.info("Event %s already processed concurrently", event_id)
            return
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
        publisher.publish_many(outgoing)

    return dispatch
