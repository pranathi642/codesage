import { useEffect, useRef, useState } from "react";
import { askQuestion } from "../api";
import AnswerMessage from "./AnswerMessage";

const STARTERS = [
  "What does this project do and how is it structured?",
  "Where does the application start running?",
  "How does error handling work in this project?",
];

export default function Chat({ repoId }) {
  const [messages, setMessages] = useState([]);
  const [question, setQuestion] = useState("");
  const [loading, setLoading] = useState(false);
  const bottomRef = useRef(null);

  // Scroll to the newest message whenever the conversation changes
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  async function send(text) {
    const clean = text.trim();
    if (!clean || loading) return;

    setMessages((previous) => [...previous, { role: "user", text: clean }]);
    setQuestion("");
    setLoading(true);
    try {
      const data = await askQuestion(repoId, clean);
      setMessages((previous) => [
        ...previous,
        { role: "assistant", answer: data.answer, verification: data.verification, sources: data.sources },
      ]);
    } catch (err) {
      setMessages((previous) => [...previous, { role: "error", text: err.message }]);
    } finally {
      setLoading(false);
    }
  }

    // Another tab (e.g. Onboarding) asked us to send a question
  
  
  function handleSubmit(event) {
    event.preventDefault();
    send(question);
  }

  return (
    <div>
      {messages.length === 0 && (
        <div className="starters">
          <p className="muted">Ask anything about this repository. For example:</p>
          {STARTERS.map((starter) => (
            <button key={starter} className="starter" onClick={() => send(starter)}>
              {starter}
            </button>
          ))}
        </div>
      )}

      {messages.map((message, index) => {
        if (message.role === "user") {
          return <div key={index} className="message user">{message.text}</div>;
        }
        if (message.role === "error") {
          return <div key={index} className="message error-message">{message.text}</div>;
        }
        return (
          <AnswerMessage
            key={index}
            answer={message.answer}
            verification={message.verification}
            sources={message.sources}
          />
        );
      })}

      {loading && <p className="muted">Searching the code and writing an answer... this can take up to 30 seconds.</p>}
      <div ref={bottomRef} />

      <form onSubmit={handleSubmit}>
        <div className="form-row">
          <input
            type="text"
            placeholder="Ask a question about this code..."
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
          />
          <button type="submit" disabled={loading || !question.trim()}>Ask</button>
        </div>
      </form>
    </div>
  );
}