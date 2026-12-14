import { longDuration, uploadDate } from "../format";
import type { Bundle, ContentSummary } from "../types";

interface Props {
  contents: ContentSummary[];
  bundle: Bundle | null;
  selectedId: string | null;
  onSelect: (id: string) => void;
  onShowShortcuts: () => void;
}

export function Header({ contents, bundle, selectedId, onSelect, onShowShortcuts }: Props) {
  const c = bundle?.content;
  const date = uploadDate(c?.upload_date ?? null);
  const facts = [
    c?.uploader,
    date,
    c?.duration_s ? longDuration(c.duration_s) : null,
    bundle ? `${bundle.shots.length} shots in ${bundle.scenes.length} scenes` : null,
  ].filter(Boolean) as string[];

  return (
    <header className="masthead">
      <div className="masthead__bar">
        <span className="masthead__product">Content metadata</span>
        <div className="masthead__actions">
          {contents.length > 1 && (
            <label className="select">
              <span className="visually-hidden">Content</span>
              <select value={selectedId ?? ""} onChange={(e) => onSelect(e.target.value)}>
                {contents.map((item) => (
                  <option key={item.content_id} value={item.content_id}>
                    {item.title}
                  </option>
                ))}
              </select>
            </label>
          )}
          <button type="button" className="text-button" onClick={onShowShortcuts}>
            Keyboard shortcuts <kbd>?</kbd>
          </button>
        </div>
      </div>

      {c && (
        <div className="masthead__title">
          <h1>{c.title ?? c.source_uri}</h1>
          <ul className="masthead__facts">
            {facts.map((f) => (
              <li key={f}>{f}</li>
            ))}
            {c.webpage_url && (
              <li>
                <a href={c.webpage_url} target="_blank" rel="noreferrer">
                  View source
                </a>
              </li>
            )}
          </ul>
        </div>
      )}
    </header>
  );
}
