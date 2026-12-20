import { useMutation } from "@tanstack/react-query";
import { ArrowRight, Compass, HandHeart, Leaf, LoaderCircle, LockKeyhole, Waves, X } from "lucide-react";
import { useRef, useState } from "react";
import { postAsk, RequestError } from "@/lib/api";
import { copy, type Language } from "@/lib/copy";
import { AskResult } from "./AskResult";

const MAX = 4000;
const icons = [HandHeart, Waves, Compass, Leaf];

export function Reflect({ lang, active }: { lang: Language; active: boolean }) {
  const t = copy[lang];
  const [input, setInput] = useState("");
  const [showHint, setHint] = useState(false);
  const [starter, setStarter] = useState<number | null>(null);
  const editor = useRef<HTMLTextAreaElement>(null);
  const privacy = useRef<HTMLDialogElement>(null);
  const ask = useMutation({ mutationFn: postAsk, gcTime: 0, retry: false, networkMode: "always" });
  const failure = ask.error instanceof RequestError ? ask.error.status : null;
  const draft = starter === null ? input : t.starters[starter][1];

  function write(value: string) {
    setHint(false);
    setStarter(null);
    setInput(value);
    if (!ask.isPending) ask.reset();
  }

  return (
    <section hidden={!active}>
      <div className="hero">
        <div className="landscape" aria-hidden />
        <div className="compose reading-width">
          <h1 id="question">{t.heading} <em>{t.emphasis}</em></h1>
          <p className="lead">{t.intro}</p>
          <form onSubmit={(event) => {
            event.preventDefault();
            if (!draft.trim()) {
              setHint(true);
              editor.current?.focus();
              return;
            }
            if (!ask.isPending) ask.mutate({ text: draft.trim(), language: lang });
          }}>
            <div className="paper">
              <textarea ref={editor} autoComplete="off" spellCheck={false} value={draft} onChange={(e) => write(e.target.value)}
                maxLength={MAX} aria-labelledby="question" placeholder={t.placeholder} readOnly={ask.isPending}
                aria-invalid={showHint} aria-describedby={showHint ? "empty-hint" : undefined} />
              {draft && !ask.isPending && (
                <button type="button" className="clear" aria-label={t.clear}
                  onClick={() => { write(""); editor.current?.focus(); }}><X size={18} /></button>
              )}
              <div className="paper-bottom">
                <button type="button" className="privacy" onClick={() => privacy.current?.showModal()}>
                  <LockKeyhole size={15} strokeWidth={1.7} aria-hidden /> {t.privacy}
                </button>
                {draft.length >= MAX - 400 && <small aria-live="polite">{MAX - draft.length} {t.left}</small>}
                <button className="primary" type="submit" disabled={ask.isPending}>
                  {ask.isPending ? <><LoaderCircle className="animate-spin" size={18} aria-hidden />{t.pending}</> :
                    <>{t.reflect}<ArrowRight size={19} aria-hidden /></>}
                </button>
              </div>
            </div>
            {showHint && <p role="alert" id="empty-hint">{t.empty}</p>}
            {ask.isError && <p role="alert">{failure === 429 ? t.limit : failure === 503 ? t.paused : t.askError}</p>}
            <span className="sr-only" role="status">{ask.isPending ? t.pending : ""}</span>
          </form>
          <dialog ref={privacy} aria-labelledby="privacy-title" onClick={(e) => {
            if (e.target === e.currentTarget) e.currentTarget.close();
          }}>
            <div className="dialog-content">
              <h2 id="privacy-title">{t.privacy}</h2>
              <p>{t.privacyText}</p>
              <button className="primary" onClick={() => privacy.current?.close()}>{t.close}</button>
            </div>
          </dialog>
          {(!input || starter !== null) && !ask.data && !ask.isPending && (
            <div className="starters" role="group" aria-label={t.example}>
              {t.starters.map(([label], i) => {
                const Icon = icons[i];
                return (
                  <button key={i} type="button" aria-pressed={starter === i} onClick={() => {
                    setHint(false);
                    ask.reset();
                    setStarter(i);
                    editor.current?.focus();
                  }}>
                    <Icon size={17} strokeWidth={1.7} aria-hidden /> {label}
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </div>
      <AskResult data={ask.data} lang={lang} />
    </section>
  );
}
