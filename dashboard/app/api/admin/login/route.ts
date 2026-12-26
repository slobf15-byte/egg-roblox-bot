import { NextRequest, NextResponse } from "next/server";
export async function POST(req: NextRequest) {
  const body = await req.json().catch(() => ({}));
  const email = typeof body.email === "string" ? body.email.trim().toLowerCase() : "";
  const password = typeof body.password === "string" ? body.password : "";
  const ownerEmail = process.env.ADMIN_EMAIL?.trim().toLowerCase();
  if (!ownerEmail || email !== ownerEmail || !process.env.ADMIN_PASSWORD || password !== process.env.ADMIN_PASSWORD) {
    return NextResponse.json({ error: "بيانات الدخول غير صحيحة" }, { status: 401 });
  }
  const sessionToken = process.env.ADMIN_SESSION_TOKEN;
  if (!sessionToken) return NextResponse.json({ error: "إعداد الجلسة غير مكتمل" }, { status: 500 });
  const response = NextResponse.json({ ok: true });
  response.cookies.set("eggslob_admin", sessionToken, {
    httpOnly: true, secure: process.env.NODE_ENV === "production",
    sameSite: "strict", path: "/", maxAge: 43200,
  });
  return response;
}