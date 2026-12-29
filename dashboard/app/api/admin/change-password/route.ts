import { NextRequest, NextResponse } from "next/server";
import { db } from "@/lib/db";
import { hashAdminPassword, verifyAdminPassword } from "@/lib/admin-password";
export async function POST(req: NextRequest) {
  const body = await req.json().catch(() => ({}));
  const current = typeof body.currentPassword === "string" ? body.currentPassword : "";
  const next = typeof body.newPassword === "string" ? body.newPassword : "";
  if (next.length < 10) return NextResponse.json({ error: "كلمة المرور الجديدة يجب أن تكون 10 أحرف على الأقل" }, { status: 400 });
  try {
    await db.query("CREATE TABLE IF NOT EXISTS admin_credentials (id integer PRIMARY KEY DEFAULT 1 CHECK (id=1), password_hash text NOT NULL, updated_at timestamptz NOT NULL DEFAULT now())");
    const saved = await db.query("SELECT password_hash FROM admin_credentials WHERE id=1");
    const valid = saved.rows[0] ? verifyAdminPassword(current, saved.rows[0].password_hash) : current === process.env.ADMIN_PASSWORD;
    if (!valid) return NextResponse.json({ error: "كلمة المرور الحالية غير صحيحة" }, { status: 401 });
    await db.query("INSERT INTO admin_credentials (id,password_hash,updated_at) VALUES (1,$1,now()) ON CONFLICT (id) DO UPDATE SET password_hash=EXCLUDED.password_hash,updated_at=now()", [hashAdminPassword(next)]);
    return NextResponse.json({ ok: true, message: "تم تغيير كلمة المرور. استخدم الجديدة في تسجيل الدخول القادم." });
  } catch { return NextResponse.json({ error: "تعذر حفظ كلمة المرور الجديدة" }, { status: 500 }); }
}
