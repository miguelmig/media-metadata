import { memo, useEffect, useMemo, useRef, useState } from "react";
import { clock, compact, longDuration, usd } from "../format";
import type { Bundle, Chapter, Entity, Segment, Topic } from "../types";
import { ConceptList, InsightList } from "./learning";

type Tab = "transcript" | "chapters" | "topics" | "entities" | "analysis" | "insights" | "concepts";

interface Props {
  bundle: Bundle;
  chapterIdx: number;
  segmentIdx: number;
  reducedMotion: boolean;
  onSeek: (t: number) => void;
}

export function SidePanel({ bundle, chapterIdx, segmentIdx, reducedMotion, onSeek }: Props) {
  const { chapters, segments, topics, entities, runs, concepts, prerequisites, insights } = bundle;
  const tabs = useMemo(
    () =>
      (
        [
          ["transcript", "Transcript", segments.length],
          ["chapters", "Chapters", chapters.length],
          ["topics", "Topics", topics.length],
          ["entities", "Entities", entities.length],
          ["analysis", "Analysis", runs.length],
        ] as const
      ).filter(([, , n]) => n > 0),
    [segments, chapters, topics, entities, runs],
  );
  // Learning tabs: a separate group, after a divider.
  const learningTabs = useMemo(
    () =>
      (
        [
          ["insights", "Insights", insights.length],
          ["concepts", "Concepts", concepts.length],
        ] as const
      ).filter(([, , n]) => n > 0),
    [insights, concepts],
  );
  const [tab, setTab] = useState<Tab>(tabs[0]?.[0] ?? "analysis");
  const chapter = chapters[chapterIdx];

  return (
    <aside className="panel" aria-label="Analysis results">
      <div className="panel__inner">
        {chapter && (
          <div className="now">
            <div className="now__kicker">
              Chapter {chapterIdx + 1} of {chapters.length}
              <span className="muted">
                {" "}
                {clock(chapter.start_s)} to {clock(chapter.end_s)}
              </span>
            </div>
            <h2 className="now__title">{chapter.title}</h2>
            {chapter.summary && <p className="now__summary">{chapter.summary}</p>}
          </div>
        )}

        <div className="tabs" role="tablist" aria-label="Result type">
          {tabs.map(([id, label, n]) => (
            <TabButton key={id} id={id} label={label} count={id === "analysis" ? null : n} tab={tab} onSelect={setTab} />
          ))}
          {learningTabs.length > 0 && <span className="tabs__divider" aria-hidden="true" />}
          {learningTabs.map(([id, label, n]) => (
            <TabButton key={id} id={id} label={label} count={n} tab={tab} onSelect={setTab} />
          ))}
        </div>

        <div className="tabpanel" role="tabpanel" id={`tabpanel-${tab}`} aria-labelledby={`tab-${tab}`}>
          {tab === "transcript" && (
            <TranscriptList
              segments={segments}
              activeIdx={segmentIdx}
              reducedMotion={reducedMotion}
              onSeek={onSeek}
            />
          )}
          {tab === "chapters" && (
            <ChapterList chapters={chapters} activeIdx={chapterIdx} onSeek={onSeek} />
          )}
          {tab === "topics" && <TopicList topics={topics} />}
          {tab === "entities" && <EntityList entities={entities} onSeek={onSeek} />}
          {tab === "analysis" && <Analysis bundle={bundle} />}
          {tab === "insights" && <InsightList insights={insights} onSeek={onSeek} />}
          {tab === "concepts" && (
            <ConceptList concepts={concepts} prerequisites={prerequisites} onSeek={onSeek} />
          )}
        </div>
      </div>
    </aside>
  );
}

function TabButton({
  id,
  label,
  count,
  tab,
  onSelect,
}: {
  id: Tab;
  label: string;
  count: number | null;
  tab: Tab;
  onSelect: (t: Tab) => void;
}) {
  return (
    <button
      type="button"
      role="tab"
      id={`tab-${id}`}
      aria-selected={tab === id}
      aria-controls={`tabpanel-${id}`}
      className="tab"
      onClick={() => onSelect(id)}
    >
      {label}
      {count !== null && <span className="tab__count">{count}</span>}
    </button>
  );
}

const TranscriptList = memo(function TranscriptList({
  segments,
  activeIdx,
  reducedMotion,
  onSeek,
}: {
  segments: Segment[];
  activeIdx: number;
  reducedMotion: boolean;
  onSeek: (t: number) => void;
}) {
  const listRef = useRef<HTMLOListElement>(null);
  const [following, setFollowing] = useState(true);

  useEffect(() => {
    const list = listRef.current;
    const scroller = list?.closest<HTMLElement>(".tabpanel");
    const el = list?.querySelector<HTMLElement>(`[data-seg="${activeIdx}"]`);
    if (!following || !scroller || !el) return;
    const top = el.offsetTop - scroller.offsetTop - scroller.clientHeight / 3;
    scroller.scrollTo({ top, behavior: reducedMotion ? "auto" : "smooth" });
  }, [activeIdx, following, reducedMotion]);

  return (
    <>
      <label className="follow">
        <input type="checkbox" checked={following} onChange={(e) => setFollowing(e.target.checked)} />
        Follow playback
      </label>
      <ol className="transcript" ref={listRef}>
        {segments.map((s, i) => (
          <li key={s.idx} data-seg={i}>
            <button
              type="button"
              className="transcript__line"
              aria-current={i === activeIdx || undefined}
              onClick={() => onSeek(s.start_s)}
            >
              <span className="transcript__time">{clock(s.start_s)}</span>
              <span>{s.text}</span>
            </button>
          </li>
        ))}
      </ol>
    </>
  );
});

function ChapterList({
  chapters,
  activeIdx,
  onSeek,
}: {
  chapters: Chapter[];
  activeIdx: number;
  onSeek: (t: number) => void;
}) {
  return (
    <ol className="chapters">
      {chapters.map((c, i) => (
        <li key={c.idx}>
          <button
            type="button"
            className="chapter"
            aria-current={i === activeIdx || undefined}
            onClick={() => onSeek(c.start_s)}
          >
            <span className="chapter__number">{i + 1}</span>
            <span className="chapter__body">
              <span className="chapter__title">{c.title}</span>
              <span className="chapter__time">
                {clock(c.start_s)} to {clock(c.end_s)}
              </span>
              {c.summary && <span className="chapter__summary">{c.summary}</span>}
            </span>
          </button>
        </li>
      ))}
    </ol>
  );
}

function TopicList({ topics }: { topics: Topic[] }) {
  const sorted = [...topics].sort((a, b) => b.relevance - a.relevance);
  return (
    <>
      <p className="panel__note">Ranked by how central each topic is to the content.</p>
      <ul className="topics">
        {sorted.map((t) => (
          <li key={t.idx} className="topic">
            <div className="topic__head">
              <span className="topic__label">{t.label}</span>
              <span className="topic__score">{Math.round(t.relevance * 100)}</span>
            </div>
            <div className="topic__bar" aria-hidden="true">
              <span style={{ width: `${t.relevance * 100}%` }} />
            </div>
            {t.parent && <span className="topic__parent">Under {t.parent}</span>}
          </li>
        ))}
      </ul>
    </>
  );
}

const ENTITY_LABELS: Record<string, string> = {
  PERSON: "People",
  ORGANIZATION: "Organizations",
  LOCATION: "Places",
  WORK: "Works and shows",
  EVENT: "Events",
  PRODUCT: "Products",
  OTHER: "Other",
};

function EntityList({ entities, onSeek }: { entities: Entity[]; onSeek: (t: number) => void }) {
  const groups = useMemo(() => {
    const map = new Map<string, Entity[]>();
    for (const e of entities) map.set(e.entity_type, [...(map.get(e.entity_type) ?? []), e]);
    const order = Object.keys(ENTITY_LABELS);
    return [...map.entries()].sort(
      ([a], [b]) => (order.indexOf(a) + 1 || 99) - (order.indexOf(b) + 1 || 99),
    );
  }, [entities]);

  return (
    <div className="entities">
      {groups.map(([type, list]) => (
        <section key={type} className="entity-group" data-type={type}>
          <h3>
            {ENTITY_LABELS[type] ?? type.toLowerCase()}
            <span className="muted"> {list.length}</span>
          </h3>
          <ul>
            {list.map((e) => (
              <li key={e.idx}>
                <button
                  type="button"
                  className="entity"
                  disabled={e.first_mention_s === null}
                  onClick={() => e.first_mention_s !== null && onSeek(e.first_mention_s)}
                >
                  <span className="entity__name">{e.name}</span>
                  <span className="entity__meta">
                    {e.mention_count} {e.mention_count === 1 ? "mention" : "mentions"}
                    {e.first_mention_s !== null && <>, first at {clock(e.first_mention_s)}</>}
                  </span>
                  {e.description && <span className="entity__desc">{e.description}</span>}
                </button>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

const EXTRACTOR_NAMES: Record<string, string> = {
  transcript: "Transcript",
  shots: "Shot detection",
  scenes: "Scenes",
  chapters: "Chapters",
  topics: "Topics",
  entities: "Entities",
  insights: "Insights",
  concepts: "Concepts",
};

function Analysis({ bundle }: { bundle: Bundle }) {
  const { runs, transcript, content } = bundle;
  const order = Object.keys(EXTRACTOR_NAMES);
  const sorted = [...runs].sort(
    (a, b) => (order.indexOf(a.extractor) + 1 || 99) - (order.indexOf(b.extractor) + 1 || 99),
  );
  const cost = runs.reduce((sum, r) => sum + (r.cost_usd ?? 0), 0);
  const tokens = runs.reduce((sum, r) => sum + (r.prompt_tokens ?? 0) + (r.completion_tokens ?? 0), 0);

  return (
    <div className="analysis">
      <dl className="facts facts--stacked">
        <div>
          <dt>AI cost</dt>
          <dd>{usd(cost)}</dd>
        </div>
        <div>
          <dt>Tokens</dt>
          <dd>{compact(tokens)}</dd>
        </div>
        {transcript?.language && (
          <div>
            <dt>Language</dt>
            <dd>
              {new Intl.DisplayNames(["en"], { type: "language" }).of(transcript.language) ??
                transcript.language}
              {transcript.language_probability !== null && (
                <span className="muted"> ({Math.round(transcript.language_probability * 100)}% sure)</span>
              )}
            </dd>
          </div>
        )}
        {content.width && content.height && (
          <div>
            <dt>Video</dt>
            <dd>
              {content.width} × {content.height}
              {content.fps ? `, ${content.fps} fps` : ""}
            </dd>
          </div>
        )}
      </dl>

      <table className="runs">
        <thead>
          <tr>
            <th scope="col">Step</th>
            <th scope="col">Model</th>
            <th scope="col" className="num">
              Time
            </th>
            <th scope="col" className="num">
              Cost
            </th>
          </tr>
        </thead>
        <tbody>
          {sorted.map((r) => {
            const took =
              r.started_at && r.finished_at
                ? (Date.parse(r.finished_at) - Date.parse(r.started_at)) / 1000
                : null;
            return (
              <tr key={r.run_id}>
                <th scope="row">{EXTRACTOR_NAMES[r.extractor] ?? r.extractor}</th>
                <td className="runs__model">{r.model ?? "n/a"}</td>
                <td className="num">{took !== null ? longDuration(took) : "n/a"}</td>
                <td className="num">{r.cost_usd ? usd(r.cost_usd) : "Local"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="panel__note">Showing the latest successful run of each step.</p>
    </div>
  );
}
