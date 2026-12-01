import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import update
from sqlalchemy.exc import SQLAlchemyError

from .config import settings
from .database import Base, SessionLocal, engine
from .models import Inspection
from .routes import auth, dashboard, dev, devices, employees, inspections, ppe_rules, preview, station
from .services.dev_mqtt import debug_mqtt_monitor
from .services.mqtt import mqtt_publisher

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    with SessionLocal.begin() as db:
        db.execute(update(Inspection).where(Inspection.status == "processing").values(
            status="error", error="Análise interrompida pelo reinício do servidor."
        ))
    if settings.seed_demo:
        from .seed import seed
        seed()
    mqtt_publisher.start()
    debug_mqtt_monitor.start()
    try:
        yield
    finally:
        debug_mqtt_monitor.stop()
        mqtt_publisher.stop()


app = FastAPI(title="SafeBox EPI API", lifespan=lifespan)
for router in (auth.router, employees.router, ppe_rules.router, devices.router,
               inspections.router, preview.router, station.router, dashboard.router, dev.router):
    app.include_router(router)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.exception_handler(SQLAlchemyError)
async def database_error(request, exc):
    logger.exception("Erro de banco de dados", exc_info=exc)
    return JSONResponse(status_code=503, content={"detail": "Banco de dados indisponível"})


FRONTEND_DIR = Path(__file__).resolve().parent / "static"
if FRONTEND_DIR.is_dir():
    assets = FRONTEND_DIR / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def frontend(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Rota não encontrada"})
        path = FRONTEND_DIR / full_path
        if path.is_file() and path.resolve().is_relative_to(FRONTEND_DIR.resolve()):
            return FileResponse(path)
        return FileResponse(FRONTEND_DIR / "index.html")
