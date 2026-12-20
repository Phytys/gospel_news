import { Archive, Feather, Map, Sun } from "lucide-react";
import { copy, type Language } from "@/lib/copy";

const nav = { ask: Feather, daily: Sun, archive: Archive, map: Map };
export type Tab = keyof typeof nav;

function Flag({ lang }: { lang: Language }) {
  return lang === "sv" ? (
    <svg viewBox="0 0 16 10" aria-hidden="true">
      <path fill="#006AA7" d="M0 0h16v10H0z" />
      <path stroke="#FECC02" strokeWidth="2" d="M6 0v10M0 5h16" />
    </svg>
  ) : (
    <svg viewBox="0 0 60 37.5" aria-hidden="true">
      <rect width="60" height="37.5" fill="#16386e" />
      <path stroke="white" strokeWidth="8" d="m0 0 60 37.5m0-37.5L0 37.5" />
      <path fill="#c6263f" d="M0 0l30 18.75h-6L0 3.75zM60 37.5 30 18.75h6l24 15zM60 0 30 18.75V15L54 0zM0 37.5l30-18.75v3.75l-24 15z" />
      <path stroke="white" strokeWidth="12" d="M30 0v37.5M0 18.75h60" />
      <path stroke="#c6263f" strokeWidth="7" d="M30 0v37.5M0 18.75h60" />
    </svg>
  );
}

export function Header({ tab, go, lang, choose }: {
  tab: Tab; go: (tab: Tab) => void; lang: Language; choose: (lang: Language) => void;
}) {
  const t = copy[lang];
  return (
    <header className="masthead">
      <div className="masthead-inner">
        <button className="brand" onClick={() => go("ask")}>
          <img src="/mark.svg" alt="" width="43" height="43" />
          Gospel Lens
        </button>
        <nav aria-label={t.nav}>
          {(Object.keys(nav) as Tab[]).map((id) => {
            const Icon = nav[id];
            return (
              <button key={id} onClick={() => go(id)} aria-current={tab === id ? "page" : undefined}>
                <Icon size={18} strokeWidth={1.7} aria-hidden />{t.tabs[id]}
              </button>
            );
          })}
        </nav>
        <div className="flags" role="group" aria-label={t.language}>
          {(["en", "sv"] as const).map((l) => {
            const name = l === "en" ? "English" : "Svenska";
            return (
              <button key={l} lang={l} title={name} aria-label={name} aria-pressed={lang === l} onClick={() => choose(l)}>
                <Flag lang={l} />{l.toUpperCase()}
              </button>
            );
          })}
        </div>
      </div>
    </header>
  );
}

export function OliveSprig() {
  return (
    <svg viewBox="0 0 66 34" fill="currentColor" width="56" aria-hidden="true">
      <path d="M3 31Q25 23 54 9" fill="none" stroke="currentColor" strokeWidth="1.25" />
      <path d="M13 27Q10 19 14 8Q20 16 13 27M23 23Q20 12 29 3Q29 15 23 23M35 18Q35 8 46 2Q43 12 35 18M47 13Q52 5 64 6Q56 13 47 13M37 17Q49 15 58 20Q49 24 37 17M25 22Q35 23 42 29Q30 29 25 22M14 27Q21 27 27 33Q17 33 14 27" />
    </svg>
  );
}
