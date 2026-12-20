import type { Passage } from "@/lib/api";
import { copy, type Language } from "@/lib/copy";

export function sourceLabel(text: Passage, lang: Language) {
  const t = copy[lang];
  const english = lang === "sv" && text.language === "en";
  const edition = text.tradition === "thomas" ? `${t.thomas} · Mark M. Mattison` : text.source_translation;
  return english ? `${edition} · ${t.englishSource}` : edition;
}

export function ReadingCard({ passage, lang }: { passage: Passage; lang: Language }) {
  return (
    <figure className="passage">
      <figcaption>
        <strong>{passage.ref_label}</strong>
        <span>{sourceLabel(passage, lang)}</span>
      </figcaption>
      <blockquote lang={passage.language}>{passage.primary_text}</blockquote>
    </figure>
  );
}
