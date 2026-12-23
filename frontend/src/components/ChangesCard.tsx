import { ChevronDown, ChevronRight, FilePlus2, FileDiff, Undo2 } from "lucide-react";
import { useState } from "react";
import { useOmni } from "../state/OmniContext";

function DiffLines({ diff }: { diff: string }) {
  return (
    <pre className="diff">
      {diff.split("\n").map((line, i) => {
        const cls = line.startsWith("+") && !line.startsWith("+++") ? "add"
          : line.startsWith("-") && !line.startsWith("---") ? "del"
          : line.startsWith("@@") ? "hunk" : "";
        return <span className={cls} key={i}>{line}{"\n"}</span>;
      })}
    </pre>
  );
}

/** Proposed file changes, reviewed in place: the one step between "AI answered" and "files changed". */
export function ChangesCard() {
  const { pending, applyChanges, discardChanges, state } = useOmni();
  const [open, setOpen] = useState<string | null>(null);
  if (pending.length === 0) return null;
  const added = pending.reduce((n, p) => n + p.added, 0);
  const removed = pending.reduce((n, p) => n + p.removed, 0);
  return (
    <section className="changes-card" aria-label="Proposed changes">
      <header>
        <div>
          <strong>{pending.length} file{pending.length > 1 ? "s" : ""} ready to update</strong>
          <span><b className="plus">+{added}</b> <b className="minus">−{removed}</b> — nothing is written until you apply. Originals are backed up.</span>
        </div>
        <div className="changes-actions">
          <button className="button secondary" onClick={() => void discardChanges()} disabled={state.busy}>Discard</button>
          <button className="button primary" onClick={() => void applyChanges()} disabled={state.busy}>Apply changes</button>
        </div>
      </header>
      <ul>
        {pending.map((p) => (
          <li key={p.path}>
            <button className="change-row" onClick={() => setOpen(open === p.path ? null : p.path)}>
              {open === p.path ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
              {p.isNew ? <FilePlus2 size={14} /> : <FileDiff size={14} />}
              <span className="change-name">{p.path}</span>
              {p.isNew && <em>new</em>}
              <b className="plus">+{p.added}</b><b className="minus">−{p.removed}</b>
            </button>
            {open === p.path && <DiffLines diff={p.diff} />}
          </li>
        ))}
      </ul>
    </section>
  );
}

export function UndoBar() {
  const { state, undo, pending } = useOmni();
  if (!state.canUndo || pending.length > 0) return null;
  return (
    <div className="undo-bar">
      Changes were applied to your project.
      <button className="button secondary" onClick={() => void undo()} disabled={state.busy}><Undo2 size={14} /> Undo</button>
    </div>
  );
}
