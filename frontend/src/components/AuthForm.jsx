import { useState } from "react";
import { login, register } from "../api";

export default function AuthForm({ onAuthenticated }) {
  const [mode, setMode] = useState("login"); // "login" or "register"
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const isRegister = mode === "register";

  function switchMode() {
    setMode(isRegister ? "login" : "register");
    setError("");
  }

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    if (isRegister && password.length < 8) {
      setError("Password must be at least 8 characters.");
      return;
    }
    setSubmitting(true);
    try {
      const data = isRegister
        ? await register(email.trim(), password)
        : await login(email.trim(), password);
      onAuthenticated(data); // data = { token, user }
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="auth">
      <h1>CodeSage</h1>
      <p className="muted">Understand any public GitHub repository, with answers backed by real code.</p>

      <form className="auth-form" onSubmit={handleSubmit}>
        <h2 className="form-title">{isRegister ? "Create your account" : "Sign in"}</h2>

        <label>
          Email
          <input
            type="email"
            autoComplete="email"
            required
            value={email}
            onChange={(event) => setEmail(event.target.value)}
          />
        </label>

        <label>
          Password
          <input
            type="password"
            autoComplete={isRegister ? "new-password" : "current-password"}
            required
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
        </label>

        {error && <p className="error">{error}</p>}

        <button type="submit" disabled={submitting}>
          {submitting ? "Please wait..." : isRegister ? "Create account" : "Sign in"}
        </button>

        <p className="muted">
          {isRegister ? "Already have an account? " : "New to CodeSage? "}
          <button type="button" className="link" onClick={switchMode}>
            {isRegister ? "Sign in" : "Create an account"}
          </button>
        </p>
      </form>
    </div>
  );
}