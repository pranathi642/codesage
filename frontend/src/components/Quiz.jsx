import { useState } from "react";

export default function Quiz({ quiz }) {
  const [answers, setAnswers] = useState({}); // question index -> chosen option index

  if (quiz.length === 0) return null;

  const correctCount = quiz.filter((q, index) => answers[index] === q.correct_index).length;
  const allAnswered = Object.keys(answers).length === quiz.length;

  return (
    <div className="quiz">
      <h4>Check your understanding</h4>
      {quiz.map((q, qIndex) => {
        const chosen = answers[qIndex];
        const answered = chosen !== undefined;
        return (
          <div key={qIndex} className="question">
            <p><strong>{qIndex + 1}. {q.question}</strong></p>
            {q.options.map((option, oIndex) => {
              let className = "option";
              if (answered && oIndex === q.correct_index) className += " correct";
              else if (answered && oIndex === chosen) className += " wrong";
              return (
                <button
                  key={oIndex}
                  className={className}
                  disabled={answered}
                  onClick={() => setAnswers((previous) => ({ ...previous, [qIndex]: oIndex }))}
                >
                  {option}
                </button>
              );
            })}
            {answered && (
              <p className="muted">
                {chosen === q.correct_index ? "Correct. " : "Not quite. "}
                {q.why}
              </p>
            )}
          </div>
        );
      })}
      {allAnswered && <p className="score">You got {correctCount} of {quiz.length}.</p>}
    </div>
  );
}