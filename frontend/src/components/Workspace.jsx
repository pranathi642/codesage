import { useState } from "react";
import Chat from "./Chat";
import Onboarding from "./Onboarding";
import Overview from "./Overview";

const TABS = [
  { id: "overview", label: "Overview" },
  { id: "chat", label: "Ask CodeSage" },
  { id: "onboarding", label: "Onboarding" },
];

export default function Workspace({ repo, onBack }) {
  const [tab, setTab] = useState("overview");

  return (
    <div>
      <div className="topbar">
        <button className="secondary" onClick={onBack}>← All repositories</button>
        <h2>{repo.owner}/{repo.name}</h2>
      </div>

      <div className="tabs">
        {TABS.map((t) => (
          <button
            key={t.id}
            className={`tab ${tab === t.id ? "active" : ""}`}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      <div className="panel">
        {tab === "overview" && <Overview repoId={repo.id} />}

        {/* Chat and Onboarding stay mounted (just hidden) so their state survives tab switches */}
        <div style={{ display: tab === "chat" ? "block" : "none" }}>
          <Chat repoId={repo.id} />
        </div>
        <div style={{ display: tab === "onboarding" ? "block" : "none" }}>
          <Onboarding repoId={repo.id} />
        </div>
      </div>
    </div>
  );
}