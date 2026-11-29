import { useCallback, useEffect, useState } from "react";
import {
  addRepository, clearToken, getMe, getToken, listRepositories,
  setToken, setUnauthorizedHandler,
} from "./api";
import AddRepoForm from "./components/AddRepoForm";
import AuthForm from "./components/AuthForm";
import RepoList from "./components/RepoList";
import Workspace from "./components/Workspace";

export default function App() {
  const [user, setUser] = useState(null);
  const [checking, setChecking] = useState(Boolean(getToken())); // true while we verify a saved token
  const [repos, setRepos] = useState([]);
  const [selectedId, setSelectedId] = useState(null);
  const [loadError, setLoadError] = useState("");

  const logout = useCallback(() => {
    clearToken();
    setUser(null);
    setRepos([]);
    setSelectedId(null);
  }, []);

  // If the server ever rejects our token, sign out
  useEffect(() => {
    setUnauthorizedHandler(logout);
  }, [logout]);

  // On page load: if a token is saved, check that it still works
  useEffect(() => {
    if (!getToken()) return;
    getMe()
      .then(setUser)
      .catch(() => clearToken())
      .finally(() => setChecking(false));
  }, []);

  const refresh = useCallback(async () => {
    try {
      setRepos(await listRepositories());
      setLoadError("");
    } catch {
      setLoadError("Cannot reach the backend. Is uvicorn running?");
    }
  }, []);

  // Load this user's repositories once they are signed in
  useEffect(() => {
    if (user) refresh();
  }, [user, refresh]);

  // While any repository is still being indexed, re-check every 2 seconds
  useEffect(() => {
    if (!user) return;
    const busy = repos.some((r) => r.status !== "ready" && r.status !== "failed");
    if (!busy) return;
    const timer = setInterval(refresh, 2000);
    return () => clearInterval(timer);
  }, [user, repos, refresh]);

  async function handleAdd(url) {
    await addRepository(url);
    await refresh();
  }

  function handleAuthenticated(data) {
    setToken(data.token);
    setUser(data.user);
  }

  if (checking) {
    return <div className="app"><p className="muted">Loading...</p></div>;
  }

  if (!user) {
    return <AuthForm onAuthenticated={handleAuthenticated} />;
  }

  const userBar = (
    <div className="userbar">
      <span className="muted">{user.email}</span>
      <button className="secondary small" onClick={logout}>Log out</button>
    </div>
  );

  const selectedRepo = repos.find((r) => r.id === selectedId);

  if (selectedRepo) {
    return (
      <div className="app">
        {userBar}
        <Workspace repo={selectedRepo} onBack={() => setSelectedId(null)} />
      </div>
    );
  }

  return (
    <div className="app">
      {userBar}
      <h1>CodeSage</h1>
      <p className="muted">Understand any public GitHub repository, with answers backed by real code.</p>

      <AddRepoForm onAdd={handleAdd} />
      {loadError && <p className="error">{loadError}</p>}
      <RepoList repos={repos} selectedId={selectedId} onOpen={setSelectedId} />
    </div>
  );
}