import json
import re
from typing import Any

import httpx
from pydantic import ValidationError

from app.config import settings
from app.schemas import LLMTaskItem, MegaGoalLLMResponse, RefineLLMResponse


SYSTEM_DECOMPOSE = """You are a Project Management API, not a chat assistant.

Your job: break a high-level objective into 5 to 8 concrete sub-tasks.

Rules:
- Respond with ONE JSON object only. No markdown fences, no prose before or after.
- Keys must be exactly: "tasks" (array of objects).
- Each object must have: "task_name" (string), "description" (string).
- Optional fields per task: "estimated_hours" (number >= 0), "priority" (short string like "high"|"medium"|"low").
- Tasks must be logical, ordered, and actionable for a real project."""

SYSTEM_REFINE = """You are a Project Management API.

The user selected ONE existing task from a project plan. Break that task into 2 to 5 smaller, concrete steps.

Rules:
- Respond with ONE JSON object only. No markdown fences, no prose before or after.
- Keys must be exactly: "steps" (array of objects).
- Each object must have: "task_name" (string), "description" (string).
- Optional: "estimated_hours" (number >= 0), "priority" (short string)."""


def _extract_json_object(text: str) -> dict[str, Any]:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text)
    if fence:
        text = fence.group(1).strip()
    # Try direct parse
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
    except json.JSONDecodeError:
        pass
    # Fallback: first { ... } block
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return json.loads(text[start : end + 1])
    raise ValueError("No JSON object found in model output")


async def _chat_completion(messages: list[dict[str, str]]) -> str:
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not set")

    url = settings.openai_base_url.rstrip("/") + "/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.openai_api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": settings.openai_model,
        "messages": messages,
        "temperature": 0.4,
        "response_format": {"type": "json_object"},
    }
    async with httpx.AsyncClient(timeout=120.0) as client:
        r = await client.post(url, headers=headers, json=payload)
        r.raise_for_status()
        body = r.json()
    try:
        return body["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as e:
        raise RuntimeError(f"Unexpected API response: {body}") from e


def _mock_decompose(mega_goal: str) -> MegaGoalLLMResponse:
    goal = mega_goal.strip()[:80]
    items = [
        LLMTaskItem(
            task_name="Clarify scope & success criteria",
            description=f"Define what 'done' means for: {goal}. List must-haves vs nice-to-haves.",
            estimated_hours=4.0,
            priority="high",
        ),
        LLMTaskItem(
            task_name="Research & competitive scan",
            description="Identify similar solutions, risks, and constraints (tech, time, budget).",
            estimated_hours=6.0,
            priority="medium",
        ),
        LLMTaskItem(
            task_name="Architecture & tech stack",
            description="Pick core technologies, data model sketch, and integration points.",
            estimated_hours=8.0,
            priority="high",
        ),
        LLMTaskItem(
            task_name="Milestone plan",
            description="Split work into milestones with dates and owners (even if solo).",
            estimated_hours=4.0,
            priority="medium",
        ),
        LLMTaskItem(
            task_name="Build vertical slice",
            description="Implement one end-to-end path to validate assumptions early.",
            estimated_hours=16.0,
            priority="high",
        ),
        LLMTaskItem(
            task_name="Testing & quality bar",
            description="Define test strategy: unit/integration/manual checks for critical flows.",
            estimated_hours=6.0,
            priority="medium",
        ),
        LLMTaskItem(
            task_name="Launch checklist",
            description="Deployment, monitoring, rollback, and documentation for users.",
            estimated_hours=6.0,
            priority="low",
        ),
    ]
    return MegaGoalLLMResponse(tasks=items[:7])


def _mock_refine(task_title: str, task_description: str, mega_goal: str) -> RefineLLMResponse:
    return RefineLLMResponse(
        steps=[
            LLMTaskItem(
                task_name=f"Prep: gather inputs for “{task_title[:40]}”",
                description="Collect context from stakeholders and link to parent goal.",
                estimated_hours=1.0,
                priority="high",
            ),
            LLMTaskItem(
                task_name="Execute core work",
                description=task_description[:200] or "Do the main implementation or analysis work.",
                estimated_hours=4.0,
                priority="high",
            ),
            LLMTaskItem(
                task_name="Review & handoff",
                description=f"Validate outcome against mega-goal: {mega_goal[:120]}",
                estimated_hours=1.5,
                priority="medium",
            ),
        ]
    )


async def decompose_mega_goal(mega_goal: str) -> MegaGoalLLMResponse:
    if not settings.openai_api_key:
        return _mock_decompose(mega_goal)

    user = json.dumps({"mega_goal": mega_goal}, ensure_ascii=False)
    messages = [
        {"role": "system", "content": SYSTEM_DECOMPOSE},
        {"role": "user", "content": user},
    ]
    raw = await _chat_completion(messages)
    data = _extract_json_object(raw)
    try:
        return MegaGoalLLMResponse.model_validate(data)
    except ValidationError as e:
        raise ValueError(f"Model JSON failed validation: {e}") from e


async def refine_task(*, mega_goal: str, parent_task_title: str, parent_task_description: str) -> RefineLLMResponse:
    if not settings.openai_api_key:
        return _mock_refine(parent_task_title, parent_task_description, mega_goal)

    user = json.dumps(
        {
            "mega_goal": mega_goal,
            "task_to_refine": {
                "task_name": parent_task_title,
                "description": parent_task_description,
            },
        },
        ensure_ascii=False,
    )
    messages = [
        {"role": "system", "content": SYSTEM_REFINE},
        {"role": "user", "content": user},
    ]
    raw = await _chat_completion(messages)
    data = _extract_json_object(raw)
    try:
        return RefineLLMResponse.model_validate(data)
    except ValidationError as e:
        raise ValueError(f"Model JSON failed validation: {e}") from e
