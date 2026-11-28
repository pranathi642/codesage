import { useState } from "react";

export default function AddRepoForm({ onAdd }) {
  const [url, setUrl] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  async function handleSubmit(event) {
    event.preventDefault(); // stop the browser from reloading the page
    setError("");
    setSubmitting(true);
    try {
      await onAdd(url.trim());
      setUrl("");
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={handleSubmit}>
      <div className="form-row">
        <input
          type="text"
          placeholder="https://github.com/owner/repository"
          value={url}
          onChange={(event) => setUrl(event.target.value)}
        />
        <button type="submit" disabled={submitting || !url.trim()}>
          {submitting ? "Adding..." : "Analyze repository"}
        </button>
      </div>
      {error && <p className="error">{error}</p>}
    </form>
  );
}