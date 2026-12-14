import { useEffect, useMemo, useRef, useState } from "react";
import { clock, humanize } from "../../format";
import type { Concept, ConceptLevel, ConceptPrerequisite } from "../../types";

const LEVELS: { id: ConceptLevel; label: string }[] = [
  { id: "foundational", label: "Foundational" },
  { id: "intermediate", label: "Intermediate" },
  { id: "advanced", label: "Advanced" },
];
const RANK: Record<ConceptLevel, number> = { foundational: 1, intermediate: 2, advanced: 3 };

type Filter = ConceptLevel | "all";

interface Links {
  needs: { name: string; idx: number | null }[];
  leadsTo: number[];
}

export function ConceptList({
  concepts,
  prerequisites,
  onSeek,
}: {
  concepts: Concept[];
  prerequisites: ConceptPrerequisite[];
  onSeek: (t: number) => void;
}) {
  const [filter, setFilter] = useState<Filter>("all");
  const [focusIdx, setFocusIdx] = useState<number | null>(null);
  const listRef = useRef<HTMLOListElement>(null);

  const byIdx = useMemo(() => new Map(concepts.map((c) => [c.idx, c])), [concepts]);
  const links = useMemo(() => {
    const map = new Map<number, Links>(concepts.map((c) => [c.idx, { needs: [], leadsTo: [] }]));
    for (const p of prerequisites) {
      // A prerequisite index pointing outside this run's concepts counts as not covered.
      const target = p.prerequisite_idx !== null && byIdx.has(p.prerequisite_idx) ? p.prerequisite_idx : null;
      map.get(p.concept_idx)?.needs.push({ name: p.prerequisite, idx: target });
      if (target !== null) map.get(target)?.leadsTo.push(p.concept_idx);
    }
    return map;
  }, [concepts, prerequisites, byIdx]);

  const counts = useMemo(() => {
    const out: Record<Filter, number> = { all: concepts.length, foundational: 0, intermediate: 0, advanced: 0 };
    for (const c of concepts) out[c.level] += 1;
    return out;
  }, [concepts]);
  const shown = useMemo(
    () =>
      concepts
        .filter((c) => filter === "all" || c.level === filter)
        .sort((a, b) => a.first_s - b.first_s),
    [concepts, filter],
  );

  // Jumping to a linked concept: make sure it's visible, then scroll to it and focus it.
  useEffect(() => {
    if (focusIdx === null) return;
    const el = listRef.current?.querySelector<HTMLElement>(`[data-concept="${focusIdx}"]`);
    if (!el) return;
    el.scrollIntoView({ block: "center" });
    el.focus({ preventScroll: true });
  }, [focusIdx, shown]);

  const jumpTo = (idx: number) => {
    const target = byIdx.get(idx);
    if (target && filter !== "all" && target.level !== filter) setFilter("all");
    setFocusIdx(idx);
  };

  return (
    <div className="concepts">
      <p className="panel__note">
        Ideas the content teaches or relies on, in order of appearance. Prerequisites the
        content doesn't explain are marked as assumed.
      </p>

      <div className="level-filter" role="group" aria-label="Filter by level">
        {(["all", ...LEVELS.map((l) => l.id)] as Filter[]).map((id) => (
          <button
            type="button"
            key={id}
            aria-pressed={filter === id}
            disabled={counts[id] === 0}
            onClick={() => setFilter(id)}
          >
            {id === "all" ? "All" : humanize(id)}
            <span className="muted"> {counts[id]}</span>
          </button>
        ))}
      </div>

      <ol className="concept-list" ref={listRef}>
        {shown.map((c) => {
          const l = links.get(c.idx) ?? { needs: [], leadsTo: [] };
          return (
            <li
              key={c.idx}
              className="concept"
              data-concept={c.idx}
              data-role={c.role}
              data-focused={focusIdx === c.idx || undefined}
              tabIndex={-1}
              onBlur={() => focusIdx === c.idx && setFocusIdx(null)}
            >
              <button type="button" className="concept__head" onClick={() => onSeek(c.first_s)}>
                <span className="concept__name">{c.name}</span>
                <span className="concept__time">{clock(c.first_s)}</span>
              </button>
              <div className="concept__tags">
                <LevelMark level={c.level} />
                <span>{humanize(c.kind)}</span>
                {c.role !== "core" && <span>{c.role === "mentioned" ? "Only mentioned" : "Supporting"}</span>}
              </div>
              {c.definition && <p className="concept__definition">{c.definition}</p>}
              {l.needs.length > 0 && (
                <LinkRow label="Needs">
                  {l.needs.map((n) =>
                    n.idx !== null ? (
                      <button type="button" key={n.name} className="chip" onClick={() => jumpTo(n.idx!)}>
                        {byIdx.get(n.idx)?.name ?? n.name}
                      </button>
                    ) : (
                      <span key={n.name} className="chip chip--assumed" title="Not explained in this content">
                        {n.name}
                        <span className="visually-hidden"> (assumed)</span>
                      </span>
                    ),
                  )}
                </LinkRow>
              )}
              {l.leadsTo.length > 0 && (
                <LinkRow label="Leads to">
                  {l.leadsTo.map((idx) => (
                    <button type="button" key={idx} className="chip" onClick={() => jumpTo(idx)}>
                      {byIdx.get(idx)?.name}
                    </button>
                  ))}
                </LinkRow>
              )}
            </li>
          );
        })}
      </ol>
    </div>
  );
}

function LinkRow({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="concept__links">
      <span className="concept__links-label">{label}</span>
      {children}
    </div>
  );
}

/** Three steps, filled up to the level: readable without colour. */
function LevelMark({ level }: { level: ConceptLevel }) {
  return (
    <span className="level">
      <span className="level__steps" aria-hidden="true">
        {[1, 2, 3].map((n) => (
          <span key={n} data-on={n <= RANK[level] || undefined} />
        ))}
      </span>
      {humanize(level)}
    </span>
  );
}
