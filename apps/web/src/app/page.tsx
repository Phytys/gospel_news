"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { Header, type Tab } from "@/components/Header";
import { Reflect } from "@/components/Reflect";
import { DailyReading } from "@/components/DailyReading";
import { MapExplorer } from "@/components/MapExplorer";
import { getDailyArchive, getMap } from "@/lib/api";
import { copy, formatDate, type Language } from "@/lib/copy";

const preference = "gospel-lens.language";

export default function Home() {
  const [lang, setLang] = useState<Language>("en");
  const [tab, setTab] = useState<Tab>("ask");
  const [dailyDate, setDailyDate] = useState<string | null>(null);
  const [filter, setFilter] = useState("");
  const t = copy[lang];

  useEffect(() => {
    let saved;
    try { saved = localStorage.getItem(preference); } catch {}
    setLang(saved === "sv" || (saved !== "en" && navigator.language.startsWith("sv")) ? "sv" : "en");
  }, []);

  useEffect(() => {
    document.documentElement.lang = lang;
    document.title = `${copy[lang].tabs[tab]} · Gospel Lens`;
  }, [lang, tab]);

  function choose(l: Language) {
    setLang(l);
    setFilter("");
    try { localStorage.setItem(preference, l); } catch {}
  }

  function go(to: Tab, date: string | null = null) {
    setTab(to);
    if (to === "daily") setDailyDate(date);
    window.scrollTo({ top: 0 });
  }

  const archive = useQuery({
    queryKey: ["archive", lang], queryFn: () => getDailyArchive(lang), enabled: tab === "archive", retry: false,
  });
  const map = useQuery({ queryKey: ["map"], queryFn: getMap, enabled: tab === "map", retry: false });
  const current = tab === "archive" ? archive : map;
  const rows = !filter.trim() ? archive.data?.entries : archive.data?.entries.filter(({ theme_label, entry_date }) =>
    [theme_label, entry_date, formatDate(entry_date, lang)].join(" ").toLowerCase().includes(filter.trim().toLowerCase()));

  return (
    <>
      <Header tab={tab} go={go} lang={lang} choose={choose} />
      <main>
        <Reflect lang={lang} active={tab === "ask"} />
        {tab === "daily" && <DailyReading date={dailyDate} lang={lang} go={go} />}
        {(tab === "map" || tab === "archive") && (
          <section className={`other-page ${tab}`}>
            <div className="landscape" aria-hidden />
            <header className="section-title">
              <h1>{t[tab]}</h1>
              <p>{tab === "archive" ? t.archiveIntro : t.mapIntro}</p>
            </header>
            <div className={tab === "map" ? "map-width" : "reading-width"}>
              {current.isLoading && <p className="status" role="status">{t.loading}</p>}
              {current.isError && (
                <div className="status">
                  <p role="alert">{t.error}</p>
                  <button className="text-link" onClick={() => current.refetch()}>{t.retry}</button>
                </div>
              )}
              {tab === "archive" && archive.data && (
                archive.data.entries.length === 0 ? <p className="status">{t.archiveEmpty}</p> :
                <>
                  <label className="search-bar">
                    <Search size={19} aria-hidden />
                    <input type="search" value={filter} onChange={(e) => setFilter(e.target.value)}
                      placeholder={t.search} aria-label={t.search} />
                  </label>
                  {rows?.length === 0 && <p className="status">{t.noMatch}</p>}
                  <ul className="archive-list">
                    {rows?.map((row) => (
                      <li key={row.entry_date}>
                        <button onClick={() => go("daily", row.entry_date)}>
                          <span>{row.theme_label}</span>
                          <time dateTime={row.entry_date}>{formatDate(row.entry_date, lang)}</time>
                          <ArrowUpRight size={18} aria-hidden />
                        </button>
                      </li>
                    ))}
                  </ul>
                </>
              )}
              {tab === "map" && map.data && <MapExplorer lang={lang} points={map.data.points} />}
            </div>
          </section>
        )}
      </main>
      <footer className="reading-width">
        <details>
          <summary>{t.about}</summary>
          <p>{t.aboutText}</p>
        </details>
      </footer>
    </>
  );
}
