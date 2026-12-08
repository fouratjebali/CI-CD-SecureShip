from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Path, Query

from app import database
from app.config import get_settings
from app.models import Task, TaskCreate
from app.security import require_api_key
from app.metrics import MetricsMiddleware
from fastapi.responses import Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest


load_dotenv()


@asynccontextmanager
async def lifespan(app):
    get_settings()
    database.init_db()
    yield


app = FastAPI(title="SecureShip Task API", lifespan=lifespan)
app.add_middleware(MetricsMiddleware)
router = APIRouter(prefix="/tasks", dependencies=[Depends(require_api_key)])


@app.get("/")
def root():
    return {"status": "ok", "app": "SecureShip"}


@app.get("/metrics", include_in_schema=False)
def metrics():
    return Response(generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})


@app.get("/health/ready")
def ready():
    try:
        database.database_ready()
    except Exception:
        raise HTTPException(status_code=503, detail="Database unavailable") from None
    return {"status": "ready"}


@router.get("", response_model=list[Task])
def list_tasks():
    return database.list_tasks()


@router.post("", status_code=201, response_model=Task)
def create_task(task: TaskCreate):
    return database.create_task(task.title, task.description)


@router.get("/search", response_model=list[Task])
def search_task(title: str = Query(min_length=1, max_length=200)):
    return database.get_task_by_title_safe(title)


@router.get("/{task_id}", response_model=Task)
def get_task(task_id: int = Path(gt=0)):
    task = database.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.put("/{task_id}/done", response_model=Task)
def complete_task(task_id: int = Path(gt=0)):
    task = database.complete_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.delete("/{task_id}")
def delete_task(task_id: int = Path(gt=0)):
    if not database.delete_task(task_id):
        raise HTTPException(status_code=404, detail="Task not found")
    return {"message": "Task deleted"}


app.include_router(router)
