import { NextRequest, NextResponse } from "next/server";
import { db } from "@/lib/db";
import { ensureAdminAudit } from "@/lib/admin-audit";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function POST(request: NextRequest) {
  const body = await request.json().catch(() => null);
  if (body?.confirm !== "CLEAN_OPERATIONAL_DATA") {
    return NextResponse.json({ error: "تأكيد التنظيف غير صالح." }, { status: 400 });
  }

  try {
    await ensureAdminAudit();
    const client = await db.connect();
    try {
      await client.query("BEGIN");
      const alerts = await client.query("DELETE FROM egg_alerts RETURNING id");
      // Keep the dedicated Divine archive separate from the alert-linked history.
      const divine = await client.query("DELETE FROM divine_spawn_archive RETURNING id");
      const logs = await client.query("DELETE FROM bot_logs RETURNING id");

      const deleted = {
        alerts: alerts.rowCount ?? 0,
        divineArchive: divine.rowCount ?? 0,
        systemLogs: logs.rowCount ?? 0,
      };
      await client.query(
        "INSERT INTO admin_audit_logs(action,entity_type,entity_ids,details) VALUES($1,$2,$3,$4::jsonb)",
        ["cleanup", "operational_data", [], JSON.stringify({ ...deleted, visitorMessagesPreserved: true })]
      );
      await client.query("COMMIT");
      return NextResponse.json({ ok: true, deleted, visitorMessagesPreserved: true, ranAt: new Date().toISOString() });
    } catch (error) {
      await client.query("ROLLBACK").catch(() => {});
      throw error;
    } finally {
      client.release();
    }
  } catch (error) {
    console.error("Manual admin cleanup failed:", error);
    return NextResponse.json({ error: "تعذر تنفيذ التنظيف. لم يتم اعتماد أي حذف جزئي." }, { status: 503 });
  }
}
