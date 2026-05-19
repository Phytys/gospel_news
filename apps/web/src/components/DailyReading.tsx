import { useState } from "react";
import type { DailyEntry } from "@/lib/api";
import { ReadingCard } from "./ReadingCard";

function shareText(data: DailyEntry): string {
  const lines: string[] = [
    `Gospel Resonance — ${data.entry_date}`,
    `Theme: ${data.theme_label}`,
    "",
  ];
  if (data.canonical) {
    lines.push(`${data.canonical.ref_label ?? "Gospel passage"}:`);
    lines.push(data.canonical.primary_text);
    lines.push("");
  }
  if (data.thomas) {
    lines.push(`${data.thomas.ref_label ?? "Thomas saying"} (noncanonical):`);
    lines.push(data.thomas.primary_text);
    lines.push("");
  }
  if (data.interpretation_ai_assisted) {
    lines.push("Side by side (AI-assisted):");
    lines.push(data.interpretation_ai_assisted);
    lines.push("");
  }
  if (data.reflection_questions_ai_assisted?.length) {
    lines.push("Gentle questions:");
    data.reflection_questions_ai_assisted.forEach((q) => lines.push(`  • ${q}`));
  }
  return lines.join("\n");
}

export function DailyReading({ data }: { data: DailyEntry }) {
  const [copied, setCopied] = useState(false);

  const handleShare = async () => {
    const text = shareText(data);
    if (navigator.share) {
      try {
        await navigator.share({ title: `Gospel Resonance — ${data.theme_label}`, text });
        return;
      } catch {}
    }
    await navigator.clipboard.writeText(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <article className="space-y-8">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="text-sm text-muted">{data.entry_date}</p>
          <h2 className="font-serif text-2xl capitalize">{data.theme_label}</h2>
        </div>
        <button
          type="button"
          onClick={handleShare}
          className="rounded border border-ink/15 px-3 py-1.5 text-xs text-muted hover:text-ink hover:bg-white/60 transition-colors mt-1"
        >
          {copied ? "Copied" : "Share"}
        </button>
      </div>

      <p className="text-sm italic text-ink/90 leading-relaxed border-l-2 border-accent/40 pl-4">
        <span className="font-sans not-italic text-xs uppercase tracking-wide text-muted block mb-1">
          A short note on this theme
        </span>
        {data.daily_rationale_ai_assisted}{" "}
        <span className="text-xs not-italic text-muted">(AI-assisted)</span>
      </p>

      <div className="space-y-8 border-t border-ink/10 pt-8">
        <h3 className="text-sm font-medium text-ink">Readings (from the sources)</h3>
        {data.canonical && (
          <ReadingCard tradition="canonical" refLabel={data.canonical.ref_label} text={data.canonical.primary_text} />
        )}
        {data.thomas && (
          <ReadingCard tradition="thomas" refLabel={data.thomas.ref_label} text={data.thomas.primary_text} />
        )}
      </div>

      <div className="space-y-6 border-t border-ink/10 pt-8">
        <div>
          <h3 className="text-sm font-medium text-ink">Help to reflect</h3>
          <p className="text-xs text-muted mt-1 leading-relaxed">
            The notes below are computer-assisted reflections to connect the readings with the theme. They are not
            scripture and not religious authority.
          </p>
        </div>

        {data.plain_reading_ai_assisted && (
          <div>
            <h4 className="text-xs uppercase tracking-widest text-muted">This Gospel passage and the theme</h4>
            <p className="mt-2 leading-relaxed text-sm">{data.plain_reading_ai_assisted}</p>
          </div>
        )}
        {data.deeper_reading_ai_assisted && (
          <div>
            <h4 className="text-xs uppercase tracking-widest text-muted">This Thomas saying and the theme</h4>
            <p className="mt-2 leading-relaxed text-sm">{data.deeper_reading_ai_assisted}</p>
          </div>
        )}
        {data.why_matched_ai_assisted && (
          <div>
            <h4 className="text-xs uppercase tracking-widest text-muted">Why these two readings together</h4>
            <p className="mt-2 leading-relaxed text-sm">{data.why_matched_ai_assisted}</p>
          </div>
        )}
        <div>
          <h4 className="text-xs uppercase tracking-widest text-muted">Reading them side by side</h4>
          <p className="mt-2 leading-relaxed text-sm">{data.interpretation_ai_assisted}</p>
        </div>
        {data.tension_ai_assisted && (
          <div>
            <h4 className="text-xs uppercase tracking-widest text-muted">A tension or caveat</h4>
            <p className="mt-2 leading-relaxed text-sm">{data.tension_ai_assisted}</p>
          </div>
        )}
        {data.reflection_questions_ai_assisted && data.reflection_questions_ai_assisted.length > 0 && (
          <div>
            <h4 className="text-xs uppercase tracking-widest text-muted">Gentle questions</h4>
            <ul className="mt-2 list-disc pl-5 space-y-2 text-sm">
              {data.reflection_questions_ai_assisted.map((q: string) => (
                <li key={q}>{q}</li>
              ))}
            </ul>
          </div>
        )}
      </div>

      {(data.generation_model || data.generation_prompt_version) && (
        <p className="text-[11px] text-muted/90 pt-4 border-t border-ink/10 leading-relaxed break-words">
          {data.generation_model && (
            <>
              Reflections generated with <span className="font-mono break-all">{data.generation_model}</span>
            </>
          )}
          {data.generation_prompt_version && (
            <>
              {data.generation_model ? " · " : ""}
              prompt <span className="font-mono">{data.generation_prompt_version}</span>
            </>
          )}
        </p>
      )}
    </article>
  );
}
