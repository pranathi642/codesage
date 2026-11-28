import { useEffect, useState } from "react";
import { createOnboarding, getOnboarding, setStepCompleted } from "../api";
import StepCard from "./StepCard";

const LEVELS = [
  { id: "beginner", label: "Beginner", hint: "New to this kind of codebase. Start from the basics." },
  { id: "intermediate", label: "Intermediate", hint: "Comfortable with the language. Focus on how the parts connect." },
  { id: "experienced", label: "Experienced", hint: "Skip the fundamentals. Focus on design and tricky parts." },
];

export default function Onboarding({ repoId}) {
  const [plan, setPlan] = useState(null);
  const [checking, setChecking] = useState(true);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState("");
  const [level, setLevel] = useState("beginner");
  const [familiarWith, setFamiliarWith] = useState("");
  const [showForm, setShowForm] = useState(false);

  // On load: is there already a saved roadmap for this repository?
  useEffect(() => {
    getOnboarding(repoId)
      .then(setPlan)
      .catch((err) => {
        if (err.status !== 404) setError(err.message); // 404 just means "no roadmap yet"
      })
      .finally(() => setChecking(false));
  }, [repoId]);

  async function handleCreate(event) {
    event.preventDefault();
    setCreating(true);
    setError("");
    try {
      setPlan(await createOnboarding(repoId, level, familiarWith.trim()));
      setShowForm(false);
    } catch (err) {
      setError(err.message);
    } finally {
      setCreating(false);
    }
  }

  async function handleToggle(stepId, completed) {
    try {
      setPlan(await setStepCompleted(repoId, stepId, completed));
    } catch (err) {
      setError(err.message);
    }
  }

  if (checking) return <p className="muted">Loading...</p>;

  if (!plan || showForm) {
    return (
      <form onSubmit={handleCreate}>
        <h3 className="form-title">Create your learning path</h3>
        <p className="muted">
          Tell CodeSage how experienced you are, and it will build a step-by-step path through this repository.
        </p>

        <div className="levels">
          {LEVELS.map((item) => (
            <label key={item.id} className={`level ${level === item.id ? "active" : ""}`}>
              <input
                type="radio"
                name="level"
                value={item.id}
                checked={level === item.id}
                onChange={() => setLevel(item.id)}
              />
              <strong>{item.label}</strong>
              <span>{item.hint}</span>
            </label>
          ))}
        </div>

        <input
          type="text"
          className="full-input"
          maxLength={300}
          placeholder="Anything you already know? (optional, e.g. Python basics)"
          value={familiarWith}
          onChange={(event) => setFamiliarWith(event.target.value)}
        />

        {error && <p className="error">{error}</p>}

        <div className="form-actions">
          <button type="submit" disabled={creating}>
            {creating ? "Building your roadmap... (10-30 seconds)" : "Create my roadmap"}
          </button>
          {plan && (
            <button type="button" className="secondary" onClick={() => setShowForm(false)}>
              Cancel
            </button>
          )}
        </div>
      </form>
    );
  }

  const { completed, total } = plan.progress;

  return (
    <div>
      <div className="plan-header">
        <div>
          <h3 className="form-title">
            Your learning path <span className="chip">{plan.level}</span>
          </h3>
          <p>{plan.summary}</p>
        </div>
        <button
          className="secondary"
          title="Creating a new roadmap resets your progress"
          onClick={() => setShowForm(true)}
        >
          New roadmap
        </button>
      </div>

      <div className="progress-line">
        <div className="progress">
          <div className="progress-bar" style={{ width: `${total ? (completed / total) * 100 : 0}%` }} />
        </div>
        <span>{completed} / {total} steps complete</span>
      </div>

      {error && <p className="error">{error}</p>}

      {plan.steps.map((step) => (
                <StepCard key={step.id} repoId={repoId} step={step} onToggle={handleToggle} />
      ))}
    </div>
  );
}