import { FormEvent, useEffect, useState } from "react";
import { getSettings, saveSettings } from "../api";
import type { Settings } from "../types";

const PROVIDERS = [
  { id: "none", label: "None — heuristic scoring only" },
  { id: "openai", label: "OpenAI" },
  { id: "gemini", label: "Google Gemini" },
  { id: "qwen", label: "Alibaba Qwen (DashScope)" },
  { id: "siliconflow", label: "SiliconFlow" },
] as const;

export default function SettingsPage() {
  const [settings, setSettings] = useState<Settings | null>(null);
  const [keyInput, setKeyInput] = useState("");
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getSettings().then(setSettings).catch((err: unknown) => {
      setError(err instanceof Error ? err.message : "Could not load settings");
    });
  }, []);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!settings) return;
    setSaved(false);
    setError(null);
    try {
      const next = await saveSettings({
        llm_provider: settings.llm_provider,
        llm_model: settings.llm_model,
        llm_base_url: settings.llm_base_url,
        max_clips: settings.max_clips,
        min_clip_seconds: settings.min_clip_seconds,
        max_clip_seconds: settings.max_clip_seconds,
        llm_api_key: keyInput || undefined,
      });
      setSettings(next);
      setKeyInput("");
      setSaved(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Save failed");
    }
  }

  if (!settings) return <p className="hint">Loading settings…</p>;

  return (
    <main>
      <div className="kicker">Local configuration</div>
      <h1>Settings</h1>
      <p className="lead">
        Keys stay in local SQLite (and optional <code>.env</code>). They are never committed and
        are masked when read back. Switch providers anytime — there is no vendor lock-in.
      </p>

      <form className="form" onSubmit={onSubmit} style={{ marginTop: 24 }}>
        <label>
          LLM provider
          <select
            value={settings.llm_provider}
            onChange={(event) =>
              setSettings({ ...settings, llm_provider: event.target.value as Settings["llm_provider"] })
            }
          >
            {PROVIDERS.map((provider) => (
              <option key={provider.id} value={provider.id}>
                {provider.label}
              </option>
            ))}
          </select>
        </label>
        <label>
          API key {settings.llm_api_key_set ? `(stored: ${settings.llm_api_key_masked})` : ""}
          <input
            type="password"
            value={keyInput}
            placeholder={settings.llm_api_key_set ? "Leave blank to keep the stored key" : "Paste key"}
            onChange={(event) => setKeyInput(event.target.value)}
            autoComplete="off"
          />
        </label>
        <label>
          Model name (blank = provider default)
          <input
            type="text"
            value={settings.llm_model}
            onChange={(event) => setSettings({ ...settings, llm_model: event.target.value })}
          />
        </label>
        <label>
          Optional OpenAI-compatible base URL
          <input
            type="text"
            value={settings.llm_base_url}
            onChange={(event) => setSettings({ ...settings, llm_base_url: event.target.value })}
          />
        </label>
        <label>
          Max clips
          <input
            type="number"
            min={1}
            max={20}
            value={settings.max_clips}
            onChange={(event) => setSettings({ ...settings, max_clips: Number(event.target.value) })}
          />
        </label>
        <div className="row">
          <label>
            Min seconds
            <input
              type="number"
              min={5}
              max={60}
              value={settings.min_clip_seconds}
              onChange={(event) => setSettings({ ...settings, min_clip_seconds: Number(event.target.value) })}
            />
          </label>
          <label>
            Max seconds
            <input
              type="number"
              min={10}
              max={90}
              value={settings.max_clip_seconds}
              onChange={(event) => setSettings({ ...settings, max_clip_seconds: Number(event.target.value) })}
            />
          </label>
        </div>
        <button type="submit">Save locally</button>
        {saved ? <p className="ok">Saved. {settings.stored_in}</p> : null}
        {error ? <p className="err">{error}</p> : null}
      </form>
    </main>
  );
}
