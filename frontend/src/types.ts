export type Clip = {
  id: string;
  rank: number;
  title: string;
  start_seconds: number;
  end_seconds: number;
  score: number;
  hook: string;
  reasons: string[];
  download_url: string | null;
  ready: boolean;
};

export type Project = {
  id: string;
  title: string;
  source_type: string;
  source_url: string | null;
  source_filename: string | null;
  status: string;
  stage: string;
  progress: number;
  message: string;
  error: string | null;
  duration_seconds: number | null;
  created_at: string;
  updated_at: string;
  outline: Array<Record<string, unknown>>;
  transcript: Array<{ start: number; end: number; text: string }>;
  clips: Clip[];
};

export type Settings = {
  llm_provider: "none" | "openai" | "gemini" | "qwen" | "siliconflow";
  llm_api_key_set: boolean;
  llm_api_key_masked: string;
  llm_model: string;
  llm_base_url: string;
  max_clips: number;
  min_clip_seconds: number;
  max_clip_seconds: number;
  stored_in: string;
};
