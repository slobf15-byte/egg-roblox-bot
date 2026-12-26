"use client";
import { useState } from "react";
export default function Login() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  async function go(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    const response = await fetch("/api/admin/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
    });
    if (response.ok) location.href = "/admin";
    else setError("البريد الإلكتروني أو كلمة المرور غير صحيحة");
  }
  return <main className="login panel">
    <div className="brand"><div className="logo">🥚</div><div><b>EGGSLOB ADMIN</b><div className="muted" style={{fontSize:12}}>دخول المالك</div></div></div>
    <form onSubmit={go} style={{marginTop:22}}>
      <label>البريد الإلكتروني للإدارة</label>
      <input type="email" value={email} onChange={event => setEmail(event.target.value)} autoComplete="username" required />
      <label>كلمة مرور الإدارة</label>
      <input type="password" value={password} onChange={event => setPassword(event.target.value)} autoComplete="current-password" required />
      <button className="btn" style={{width:"100%"}}>دخول لوحة الإدارة</button>
      {error && <p className="error">{error}</p>}
    </form>
  </main>;
}