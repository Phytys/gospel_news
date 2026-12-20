/** Public reading shapes returned by the FastAPI v1 endpoints. */
export type Language = "en" | "sv";

export interface Passage {
  id: string;
  ref_label: string;
  tradition: "canonical" | "thomas";
  primary_text: string;
  language: Language;
  source_translation: string;
  theme_tags: string[];
  book: string;
}

export interface Reflection {
  language: Language;
  thomas: Passage & { noncanonical_label: string };
  interpretation_ai_assisted: string;
  plain_reading_ai_assisted: string;
  deeper_reading_ai_assisted: string;
  why_matched_ai_assisted: string;
  tension_ai_assisted: string | null;
  practical_step_ai_assisted: string | null;
  reflection_questions_ai_assisted: string[];
  generation_model: string;
  generation_prompt_version: string;
}

export interface AskEdition extends Reflection {
  canonical: Passage[];
  theme_labels: string[];
}

export interface AskResponse extends AskEdition {
  session_id: string;
  alternate: AskEdition;
  relations: Array<{ id: string; relation_label: "Resonates with" | "Deepens" | "Contrasts with" | "Grounds" }>;
  confidence_notes: null;
}

export interface DailyResponse extends Reflection {
  entry_date: string;
  theme_label: string;
  daily_rationale_ai_assisted: string;
  canonical: Passage;
}
