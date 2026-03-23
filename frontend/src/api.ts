const base = import.meta.env.VITE_API_BASE ?? "";

export type TaskNode = {
  id: string;
  project_id: string;
  parent_id: string | null;
  title: string;
  description: string;
  estimated_hours: number | null;
  priority: string | null;
  status: "pending" | "complete";
  sort_order: number;
  children: TaskNode[];
};

export type Project = {
  id: string;
  mega_goal: string;
  created_at: string;
  tasks: TaskNode[];
};

export type ProjectSummary = {
  id: string;
  mega_goal: string;
  created_at: string;
};

async function handle<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const j = await res.json();
      if (j?.detail) detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export async function listProjects(): Promise<ProjectSummary[]> {
  const res = await fetch(`${base}/api/projects`);
  return handle(res);
}

export async function createProject(mega_goal: string): Promise<Project> {
  const res = await fetch(`${base}/api/projects`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mega_goal }),
  });
  return handle(res);
}

export async function getProject(id: string): Promise<Project> {
  const res = await fetch(`${base}/api/projects/${encodeURIComponent(id)}`);
  return handle(res);
}

export async function patchTaskStatus(
  taskId: string,
  status: "pending" | "complete"
): Promise<{ id: string; status: string }> {
  const res = await fetch(`${base}/api/tasks/${encodeURIComponent(taskId)}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status }),
  });
  return handle(res);
}

export async function refineTask(taskId: string): Promise<Project> {
  const res = await fetch(`${base}/api/tasks/${encodeURIComponent(taskId)}/refine`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
  });
  return handle(res);
}
