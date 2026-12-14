import logging
import os
from typing import Optional
from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.responses import HTMLResponse, FileResponse
from pydantic import BaseModel, Field

import db
from queue_client import check_rabbitmq_health
from producer import resolve_publish_delay, send_load, send_loads_batch

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [API] %(message)s"
)
logger = logging.getLogger("api")

app = FastAPI(title="GitOps Demo App API", version="2.0.0")

ENVIRONMENT = os.getenv("ENVIRONMENT", "dev")


class LoadRequest(BaseModel):
    item_count: int = Field(default=10, ge=1, le=5000, description="Number of items in the load")
    item_size_bytes: int = Field(default=64, ge=0, le=10240, description="Size in bytes per item")
    source: str = Field(default="web-ui", description="Source identifier")
    batch_count: int = Field(default=1, ge=1, le=100, description="Number of messages to publish in batch")
    publish_delay_seconds: Optional[float] = Field(
        default=None,
        ge=0.0,
        le=30.0,
        description="Delay in seconds between each publish (uses PUBLISH_DELAY_SECONDS if omitted)",
    )


@app.on_event("startup")
def startup_event():
    logger.info(f"Starting API in environment: {ENVIRONMENT}")
    db.init_db()


@app.get("/", response_class=HTMLResponse)
def get_root():
    """Return the application frontend."""
    html_path = os.path.join(os.path.dirname(__file__), "index.html")
    if os.path.exists(html_path):
        return FileResponse(html_path)
    return "<h1>GitOps Demo App</h1><p>index.html not found.</p>"


@app.get("/api/status")
def get_status():
    """Return service health status for Web API, PostgreSQL, and RabbitMQ."""
    db_ok, db_msg = db.check_db_health()
    rmq_ok, rmq_msg = check_rabbitmq_health()

    return {
        "environment": ENVIRONMENT,
        "services": {
            "api": {"status": "ok", "message": "Operational"},
            "database": {"status": "ok" if db_ok else "error", "message": db_msg},
            "rabbitmq": {"status": "ok" if rmq_ok else "error", "message": rmq_msg},
        },
    }


@app.get("/api/loads")
def list_loads(limit: int = 50):
    """Return processed loads stored in the database."""
    try:
        loads = db.get_loads(limit=limit)
        return {"total": len(loads), "loads": loads}
    except Exception as e:
        logger.error(f"Error querying database: {e}")
        raise HTTPException(status_code=500, detail=str(e))


def _publish_batch_background(
    batch_count: int,
    item_count: int,
    item_size_bytes: int,
    source: str,
    publish_delay: Optional[float],
):
    try:
        send_loads_batch(
            batch_count=batch_count,
            item_count=item_count,
            item_size_bytes=item_size_bytes,
            source=source,
            publish_delay=publish_delay,
        )
    except Exception as e:
        logger.error(f"Error publishing batch to RabbitMQ: {e}", exc_info=True)


@app.post("/api/payloads")
def trigger_load(req: LoadRequest, background_tasks: BackgroundTasks):
    """Generate one or more loads with the requested specifications and publish them to RabbitMQ."""
    try:
        delay_used = resolve_publish_delay(req.publish_delay_seconds)

        if req.batch_count > 1:
            rmq_ok, rmq_msg = check_rabbitmq_health()
            if not rmq_ok:
                raise HTTPException(status_code=503, detail=f"RabbitMQ unavailable: {rmq_msg}")

            background_tasks.add_task(
                _publish_batch_background,
                batch_count=req.batch_count,
                item_count=req.item_count,
                item_size_bytes=req.item_size_bytes,
                source=req.source,
                publish_delay=delay_used,
            )
            return {
                "message": f"Batch publish of {req.batch_count} loads started (delay: {delay_used:.1f}s)!",
                "batch_count": req.batch_count,
                "item_count": req.item_count,
                "publish_delay_seconds": delay_used,
            }

        payload = send_load(
            item_count=req.item_count,
            item_size_bytes=req.item_size_bytes,
            source=req.source,
            publish_delay=delay_used,
        )
        return {
            "message": "Load queued in RabbitMQ successfully!",
            "batch_count": 1,
            "payload_id": payload["payload_id"],
            "item_count": payload["item_count"],
            "payload_size_bytes": payload["payload_size_bytes"],
            "publish_delay_seconds": delay_used,
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error publishing load to RabbitMQ: {e}")
        raise HTTPException(status_code=500, detail=f"Error sending load: {e}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=80, reload=False)

