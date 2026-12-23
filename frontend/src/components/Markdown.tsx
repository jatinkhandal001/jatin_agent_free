import { Check, Copy, FileCode2 } from "lucide-react";
import { Fragment, useState, type ReactNode } from "react";
import { useOmni } from "../state/OmniContext";

type Segment =
  | { kind: "text"; text: string }
  | { kind: "code"; lang: string; text: string }
  | { kind: "file"; path: string; text: string; open: boolean };

const FILE_OPEN = /^<<<FILE (.+?)>>>\r?$/;
const FILE_END = /^<<<END(?::[0-9a-f]+)?>>>\s*$/;

/** Split a reply into prose, fenced code and <<<FILE>>> blocks (also while still streaming). */
export function segments(source: string): Segment[] {
  const out: Segment[] = [];
  let text: string[] = [];
  const flush = () => { if (text.length) { out.push({ kind: "text", text: text.join("\n") }); text = []; } };
  const lines = source.split("\n");
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const file = FILE_OPEN.exec(line);
    if (file) {
      flush();
      const body: string[] = [];
      let closed = false;
      for (i++; i < lines.length; i++) {
        if (FILE_END.test(lines[i])) { closed = true; break; }
        body.push(lines[i]);
      }
      out.push({ kind: "file", path: file[1], text: body.join("\n"), open: !closed });
      continue;
    }
    const fence = /^\s*```(\w*)\s*$/.exec(line);
    if (fence) {
      flush();
      const body: string[] = [];
      for (i++; i < lines.length && !/^\s*```\s*$/.test(lines[i]); i++) body.push(lines[i]);
      out.push({ kind: "code", lang: fence[1], text: body.join("\n") });
      continue;
    }
    text.push(line);
  }
  flush();
  return out;
}

function inline(text: string): ReactNode[] {
  return text.split(/(`[^`\n]+`|\*\*[^*\n]+\*\*)/g).map((part, i) => {
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) return <code key={i}>{part.slice(1, -1)}</code>;
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) return <strong key={i}>{part.slice(2, -2)}</strong>;
    return <Fragment key={i}>{part}</Fragment>;
  });
}

function Prose({ text }: { text: string }) {
  const blocks = text.split(/\n{2,}/);
  return (
    <>
      {blocks.map((block, i) => {
        const lines = block.split("\n");
        const heading = /^(#{1,4})\s+(.*)$/.exec(lines[0]);
        if (heading && lines.length === 1) return <h4 key={i} className="md-heading">{inline(heading[2])}</h4>;
        if (lines.every((l) => /^\s*[-*]\s+/.test(l))) {
          return <ul key={i}>{lines.map((l, j) => <li key={j}>{inline(l.replace(/^\s*[-*]\s+/, ""))}</li>)}</ul>;
        }
        if (lines.every((l) => /^\s*\d+[.)]\s+/.test(l))) {
          return <ol key={i}>{lines.map((l, j) => <li key={j}>{inline(l.replace(/^\s*\d+[.)]\s+/, ""))}</li>)}</ol>;
        }
        if (!block.trim()) return null;
        return <p key={i}>{lines.map((l, j) => <Fragment key={j}>{j > 0 && <br />}{inline(l)}</Fragment>)}</p>;
      })}
    </>
  );
}

function CopyButton({ text }: { text: string }) {
  const { copy } = useOmni();
  const [done, setDone] = useState(false);
  return (
    <button
      className="code-copy"
      onClick={async () => { await copy(text); setDone(true); window.setTimeout(() => setDone(false), 1500); }}
      aria-label="Copy code"
    >
      {done ? <Check size={13} /> : <Copy size={13} />} {done ? "Copied" : "Copy"}
    </button>
  );
}

export function Markdown({ source }: { source: string }) {
  return (
    <div className="markdown">
      {segments(source).map((seg, i) => {
        if (seg.kind === "text") return <Prose key={i} text={seg.text} />;
        if (seg.kind === "code") {
          return (
            <div className="code-block" key={i}>
              <div className="code-head"><span>{seg.lang || "code"}</span><CopyButton text={seg.text} /></div>
              <pre><code>{seg.text}</code></pre>
            </div>
          );
        }
        return (
          <details className="file-block" key={i}>
            <summary>
              <FileCode2 size={14} /> <b>{seg.path}</b>
              <span>{seg.open ? "writing…" : `${seg.text.split("\n").length} lines — review below`}</span>
            </summary>
            <pre><code>{seg.text}</code></pre>
          </details>
        );
      })}
    </div>
  );
}
