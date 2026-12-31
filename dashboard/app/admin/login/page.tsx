"use client";
import { useState } from "react";
export default function Login() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [recovery, setRecovery] = useState(false);
  const [recoveryCode, setRecoveryCode] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [message, setMessage] = useState("");
  async function go(event: React.FormEvent) {
    event.preventDefault(); setError(""); setMessage("");
    try {
      const response = await fetch("/api/admin/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, password }) });
      if (response.ok) location.href = "/admin";
      else setError("البريد الإلكتروني أو كلمة المرور غير صحيحة");
    } catch { setError("تعذر الاتصال بالخادم. حاول مرة أخرى."); }
  }
  async function reset(event: React.FormEvent) {
    event.preventDefault(); setError(""); setMessage("");
    try {
      const response = await fetch("/api/admin/recover-password", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, recoveryCode, newPassword }) });
      const result = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(result.error || "تعذر استعادة كلمة المرور");
      setMessage("تم تحديث كلمة المرور. ارجع لتسجيل الدخول باستخدام كلمة المرور الجديدة.");
      setRecoveryCode(""); setNewPassword(""); setPassword("");
    } catch (e) { setError(e instanceof Error ? e.message : "تعذر استعادة كلمة المرور"); }
  }
  return <main className="login panel">
    <div className="brand"><div className="logo">🥚</div><div><b>EGGSLOB ADMIN</b><div className="muted" style={{fontSize:12}}>{recovery ? "استعادة كلمة المرور" : "دخول المالك"}</div></div></div>
    {recovery ? <form onSubmit={reset} style={{marginTop:22}}>
      <p className="muted">أدخل بريد الإدارة ورمز الاستعادة الذي تم ضبطه في إعدادات Vercel، ثم اختر كلمة مرور جديدة.</p>
      <label>البريد الإلكتروني للإدارة</label>
      <input type="email" value={email} onChange={event => setEmail(event.target.value)} autoComplete="username" required />
      <label>رمز الاستعادة</label>
      <input type="password" value={recoveryCode} onChange={event => setRecoveryCode(event.target.value)} autoComplete="off" required />
      <label>كلمة المرور الجديدة</label>
      <input type="password" value={newPassword} onChange={event => setNewPassword(event.target.value)} autoComplete="new-password" minLength={10} required />
      <button className="btn" style={{width:"100%"}}>تحديث كلمة المرور</button>
      <button type="button" className="btn" style={{width:"100%",marginTop:8}} onClick={()=>{setRecovery(false);setError("");setMessage("");}}>العودة لتسجيل الدخول</button>
    </form> : <form onSubmit={go} style={{marginTop:22}}>
      <label>البريد الإلكتروني للإدارة</label>
      <input type="email" value={email} onChange={event => setEmail(event.target.value)} autoComplete="username" required />
      <label>كلمة مرور الإدارة</label>
      <input type="password" value={password} onChange={event => setPassword(event.target.value)} autoComplete="current-password" required />
      <button className="btn" style={{width:"100%"}}>دخول لوحة الإدارة</button>
      <button type="button" className="btn" style={{width:"100%",marginTop:8}} onClick={()=>{setRecovery(true);setError("");setMessage("");}}>نسيت كلمة المرور؟</button>
    </form>}
    {error && <p className="error" role="alert">{error}</p>}
    {message && <p className="muted" role="status">{message}</p>}
  </main>;
}