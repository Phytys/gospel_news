import type { Language } from "./copy";
import type { MapPoint } from "@/components/MapExplorer";

const base = (process.env.NEXT_PUBLIC_API_URL ?? "").trim().replace(/\/$/, "");

export class RequestError extends Error {
  constructor(public status: number) {
    super(`HTTP ${status}`);
  }
}

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${base}/api/v1/${path}`, { cache: "no-store", ...options });
  if (!response.ok) throw new RequestError(response.status);
  return response.json();
}

export type Passage = {
  id: string;
  ref_label: string;
  primary_text: string;
  language: Language;
  source_translation: string;
  tradition: "canonical" | "thomas";
};

export type Notes = {
  language: Language;
  thomas: Passage;
  interpretation_ai_assisted: string;
  plain_reading_ai_assisted: string;
  deeper_reading_ai_assisted: string;
  why_matched_ai_assisted: string;
  tension_ai_assisted: string | null;
  practical_step_ai_assisted?: string | null;
  reflection_questions_ai_assisted: string[];
  generation_model: string;
  generation_prompt_version: string;
};

export type AskEdition = Notes & { canonical: Passage[]; theme_labels: string[] };
export type AskResponse = AskEdition & { session_id: string; alternate: AskEdition };

export function postAsk({ text, language }: { text: string; language: Language }) {
  return request<AskResponse>("ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text, language, save_prompt: false, timezone: Intl.DateTimeFormat().resolvedOptions().timeZone }),
  });
}

export type DailyArchiveRow = { entry_date: string; theme_label: string };
export type DailyEntry = Notes & DailyArchiveRow & { canonical: Passage; daily_rationale_ai_assisted: string };

export function getDailyArchive(lang: Language) {
  return request<{ entries: DailyArchiveRow[] }>(`daily/archive?language=${lang}`);
}

export function localCalendarDateIso(): string {
  const d = new Date();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${d.getFullYear()}-${m}-${day}`;
}

export function getDaily(date: string, lang: Language) {
  return request<DailyEntry>(`daily?d=${encodeURIComponent(date)}&language=${lang}`);
}

export function getMap() {
  return request<{ points: MapPoint[] }>("map?tradition=all");
}

export function getNode(id: string, lang: Language) {
  return request<Passage>(`map/node/${encodeURIComponent(id)}?language=${lang}`);
}
