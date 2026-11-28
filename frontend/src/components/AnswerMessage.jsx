import { useState } from "react";
import ReactMarkdown, { defaultUrlTransform } from "react-markdown";

const CITATION = /([A-Za-z0-9_./\\-]+\.[A-Za-z0-9]+):(\d+)(?:-(\d+))?/g;

const LABELS = {
  strong: "Strong evidence",
  moderate: "Moderate evidence",
  weak: "Weak evidence",
  declined: "Not enough evidence in the repository",
};

// Turn every [path:12-30] in the answer into a special markdown link: [`path:12-30`](cite:path:12-30)
function linkCitations(text) {
  return text.replace(/\[([^\[\]]+)\]/g, (whole, inner) => {
    const matches = [...inner.matchAll(CITATION)];
    if (matches.length === 0) return whole;
    return matches
      .map((m) => `[\`${m[0]}\`](cite:${m[1]}:${m[2]}-${m[3] || m[2]})`)
      .join(" ");
  });
}

function Verification({ verification }) {
  return (
    <div className="verification">
      <span className={`evidence evidence-${verification.label}`}>
        {LABELS[verification.label] || verification.label}
      </span>
      <details>
        <summary>Why this label?</summary>
        <ul>
          {verification.reasons.map((reason) => (
            <li key={reason}>{reason}</li>
          ))}
        </ul>
      </details>
    </div>
  );
}

function SourceCard({ source, open, onToggle, highlight }) {
  const lines = source.content.split("\n");
  const name = source.parent ? `${source.parent}.${source.symbol}` : source.symbol;

  return (
    <div className="source">
      <button className="source-header" onClick={onToggle}>
        <span>
          <code>{source.file_path}:{source.start_line}-{source.end_line}</code> {name}
        </span>
        <span className="found-by">{source.found_by.join(" + ")}</span>
      </button>
      {open && (
        <pre className="code">
          {lines.map((line, index) => {
            const number = source.start_line + index;
            const hot =
              highlight &&
              highlight.path === source.file_path &&
              number >= highlight.start &&
              number <= highlight.end;
            return (
              <div key={number} className={hot ? "line hot" : "line"}>
                <span className="num">{number}</span>
                {line || " "}
              </div>
            );
          })}
        </pre>
      )}
    </div>
  );
}

export default function AnswerMessage({ answer, verification, sources }) {
  const [showSources, setShowSources] = useState(false);
  const [openCards, setOpenCards] = useState([]);
  const [highlight, setHighlight] = useState(null);
  const [warning, setWarning] = useState("");

  function openCitation(path, start, end) {
    setShowSources(true);
    const index = sources.findIndex(
      (s) => s.file_path === path && start >= s.start_line && end <= s.end_line
    );
    if (index === -1) {
      setWarning(`${path}:${start}-${end} does not match any code that was retrieved for this answer.`);
      return;
    }
    setWarning("");
    setOpenCards((previous) => (previous.includes(index) ? previous : [...previous, index]));
    setHighlight({ path, start, end });
  }

  function toggleCard(index) {
    setOpenCards((previous) =>
      previous.includes(index) ? previous.filter((i) => i !== index) : [...previous, index]
    );
  }

  return (
    <div className="message assistant">
      <div className="markdown">
        <ReactMarkdown
          // Allow our own "cite:" links, but keep the default safety filter for everything else
          urlTransform={(url) => (url.startsWith("cite:") ? url : defaultUrlTransform(url))}
          components={{
            a: ({ href, children }) => {
              const match = href?.match(/^cite:(.+):(\d+)-(\d+)$/);
              if (!match) {
                return <a href={href} target="_blank" rel="noreferrer">{children}</a>;
              }
              const [, path, start, end] = match;
              const file = path.split("/").pop();
              return (
                <button
                  className="cite"
                  title={`${path}:${start}-${end}`}
                  onClick={() => openCitation(path, Number(start), Number(end))}
                >
                  {file}:{start}{end !== start ? `-${end}` : ""}
                </button>
              );
            },
          }}
        >
          {linkCitations(answer)}
        </ReactMarkdown>
      </div>

      <Verification verification={verification} />

      {warning && <p className="error">{warning}</p>}

      <button className="secondary small" onClick={() => setShowSources(!showSources)}>
        {showSources ? "Hide" : "Show"} sources ({sources.length})
      </button>

      {showSources &&
        sources.map((source, index) => (
          <SourceCard
            key={`${source.file_path}-${source.start_line}-${index}`}
            source={source}
            open={openCards.includes(index)}
            onToggle={() => toggleCard(index)}
            highlight={highlight}
          />
        ))}
    </div>
  );
}