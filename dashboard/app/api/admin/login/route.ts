import { NextRequest, NextResponse } from "next/server";
import { db } from "@/lib/db";
import { verifyAdminPassword } from "@/lib/admin-password";
export async function POST(req: NextRequest) {
  const body = await req.json().catch(() => ({}));
  const email = typeof body.email === "string" ? body.email.trim().toLowerCase() : "";
  const password = typeof body.password === "string" ? body.password : "";
  const ownerEmail = process.env.ADMIN_EMAIL?.trim().toLowerCase();
  if (!ownerEmail || email !== ownerEmail || !password) return NextResponse.json({ error: "بيانات الدخول غير صحيحة" }, { status: 401 });
  let valid = false;
  try {
    await db.query("CREATE TABLE IF NOT EXISTS admin_credentials (id integer PRIMARY KEY DEFAULT 1 CHECK (id=1), password_hash text NOT NULL, updated_at timestamptz NOT NULL DEFAULT now())");
    const saved = await db.query("SELECT password_hash FROM admin_credentials WHERE id=1");
    valid = saved.rows[0] ? verifyAdminPassword(password, saved.rows[0].password_hash) : password === process.env.ADMIN_PASSWORD;
  } catch { return NextResponse.json({ error: "تعذر التحقق من بيانات الإدارة" }, { status: 500 }); }
  if (!valid) return NextResponse.json({ error: "بيانات الدخول غير صحيحة" }, { status: 401 });
  const sessionToken = process.env.ADMIN_SESSION_TOKEN;
  if (!sessionToken) return NextResponse.json({ error: "إعداد الجلسة غير مكتمل" }, { status: 500 });
  const response = NextResponse.json({ ok: true });
  response.cookies.set("eggslob_admin", sessionToken, { httpOnly: true, secure: process.env.NODE_ENV === "production", sameSite: "strict", path: "/", maxAge: 43200 });
  return response;
}
