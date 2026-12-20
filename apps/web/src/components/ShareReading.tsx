import { useEffect, useId, useRef, useState } from "react";
import { Share2 } from "lucide-react";
import type { Passage } from "@/lib/api";
import { copy, type Language } from "@/lib/copy";
import { sourceLabel } from "./ReadingCard";

type Props = {
  lang: Language;
  passages: Passage[];
  reflection: string;
  step?: string | null;
  question: string;
};

export function ShareReading({ lang, passages, reflection, step, question }: Props) {
  const t = copy[lang];
  const heading = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const [mode, setMode] = useState<"native" | "clipboard" | null>(null);
  const [parts, setParts] = useState<string[]>([]);
  const [status, setStatus] = useState<"copied" | "error" | null>(null);
  const [sending, setSending] = useState(false);

  useEffect(() => {
    if (status !== "copied") return;
    const timeout = window.setTimeout(() => setStatus(null), 2500);
    return () => window.clearTimeout(timeout);
  }, [status]);

  const choices = [
    { id: "reflection", label: t.includeNote, value: reflection },
    { id: "step", label: t.includeStep, value: step },
    { id: "question", label: t.includeQuestion, value: question },
  ].filter((choice) => choice.value);
  const preview = [
    "Gospel Lens",
    ...passages.map((p) => `${p.ref_label} · ${sourceLabel(p, lang)}\n${p.primary_text}`),
    ...(parts.length ? [t.ai, ...choices.filter((choice) => parts.includes(choice.id)).map((c) => c.value)] : []),
  ].join("\n\n");

  function open() {
    setStatus(null);
    setParts([]);
    setMode(typeof navigator.share === "function" ? "native" : "clipboard");
    dialog.current?.showModal();
  }

  async function send() {
    if (!mode || sending) return;
    setSending(true);
    try {
      if (mode === "native") {
        await navigator.share({ text: preview });
      } else {
        await navigator.clipboard.writeText(preview);
        setStatus("copied");
      }
      dialog.current?.close();
    } catch (error) {
      // Cancelling the system share sheet must never trigger a clipboard write.
      if (error instanceof Error && error.name === "AbortError") dialog.current?.close();
      else setStatus("error");
    } finally {
      setSending(false);
    }
  }

  return (
    <>
      <button className="text-link" onClick={open} aria-haspopup="dialog" disabled={sending}>
        <Share2 size={16} aria-hidden />{status === "copied" ? t.copied : t.share}
      </button>
      <span className="sr-only" role="status">{status === "copied" ? t.copied : ""}</span>
      <dialog ref={dialog} className="share-dialog" aria-labelledby={heading}
        onClose={() => { setMode(null); setParts([]); }}>
        <div className="dialog-content">
          <h2 id={heading}>{t.preview}</h2>
          <p>{t.shareHint}</p>
          <fieldset disabled={sending}>
            <legend>{t.include}</legend>
            {choices.map(({ id, label }) => (
              <label key={id}>
                <input type="checkbox" checked={parts.includes(id)}
                  onChange={(e) => setParts(e.target.checked ? [...parts, id] : parts.filter((p) => p !== id))} />
                {label}
              </label>
            ))}
          </fieldset>
          <pre className="share-preview" tabIndex={0} aria-label={t.preview}>{mode && preview}</pre>
          {status === "error" && <p role="alert">{t.shareError}</p>}
          <div className="share-actions">
            <button type="button" className="text-link" onClick={() => dialog.current?.close()}>{t.close}</button>
            <button type="button" className="primary" disabled={sending} onClick={send}>
              {mode === "native" ? t.send : t.copy}
            </button>
          </div>
        </div>
      </dialog>
    </>
  );
}
