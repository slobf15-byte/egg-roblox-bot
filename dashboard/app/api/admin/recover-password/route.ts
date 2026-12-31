import { NextRequest, NextResponse } from "next/server";
import { createHash, timingSafeEqual } from "node:crypto";
import { db } from "@/lib/db";
import { hashAdminPassword } from "@/lib/admin-password";

export const runtime = "nodejs";

function safeEqual(a: string, b: string) {
  const left = createHash("sha256").update(a).digest();
  const right = createHash("sha256").update(b).digest();
  return timingSafeEqual(left, right);
}

export async function POST(req: NextRequest) {
  const body = await req.json().catch(() => ({}));
  const email = typeof body.email === "string" ? body.email.trim().toLowerCase() : "";
  const code = typeof body.recoveryCode === "string" ? body.recoveryCode : "";
  const next = typeof body.newPassword === "string" ? body.newPassword : "";
  const ownerEmail = process.env.ADMIN_EMAIL?.trim().toLowerCase() || "";
  const recoveryCode = process.env.ADMIN_RECOVERY_CODE || "";

  if (!recoveryCode) return NextResponse.json({ error: "استعادة كلمة المرور غير مفعّلة بعد. يجب ضبط رمز الاستعادة في إعدادات Vercel." }, { status: 503 });
  if (!ownerEmail || !safeEqual(email, ownerEmail) || !safeEqual(code, recoveryCode)) {
    return NextResponse.json({ error: "بيانات الاستعادة غير صحيحة" }, { status: 400 });
  }
  if (next.length < 10 || next.length > 128) {
    return NextResponse.json({ error: "كلمة المرور الجديدة يجب أن تكون بين 10 و128 حرفاً" }, { status: 400 });
  }

  try {
    await db.query("CREATE TABLE IF NOT EXISTS admin_credentials (id integer PRIMARY KEY DEFAULT 1 CHECK (id=1), password_hash text NOT NULL, updated_at timestamptz NOT NULL DEFAULT now())");
    await db.query(
      "INSERT INTO admin_credentials (id,password_hash,updated_at) VALUES (1,$1,now()) ON CONFLICT (id) DO UPDATE SET password_hash=EXCLUDED.password_hash,updated_at=now()",
      [hashAdminPassword(next)]
    );
    return NextResponse.json({ ok: true, message: "تم تحديث كلمة المرور" });
  } catch {
    return NextResponse.json({ error: "تعذر حفظ كلمة المرور حالياً. تحقق من اتصال قاعدة البيانات وحصتها ثم أعد المحاولة." }, { status: 503 });
  }
}
