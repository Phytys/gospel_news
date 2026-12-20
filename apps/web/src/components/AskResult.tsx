import { useEffect, useRef } from "react";
import type { AskResponse } from "@/lib/api";
import { copy, type Language } from "@/lib/copy";
import { ChevronDown } from "lucide-react";
import { OliveSprig } from "./Header";
import { Reading } from "./Reading";

function Pause({ lang }: { lang: Language }) {
  const t = copy[lang];
  return (
    <section className="pause reading-width">
      <div className="flourish"><OliveSprig /></div>
      <figure>
        <blockquote>“{t.verse}”</blockquote>
        <figcaption>{t.ref} <span>·</span> {t.edition}</figcaption>
      </figure>
      <details>
        <summary>{t.pause}<ChevronDown size={16} aria-hidden /></summary>
        <div className="example-note">
          <small>{t.introNote}</small>
          <p>{t.pauseText}</p>
          <h3>{t.step}</h3>
          <p>{t.pauseStep}</p>
        </div>
      </details>
    </section>
  );
}

export function AskResult({ data, lang }: { data?: AskResponse; lang: Language }) {
  const result = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const panel = result.current;
    if (!panel?.getClientRects().length) return;
    panel.focus({ preventScroll: true });
    panel.scrollIntoView({ block: "start" });
  }, [data?.session_id]);

  if (!data) return <Pause lang={lang} />;
  const answer = data.language === lang ? data : data.alternate;
  return (
    <div className="reading-width result" ref={result} tabIndex={-1} aria-label={copy[lang].result}>
      <Reading data={answer} lang={lang} key={data.session_id} />
    </div>
  );
}
