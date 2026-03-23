import { useCallback, useEffect, useState } from "react";
import {
  createProject,
  getProject,
  listProjects,
  patchTaskStatus,
  refineTask,
  type Project,
  type ProjectSummary,
  type TaskNode,
} from "./api";

function TaskRow({
  node,
  depth,
  onToggle,
  onRefine,
  busyId,
}: {
  node: TaskNode;
  depth: number;
  onToggle: (id: string, next: "pending" | "complete") => void;
  onRefine: (id: string) => void;
  busyId: string | null;
}) {
  const done = node.status === "complete";
  return (
    <li className={`task-item depth-${Math.min(depth, 4)}`}>
      <div className="task-row">
        <label className="task-check">
          <input
            type="checkbox"
            checked={done}
            onChange={() => onToggle(node.id, done ? "pending" : "complete")}
          />
          <span className={done ? "title done" : "title"}>{node.title}</span>
        </label>
        <button
          type="button"
          className="btn btn-ghost"
          disabled={busyId !== null}
          onClick={() => onRefine(node.id)}
        >
          {busyId === node.id ? "Refining…" : "Refine"}
        </button>
      </div>
      {node.description ? <p className="desc">{node.description}</p> : null}
      <div className="meta">
        {node.priority ? <span className="pill">{node.priority}</span> : null}
        {node.estimated_hours != null ? (
          <span className="mono">~{node.estimated_hours}h</span>
        ) : null}
      </div>
      {node.children?.length ? (
        <ul className="task-children">
          {node.children.map((c) => (
            <TaskRow
              key={c.id}
              node={c}
              depth={depth + 1}
              onToggle={onToggle}
              onRefine={onRefine}
              busyId={busyId}
            />
          ))}
        </ul>
      ) : null}
    </li>
  );
}

export default function App() {
  const [summaries, setSummaries] = useState<ProjectSummary[]>([]);
  const [project, setProject] = useState<Project | null>(null);
  const [goal, setGoal] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loadingList, setLoadingList] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [busyTaskId, setBusyTaskId] = useState<string | null>(null);

  const refreshList = useCallback(async () => {
    setLoadingList(true);
    setError(null);
    try {
      setSummaries(await listProjects());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load projects");
    } finally {
      setLoadingList(false);
    }
  }, []);

  useEffect(() => {
    void refreshList();
  }, [refreshList]);

  const openProject = async (id: string) => {
    setError(null);
    try {
      setProject(await getProject(id));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load project");
    }
  };

  const onCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!goal.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      const p = await createProject(goal.trim());
      setGoal("");
      setProject(p);
      await refreshList();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Create failed");
    } finally {
      setSubmitting(false);
    }
  };

  const onToggle = async (taskId: string, next: "pending" | "complete") => {
    if (!project) return;
    setError(null);
    try {
      await patchTaskStatus(taskId, next);
      setProject(await getProject(project.id));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Update failed");
    }
  };

  const onRefine = async (taskId: string) => {
    if (!project) return;
    setBusyTaskId(taskId);
    setError(null);
    try {
      const p = await refineTask(taskId);
      setProject(p);
      await refreshList();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Refine failed");
    } finally {
      setBusyTaskId(null);
    }
  };

  return (
    <div className="layout">
      <aside className="sidebar">
        <div className="brand">
          <span className="logo">◇</span>
          <div>
            <h1>Agentic Planner</h1>
            <p className="tagline">Mega-goal → structured plan</p>
          </div>
        </div>

        <form className="new-goal" onSubmit={onCreate}>
          <label htmlFor="mega">Mega-goal</label>
          <textarea
            id="mega"
            rows={3}
            placeholder='e.g. "Build a mobile app for habit tracking"'
            value={goal}
            onChange={(e) => setGoal(e.target.value)}
          />
          <button type="submit" className="btn btn-primary" disabled={submitting}>
            {submitting ? "Decomposing…" : "Generate plan"}
          </button>
        </form>

        <div className="projects-head">
          <h2>Saved projects</h2>
          <button type="button" className="btn btn-ghost small" onClick={() => void refreshList()}>
            Refresh
          </button>
        </div>
        {loadingList ? (
          <p className="muted">Loading…</p>
        ) : summaries.length === 0 ? (
          <p className="muted">No projects yet. Add a mega-goal above.</p>
        ) : (
          <ul className="project-list">
            {summaries.map((s) => (
              <li key={s.id}>
                <button
                  type="button"
                  className={`project-pill ${project?.id === s.id ? "active" : ""}`}
                  onClick={() => void openProject(s.id)}
                >
                  <span className="truncate">{s.mega_goal}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </aside>

      <main className="main">
        {error ? <div className="banner error">{error}</div> : null}

        {!project ? (
          <section className="empty">
            <h2>Welcome</h2>
            <p>
              Enter a high-level objective on the left. The backend uses <strong>structured JSON</strong>{" "}
              from the LLM, validates it with <strong>Pydantic</strong>, then persists tasks in{" "}
              <strong>SQLite</strong> so refresh keeps your state.
            </p>
          </section>
        ) : (
          <section className="board">
            <header className="board-head">
              <div>
                <h2>Project</h2>
                <p className="mega">{project.mega_goal}</p>
              </div>
              <p className="muted mono small">id: {project.id}</p>
            </header>

            <ul className="task-root">
              {project.tasks.map((t) => (
                <TaskRow
                  key={t.id}
                  node={t}
                  depth={0}
                  onToggle={onToggle}
                  onRefine={onRefine}
                  busyId={busyTaskId}
                />
              ))}
            </ul>
          </section>
        )}
      </main>
    </div>
  );
}
