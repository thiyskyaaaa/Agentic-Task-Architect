from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db, init_db
from app import models_db
from app.llm_service import decompose_mega_goal, refine_task
from app.schemas import CreateProjectBody, PatchTaskBody, ProjectOut, TaskNode


app = FastAPI(title="Agentic Project Planner API")


@app.on_event("startup")
def _on_startup():
    """Create SQLite tables (idempotent). Uses startup so TestClient also gets a schema."""
    init_db()

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _tasks_to_forest(tasks: list[models_db.Task]) -> list[TaskNode]:
    by_parent: dict[str | None, list[models_db.Task]] = {}
    for t in tasks:
        by_parent.setdefault(t.parent_id, []).append(t)
    for lst in by_parent.values():
        lst.sort(key=lambda x: (x.sort_order, x.title))

    def build(parent_id: str | None) -> list[TaskNode]:
        nodes: list[TaskNode] = []
        for t in by_parent.get(parent_id, []):
            nodes.append(
                TaskNode(
                    id=t.id,
                    project_id=t.project_id,
                    parent_id=t.parent_id,
                    title=t.title,
                    description=t.description,
                    estimated_hours=t.estimated_hours,
                    priority=t.priority,
                    status=t.status if t.status in ("pending", "complete") else "pending",
                    sort_order=t.sort_order,
                    children=build(t.id),
                )
            )
        return nodes

    return build(None)


@app.get("/api/health")
def health():
    return {"ok": True}


@app.get("/api/projects")
def list_projects(db: Session = Depends(get_db)):
    rows = db.scalars(select(models_db.Project).order_by(models_db.Project.created_at.desc())).all()
    return [
        {"id": p.id, "mega_goal": p.mega_goal, "created_at": p.created_at.isoformat()}
        for p in rows
    ]


@app.post("/api/projects", response_model=ProjectOut)
async def create_project(body: CreateProjectBody, db: Session = Depends(get_db)):
    try:
        llm = await decompose_mega_goal(body.mega_goal)
    except ValueError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"LLM call failed: {e}") from e

    project = models_db.Project(mega_goal=body.mega_goal.strip())
    db.add(project)
    db.flush()

    for i, item in enumerate(llm.tasks):
        db.add(
            models_db.Task(
                project_id=project.id,
                parent_id=None,
                title=item.task_name.strip(),
                description=(item.description or "").strip(),
                estimated_hours=item.estimated_hours,
                priority=item.priority,
                status="pending",
                sort_order=i,
            )
        )
    db.commit()
    db.refresh(project)
    tasks = db.scalars(select(models_db.Task).where(models_db.Task.project_id == project.id)).all()
    return ProjectOut(
        id=project.id,
        mega_goal=project.mega_goal,
        created_at=project.created_at,
        tasks=_tasks_to_forest(list(tasks)),
    )


@app.get("/api/projects/{project_id}", response_model=ProjectOut)
def get_project(project_id: str, db: Session = Depends(get_db)):
    project = db.get(models_db.Project, project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    tasks = db.scalars(select(models_db.Task).where(models_db.Task.project_id == project_id)).all()
    return ProjectOut(
        id=project.id,
        mega_goal=project.mega_goal,
        created_at=project.created_at,
        tasks=_tasks_to_forest(list(tasks)),
    )


@app.patch("/api/tasks/{task_id}")
def patch_task(task_id: str, body: PatchTaskBody, db: Session = Depends(get_db)):
    task = db.get(models_db.Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    task.status = body.status
    db.commit()
    return {"id": task.id, "status": task.status}


@app.post("/api/tasks/{task_id}/refine", response_model=ProjectOut)
async def refine_subtask(task_id: str, db: Session = Depends(get_db)):
    task = db.get(models_db.Task, task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    project = db.get(models_db.Project, task.project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    try:
        llm = await refine_task(
            mega_goal=project.mega_goal,
            parent_task_title=task.title,
            parent_task_description=task.description,
        )
    except ValueError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"LLM call failed: {e}") from e

    existing = db.scalars(
        select(models_db.Task).where(models_db.Task.parent_id == task.id)
    ).all()
    base_order = max((t.sort_order for t in existing), default=-1) + 1

    for i, item in enumerate(llm.steps):
        db.add(
            models_db.Task(
                project_id=project.id,
                parent_id=task.id,
                title=item.task_name.strip(),
                description=(item.description or "").strip(),
                estimated_hours=item.estimated_hours,
                priority=item.priority,
                status="pending",
                sort_order=base_order + i,
            )
        )
    db.commit()

    tasks = db.scalars(select(models_db.Task).where(models_db.Task.project_id == project.id)).all()
    return ProjectOut(
        id=project.id,
        mega_goal=project.mega_goal,
        created_at=project.created_at,
        tasks=_tasks_to_forest(list(tasks)),
    )
