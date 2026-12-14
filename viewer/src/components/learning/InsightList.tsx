import { useMemo } from "react";
import { clock } from "../../format";
import type { Insight, InsightKind } from "../../types";

const KINDS: { id: InsightKind; label: string }[] = [
  { id: "takeaway", label: "Key takeaways" },
  { id: "misconception", label: "Misconceptions corrected" },
  { id: "demonstration", label: "Demonstrations" },
  { id: "surprising_fact", label: "Surprising facts" },
  { id: "open_question", label: "Open questions" },
];

/** Importance at or above this is marked "Key". */
const KEY_IMPORTANCE = 0.85;

export function InsightList({
  insights,
  onSeek,
}: {
  insights: Insight[];
  onSeek: (t: number) => void;
}) {
  const groups = useMemo(
    () =>
      KINDS.map((k) => ({
        ...k,
        items: insights.filter((i) => i.kind === k.id).sort((a, b) => a.start_s - b.start_s),
      })).filter((g) => g.items.length > 0),
    [insights],
  );

  return (
    <div className="insights">
      <p className="panel__note">What a learner should take away. Select one to jump to it.</p>
      {groups.map((g) => (
        <section key={g.id} className="insight-group">
          <h3>
            {g.label}
            <span className="muted"> {g.items.length}</span>
          </h3>
          <ul>
            {g.items.map((i) => (
              <li key={i.idx}>
                <button type="button" className="insight" onClick={() => onSeek(i.start_s)}>
                  <span className="insight__meta">
                    {clock(i.start_s)}
                    {i.importance >= KEY_IMPORTANCE && <span className="badge">Key</span>}
                  </span>
                  <span className="insight__statement">{i.statement}</span>
                  {i.detail && <span className="insight__detail">{i.detail}</span>}
                </button>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
