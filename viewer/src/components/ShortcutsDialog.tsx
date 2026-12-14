import { useEffect, useRef } from "react";

export const SHORTCUTS: [keys: string[], action: string][] = [
  [["Space"], "Play or pause"],
  [["←", "→"], "Previous or next shot"],
  [["Shift", "← →"], "Previous or next scene"],
  [["[", "]"], "Previous or next chapter"],
  [[",", "."], "Step back or forward one frame"],
  [["J", "L"], "Jump back or forward 5 seconds"],
  [["M"], "Mute or unmute"],
  [["?"], "Show this list"],
];

export function ShortcutsDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog) return;
    if (open && !dialog.open) dialog.showModal();
    if (!open && dialog.open) dialog.close();
  }, [open]);

  return (
    <dialog
      ref={ref}
      className="shortcuts"
      onClose={onClose}
      onClick={(e) => e.target === ref.current && onClose()}
      aria-labelledby="shortcuts-title"
    >
      <h2 id="shortcuts-title">Keyboard shortcuts</h2>
      <dl>
        {SHORTCUTS.map(([keys, action]) => (
          <div key={action}>
            <dt>
              {keys.map((k) => (
                <kbd key={k}>{k}</kbd>
              ))}
            </dt>
            <dd>{action}</dd>
          </div>
        ))}
      </dl>
      <button type="button" className="text-button" onClick={onClose} autoFocus>
        Close
      </button>
    </dialog>
  );
}
