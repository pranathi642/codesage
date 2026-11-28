import { useCallback, useEffect, useState } from "react";
import { getOverview } from "../api";

function Chips({ items }) {
  if (!items?.length) return <p className="muted">None found.</p>;
  return (
    <div className="chips">
      {items.map((item) => (
        <span key={item} className="chip">{item}</span>
      ))}
    </div>
  );
}

function FileNotes({ items }) {
  if (!items?.length) return <p className="muted">None identified.</p>;
  return (
    <ul className="notes">
      {items.map((item, index) => (
        <li key={`${item.path}-${index}`}>
          <code>{item.path}</code>
          <span>{item.why}</span>
        </li>
      ))}
    </ul>
  );
}

export default function Overview({ repoId }) {
  const [overview, setOverview] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(
    async (refresh = false) => {
      setLoading(true);
      setError("");
      try {
        setOverview(await getOverview(repoId, refresh));
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    },
    [repoId]
  );

  useEffect(() => {
    load();
  }, [load]);

  if (loading) {
    return <p className="muted">Preparing the overview... the first time can take 10–30 seconds.</p>;
  }

  if (error) {
    return (
      <div>
        <p className="error">{error}</p>
        <button onClick={() => load()}>Try again</button>
      </div>
    );
  }

  return (
    <div>
      <section className="section">
        <h3>What this project does</h3>
        <p>{overview.purpose}</p>
      </section>

      <section className="section">
        <h3>Languages</h3>
        <Chips items={overview.languages} />
      </section>

      <section className="section">
        <h3>Frameworks and libraries</h3>
        <Chips items={overview.frameworks} />
      </section>

      <section className="section">
        <h3>How it is organised</h3>
        <p>{overview.structure_summary}</p>
      </section>

      <section className="section">
        <h3>Where it starts</h3>
        <FileNotes items={overview.entry_points} />
      </section>

      <section className="section">
        <h3>Read these files first</h3>
        <FileNotes items={overview.important_files} />
      </section>

      <section className="section">
        <h3>Main modules</h3>
        <FileNotes items={overview.major_modules} />
      </section>

      <section className="section">
        <h3>How to run it</h3>
        <p className="preline">{overview.how_to_run}</p>
      </section>

      <p className="muted">
        File paths were checked against the real repository
        {overview.dropped_paths ? ` (${overview.dropped_paths} invalid path(s) removed)` : ""}.{" "}
        <button className="secondary" onClick={() => load(true)}>Regenerate</button>
      </p>
    </div>
  );
}