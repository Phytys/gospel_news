import { useQuery } from "@tanstack/react-query";
import { ArrowRight } from "lucide-react";
import { getDaily, localCalendarDateIso, RequestError } from "@/lib/api";
import { copy, formatDate, type Language } from "@/lib/copy";
import type { Tab } from "./Header";
import { Reading } from "./Reading";

export function DailyReading({ date, lang, go }: {
  date: string | null; lang: Language; go: (tab: Tab) => void;
}) {
  const t = copy[lang];
  const target = date ?? localCalendarDateIso();
  const daily = useQuery({
    queryKey: ["daily", target, lang], queryFn: () => getDaily(target, lang), retry: false,
  });
  const missing = daily.error instanceof RequestError && [404, 503].includes(daily.error.status);

  return (
    <section className="other-page daily">
      <div className="landscape" aria-hidden />
      <header className="section-title">
        <h1>{date ? t.past : t.today}</h1>
        <time dateTime={target}>{formatDate(target, lang)}</time>
        {date && <button className="text-link ml-3" onClick={() => go("daily")}>{t.jump}</button>}
      </header>
      <div className="reading-width">
        {daily.isLoading && <p className="status" role="status">{t.waiting}</p>}
        {daily.isError && (
          <div className="status">
            <p role="alert">{missing ? t.missing : t.error}</p>
            <button className="text-link" onClick={() => daily.refetch()}>{t.retry}</button>
            <button className="text-link ml-5" onClick={() => go("archive")}>
              {t.openArchive}<ArrowRight size={15} aria-hidden />
            </button>
          </div>
        )}
        {daily.data && <Reading key={target} data={daily.data} lang={lang} />}
      </div>
    </section>
  );
}
