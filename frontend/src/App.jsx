import { useCallback, useEffect, useState } from "react";
import { addRepository, listRepositories } from "./api";
import AddRepoForm from "./components/AddRepoForm";
import RepoList from "./components/RepoList";
import Workspace from "./components/Workspace";

export default function App() {
  const [repos, setRepos] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [loadError, setLoadError] = useState("");

  const refresh = useCallback(async () => {
    try {
      setRepos(await listRepositories());
      setLoadError("");
    } catch {
      setLoadError("Cannot reach the backend. Is uvicorn running?");
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  useEffect(() => {
    const busy = repos.some((r) => r.status !== "ready" && r.status !== "failed");
    if (!busy) return;
    const timer = setInterval(refresh, 2000);
    return () => clearInterval(timer);
  }, [repos, refresh]);

  async function handleAdd(url) {
    await addRepository(url);
    await refresh();
  }

  const selectedRepo = repos.find((r) => r.id === selectedId);

  // If a repository is open, show its workspace instead of the home screen
  if (selectedRepo) {
    return (
      <div className="app">
        <Workspace repo={selectedRepo} onBack={() => setSelectedId(null)} />
      </div>
    );
  }

  return (
    <div className="app">
      <h1>CodeSage</h1>
      <p className="muted">Understand any public GitHub repository, with answers backed by real code.</p>

      <AddRepoForm onAdd={handleAdd} />
      {loadError && <p className="error">{loadError}</p>}
      <RepoList repos={repos} selectedId={selectedId} onOpen={setSelectedId} />
    </div>
  );
}