from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException

from app import database
from app.config import get_settings
from app.models import Task, TaskCreate


load_dotenv()


@asynccontextmanager
async def lifespan(app):
    get_settings()
    database.init_db()
    yield


app = FastAPI(title="SecureShip Task API", lifespan=lifespan)


@app.get("/")
def root():
    return {"status": "ok", "app": "SecureShip"}


@app.get("/health/ready")
def ready():
    try:
        database.database_ready()
    except Exception:
        raise HTTPException(status_code=503, detail="Database unavailable") from None
    return {"status": "ready"}


@app.get("/tasks", response_model=list[Task])
def list_tasks():
    return database.list_tasks()


@app.post("/tasks", status_code=201, response_model=Task)
def create_task(task: TaskCreate):
    return database.create_task(task.title, task.description)


@app.get("/tasks/search", response_model=list[Task])
def search_task(title: str):
    return database.get_task_by_title_safe(title)


@app.get("/tasks/{task_id}", response_model=Task)
def get_task(task_id: int):
    task = database.get_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@app.put("/tasks/{task_id}/done", response_model=Task)
def complete_task(task_id: int):
    task = database.complete_task(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@app.delete("/tasks/{task_id}")
def delete_task(task_id: int):
    if not database.delete_task(task_id):
        raise HTTPException(status_code=404, detail="Task not found")
    return {"message": "Task deleted"}
