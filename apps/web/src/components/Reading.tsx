import { useRef, useState } from "react";
import { ArrowLeft, ArrowRight, ChevronDown, Leaf, Share2 } from "lucide-react";
import type { AskEdition, DailyEntry } from "@/lib/api";
import { copy, type Language } from "@/lib/copy";
import { ReadingCard, sourceLabel } from "./ReadingCard";

type ReadingProps = { data: AskEdition | DailyEntry; lang: Language };

export function Reading({ data, lang }: ReadingProps) {
  const t = copy[lang];
  const notes = useRef<HTMLElement>(null);
  const [shareState, setShareState] = useState<"copied" | "error" | null>(null);
  const [index, setIndex] = useState(0);
  const daily = "entry_date" in data;
  const title = daily ? data.theme_label : data.theme_labels.join(" · ");
  const passages = [...(daily ? [data.canonical] : data.canonical), data.thomas];
  const questions = data.reflection_questions_ai_assisted;
  const details = [
    [t.gospelNote, data.plain_reading_ai_assisted],
    [t.thomasNote, data.deeper_reading_ai_assisted],
    [t.why, data.why_matched_ai_assisted],
    [t.tension, data.tension_ai_assisted],
  ];

  async function share() {
    // Only the displayed reading is shared. Never include a draft, request metadata or session ID.
    const text = [
      "Gospel Lens" + (daily ? " · " + data.entry_date : ""),
      ...passages.map((p) => `${p.ref_label} · ${sourceLabel(p, lang)}\n${p.primary_text}`),
      t.ai, data.interpretation_ai_assisted, data.practical_step_ai_assisted, ...questions,
    ].filter(Boolean).join("\n\n");
    try {
      if (navigator.share) {
        await navigator.share({ title: "Gospel Lens", text });
        return;
      }
      await navigator.clipboard.writeText(text);
      setShareState("copied");
      setTimeout(() => setShareState(null), 2200);
    } catch (error) {
      if (error instanceof Error && error.name === "AbortError") return;
      setShareState("error");
    }
  }

  return (
    <article className="reading">
      <div className="reading-head">
        <h2>{title || t.result}</h2>
        <button className="text-link" onClick={share}>
          <Share2 size={16} aria-hidden />{shareState === "copied" ? t.copied : t.share}
        </button>
      </div>
      {shareState === "error" && <p role="alert">{t.shareError}</p>}
      {data.language !== lang && <p role="status">{t.englishNote}</p>}
      {daily && (
        <p className="rationale" lang={data.language}>
          {data.daily_rationale_ai_assisted} <small lang={lang}>({t.ai})</small>
        </p>
      )}
      <div className="flex items-center justify-between mb-2">
        <h3 className="eyebrow !mb-0">{t.sources}</h3>
        <button className="text-link" onClick={() => {
          notes.current?.focus({ preventScroll: true });
          notes.current?.scrollIntoView({ block: "start" });
        }}>{t.skip} <ChevronDown size={16} aria-hidden /></button>
      </div>
      {passages.map((p) => <ReadingCard key={p.id} passage={p} lang={lang} />)}
      <section className="notes outline-none" ref={notes} aria-label={t.ai} tabIndex={-1}>
        <h3 className="eyebrow">{t.ai}</h3>
        <p className="insight" lang={data.language}>{data.interpretation_ai_assisted}</p>
        {data.practical_step_ai_assisted && (
          <div className="step">
            <h4><Leaf size={17} aria-hidden />{t.step}</h4>
            <p lang={data.language}>{data.practical_step_ai_assisted}</p>
          </div>
        )}
        <div className="questions">
          <h4>{t.questions}</h4>
          <p aria-live="polite" lang={data.language}>{questions[index]}</p>
          <div>
            <button aria-label={t.prev} disabled={index === 0} onClick={() => setIndex(index - 1)}><ArrowLeft size={18} /></button>
            <span>{t.number} {index + 1} / {questions.length}</span>
            <button aria-label={t.next} disabled={index >= questions.length - 1} onClick={() => setIndex(index + 1)}><ArrowRight size={18} /></button>
          </div>
        </div>
        <details>
          <summary>{t.more}<ChevronDown size={17} aria-hidden /></summary>
          {details.map(([label, text]) => text && (
            <div className="note" key={label}>
              <h4>{label}</h4><p lang={data.language}>{text}</p>
            </div>
          ))}
          <small>{t.aiNote} {t.model} · {data.generation_model} · {data.generation_prompt_version}</small>
        </details>
      </section>
    </article>
  );
}
