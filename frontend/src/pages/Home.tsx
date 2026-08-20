import { FormEvent, useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { createProject, listProjects } from "../api";
import type { Project } from "../types";

function statusLabel(status: string): string {
  if (status === "done") return "done";
  if (status === "failed") return "failed";
  return status;
}

export default function Home() {
  const navigate = useNavigate();
  const [url, setUrl] = useState("");
  const [title, setTitle] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);

  useEffect(() => {
    listProjects()
      .then(setProjects)
      .catch(() => setProjects([]));
  }, []);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const project = await createProject({ url: url.trim() || undefined, title: title.trim() || undefined, file });
      navigate(`/projects/${project.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create project");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main>
      <section className="hero">
        <div className="kicker">Local-first shorts studio</div>
        <h1>Paste a video. Walk away with vertical clips.</h1>
        <p className="lead">
          AutoClip transcribes, scores moments, titles them, and writes 9:16 shorts with burned-in
          captions. Footage never leaves this machine. No credit packs. No monthly minute cap.
        </p>
      </section>

      <form
        className={`drop ${over ? "over" : ""}`}
        onSubmit={onSubmit}
        onDragOver={(event) => {
          event.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={(event) => {
          event.preventDefault();
          setOver(false);
          const next = event.dataTransfer.files[0];
          if (next) setFile(next);
        }}
      >
        <div className="row">
          <input
            type="text"
            placeholder="YouTube or Bilibili URL"
            value={url}
            onChange={(event) => setUrl(event.target.value)}
          />
          <input
            type="text"
            placeholder="Optional title"
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            style={{ maxWidth: 220 }}
          />
          <button type="submit" disabled={busy}>
            {busy ? "Starting…" : "Create project"}
          </button>
        </div>
        <p className="hint">
          Drop a local video anywhere on this card, or{" "}
          <label style={{ color: "var(--accent)", cursor: "pointer" }}>
            choose a file
            <input
              type="file"
              accept="video/*"
              hidden
              onChange={(event) => setFile(event.target.files?.[0] ?? null)}
            />
          </label>
          {file ? ` — ${file.name}` : ""}
        </p>
        {error ? <p className="err">{error}</p> : null}
      </form>

      <section>
        <div className="grid">
          {projects.map((project) => (
            <Link key={project.id} to={`/projects/${project.id}`} className="card">
              <span className={`badge ${project.status}`}>{statusLabel(project.status)}</span>
              <h2 style={{ marginTop: 10, fontSize: "1.15rem" }}>{project.title}</h2>
              <p className="meta">{project.message}</p>
              <div className="progress">
                <span style={{ width: `${project.progress}%` }} />
              </div>
            </Link>
          ))}
        </div>
        {projects.length === 0 ? <p className="hint">No projects yet. The first one will show up here.</p> : null}
      </section>
    </main>
  );
}
