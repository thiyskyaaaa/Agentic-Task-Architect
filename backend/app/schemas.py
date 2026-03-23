from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


# --- LLM contract (structured output) ---
class LLMTaskItem(BaseModel):
    task_name: str = Field(..., min_length=1, max_length=512)
    description: str = Field(default="")
    estimated_hours: float | None = Field(default=None, ge=0)
    priority: str | None = Field(default=None, max_length=64)


class MegaGoalLLMResponse(BaseModel):
    """AI must return exactly this shape for initial decomposition."""

    tasks: list[LLMTaskItem] = Field(..., min_length=5, max_length=8)


class RefineLLMResponse(BaseModel):
    """AI must return exactly this shape when refining one task."""

    steps: list[LLMTaskItem] = Field(..., min_length=2, max_length=5)


# --- API payloads ---
class CreateProjectBody(BaseModel):
    mega_goal: str = Field(..., min_length=3, max_length=4000)


class PatchTaskBody(BaseModel):
    status: Literal["pending", "complete"]


# --- API responses ---
class TaskNode(BaseModel):
    id: str
    project_id: str
    parent_id: str | None
    title: str
    description: str
    estimated_hours: float | None
    priority: str | None
    status: Literal["pending", "complete"]
    sort_order: int
    children: list["TaskNode"] = Field(default_factory=list)


TaskNode.model_rebuild()


class ProjectOut(BaseModel):
    id: str
    mega_goal: str
    created_at: datetime
    tasks: list[TaskNode]
