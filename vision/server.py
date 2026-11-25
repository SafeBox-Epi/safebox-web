"""HTTP wrapper around safebox-ia's analyze_image; the model code stays in safebox-ia."""
import logging
from contextlib import asynccontextmanager
from io import BytesIO

from fastapi import FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from PIL import Image

from app import analyze_image

logger = logging.getLogger("safebox.vision")
state = {"ready": False, "error": None}


def warm_up() -> None:
    """Load and verify the model before the first inspection arrives."""
    try:
        output = BytesIO()
        Image.new("RGB", (64, 64), "white").save(output, "JPEG")
        analyze_image(output.getvalue())
        state.update(ready=True, error=None)
    except Exception as exc:  # reported by /health; requests retry the load
        logger.exception("Falha ao carregar o modelo")
        state.update(ready=False, error=str(exc)[:300])


@asynccontextmanager
async def lifespan(_: FastAPI):
    await run_in_threadpool(warm_up)
    yield


app = FastAPI(title="SafeBox Vision", lifespan=lifespan)


@app.get("/health")
def health():
    return {"ready": state["ready"], "error": state["error"]}


@app.post("/analyze")
async def analyze(request: Request):
    image = await request.body()
    if not image:
        raise HTTPException(422, "Envie os bytes da imagem no corpo da requisição")
    try:
        result = await run_in_threadpool(analyze_image, image)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    state.update(ready=True, error=None)
    return result
