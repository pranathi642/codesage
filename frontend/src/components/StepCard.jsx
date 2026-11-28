import { useState } from "react";
import ReactMarkdown from "react-markdown";
import { getLesson } from "../api";
import Quiz from "./Quiz";

// Show citations like [src/a.py:1-8] as code, so underscores in file names don't turn into bold text
const withCodeCitations = (text) => text.replace(/\[([^\[\]]*:\d+[^\[\]]*)\]/g, "`[$1]`");

export default function StepCard({ repoId, step, onToggle }) {
  const [lesson, setLesson] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function startLesson() {
    setLoading(true);
    setError("");
    try {
      setLesson(await getLesson(repoId, step.id));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className={`card step ${step.completed ? "done" : ""}`}>
      <div className="card-header">
        <h3>
          <span className="step-number">{step.id}</span> {step.title}
        </h3>
        <label className="check">
          <input
            type="checkbox"
            checked={step.completed}
            onChange={(event) => onToggle(step.id, event.target.checked)}
          />
          Done
        </label>
      </div>
      <p className="muted">About {step.estimated_minutes} minutes</p>
      <p>{step.goal}</p>

      {step.key_files.length > 0 && (
        <>
          <h4>Files to read</h4>
          <ul className="notes">
            {step.key_files.map((file, index) => (
              <li key={`${file.path}-${index}`}>
                <code>{file.path}</code>
                <span>Look for: {file.look_for}</span>
              </li>
            ))}
          </ul>
        </>
      )}



      {!lesson && (
        <button onClick={startLesson} disabled={loading}>
          {loading ? "Preparing your lesson... (10-30 seconds)" : "Start lesson"}
        </button>
      )}
      {error && <p className="error">{error}</p>}

      {lesson && (
        <div className="lesson">
          <h4>Lesson</h4>
          <div className="markdown">
            <ReactMarkdown>{withCodeCitations(lesson.explanation)}</ReactMarkdown>
          </div>
          <p className="muted">
            Citations checked: {lesson.citations.verified} of {lesson.citations.total} point to
            code that was used to write this lesson.
          </p>
          <Quiz quiz={lesson.quiz} />
        </div>
      )}
    </div>
  );
}