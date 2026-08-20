import type { Project, Settings } from "./types";

async function parse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  return response.json() as Promise<T>;
}

export function listProjects(): Promise<Project[]> {
  return fetch("/api/projects").then((res) => parse<Project[]>(res));
}

export function getProject(id: string): Promise<Project> {
  return fetch(`/api/projects/${id}`).then((res) => parse<Project>(res));
}

export async function createProject(input: {
  url?: string;
  title?: string;
  file?: File | null;
}): Promise<Project> {
  const body = new FormData();
  if (input.url) body.append("url", input.url);
  if (input.title) body.append("title", input.title);
  if (input.file) body.append("file", input.file);
  const response = await fetch("/api/projects", { method: "POST", body });
  return parse<Project>(response);
}

export function getSettings(): Promise<Settings> {
  return fetch("/api/settings").then((res) => parse<Settings>(res));
}

export function saveSettings(payload: Record<string, unknown>): Promise<Settings> {
  return fetch("/api/settings", {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  }).then((res) => parse<Settings>(res));
}

export function clipFileUrl(projectId: string, clipId: string): string {
  return `/api/projects/${projectId}/clips/${clipId}/file`;
}

export function connectProjectLive(
  projectId: string,
  onEvent: (project: Project) => void,
): () => void {
  const protocol = window.location.protocol === "https:" ? "wss" : "ws";
  const socket = new WebSocket(`${protocol}://${window.location.host}/api/projects/${projectId}/live`);
  socket.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data) as Project;
      if (data.id) onEvent(data);
    } catch {
      /* ignore malformed frames */
    }
  };
  return () => socket.close();
}
