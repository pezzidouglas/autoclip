import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { clipFileUrl, connectProjectLive, getProject } from "../api";
import type { Project } from "../types";

const STAGES = ["queued", "ingest", "transcript", "analyze", "export", "done"];

function formatTime(seconds: number): string {
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m}:${s.toString().padStart(2, "0")}`;
}

export default function ProjectPage() {
  const { id } = useParams();
  const [project, setProject] = useState<Project | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) return;
    let stop: (() => void) | undefined;
    getProject(id)
      .then((data) => {
        setProject(data);
        stop = connectProjectLive(id, setProject);
      })
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Not found"));

    const poll = window.setInterval(() => {
      getProject(id)
        .then(setProject)
        .catch(() => undefined);
    }, 2000);

    return () => {
      window.clearInterval(poll);
      stop?.();
    };
  }, [id]);

  const activeStage = project?.stage ?? "queued";
  const stageIndex = useMemo(() => STAGES.indexOf(activeStage), [activeStage]);

  if (error) return <p className="err">{error}</p>;
  if (!project) return <p className="hint">Loading project…</p>;

  return (
    <main>
      <p className="kicker">
        <Link to="/">Studio</Link> / project
      </p>
      <h1>{project.title}</h1>
      <p className="lead">{project.message}</p>
      <div className="progress">
        <span style={{ width: `${project.progress}%` }} />
      </div>
      <div className="stages">
        {STAGES.map((stage, index) => (
          <span key={stage} className={`stage ${index <= stageIndex ? "on" : ""}`}>
            {stage}
          </span>
        ))}
      </div>
      {project.error ? <p className="err">{project.error}</p> : null}
      <p className="meta">
        {project.source_type === "url" ? project.source_url : project.source_filename} ·{" "}
        {project.duration_seconds ? `${Math.round(project.duration_seconds)}s source` : "duration pending"}
      </p>

      <section style={{ marginTop: 28 }}>
        <h2>Clips</h2>
        <div className="clip-list">
          {project.clips.map((clip) => (
            <article key={clip.id} className="clip">
              <div className="score">{Math.round(clip.score)}</div>
              <div>
                <strong>{clip.title}</strong>
                <p className="meta">
                  {formatTime(clip.start_seconds)}–{formatTime(clip.end_seconds)} · {clip.hook}
                </p>
                <p className="reasons">{clip.reasons.join(" · ")}</p>
              </div>
              {clip.ready ? (
                <a className="ghost" href={clipFileUrl(project.id, clip.id)} style={{ display: "inline-block" }}>
                  <button type="button" className="ghost">
                    Download
                  </button>
                </a>
              ) : (
                <span className="meta">rendering</span>
              )}
            </article>
          ))}
        </div>
        {project.clips.length === 0 ? (
          <p className="hint">Clips appear here after scoring and FFmpeg export finish.</p>
        ) : null}
      </section>

      {project.outline.length > 0 ? (
        <section style={{ marginTop: 32 }}>
          <h2>Outline</h2>
          <div className="grid">
            {project.outline.map((item, index) => (
              <div key={index} className="card">
                <span className="badge">{String(item.score ?? "")}</span>
                <h2 style={{ fontSize: "1.05rem", marginTop: 8 }}>{String(item.title ?? `Beat ${index + 1}`)}</h2>
                <p className="meta">
                  {formatTime(Number(item.start ?? 0))}–{formatTime(Number(item.end ?? 0))}
                </p>
              </div>
            ))}
          </div>
        </section>
      ) : null}
    </main>
  );
}
