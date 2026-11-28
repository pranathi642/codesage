const STAGES = ["queued", "cloning", "scanning", "chunking", "embedding", "ready"];

function progressPercent(status) {
  return Math.round((STAGES.indexOf(status) / (STAGES.length - 1)) * 100);
}

export default function RepoList({ repos, selectedId, onOpen }) {
  if (repos.length === 0) {
    return <p className="muted">No repositories yet. Add one above to get started.</p>;
  }

  return (
    <div>
      {repos.map((repo) => (
        <div key={repo.id} className={`card ${repo.id === selectedId ? "selected" : ""}`}>
          <div className="card-header">
            <h3>{repo.owner}/{repo.name}</h3>
            <span className={`badge badge-${repo.status}`}>{repo.status}</span>
          </div>

          {repo.status === "ready" && (
            <>
              <p className="muted">
                {repo.file_count} files · {repo.chunk_count} code chunks ·{" "}
                {Object.keys(repo.languages).join(", ")}
              </p>
              <button onClick={() => onOpen(repo.id)}>Open</button>
            </>
          )}

          {repo.status !== "ready" && repo.status !== "failed" && (
            <>
              <div className="progress">
                <div className="progress-bar" style={{ width: `${progressPercent(repo.status)}%` }} />
              </div>
              <p className="muted">{repo.status_detail}</p>
            </>
          )}

          {repo.status === "failed" && <p className="error">{repo.error}</p>}
        </div>
      ))}
    </div>
  );
}