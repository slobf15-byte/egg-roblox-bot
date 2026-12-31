import { NextRequest, NextResponse } from "next/server";
import { db } from "@/lib/db";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

export async function GET(request: NextRequest) {
  const secret = process.env.CRON_SECRET;
  const authorization = request.headers.get("authorization");

  if (!secret || authorization !== `Bearer ${secret}`) {
    return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  }

  try {
    // Remove alert rows only. Visitor messages, divine archive, bot logs,
    // heartbeat, and destinations are intentionally left untouched.
    // divine_spawn_history rows linked to deleted alerts follow the schema's
    // ON DELETE CASCADE constraint.
    const result = await db.query("DELETE FROM egg_alerts");
    return NextResponse.json({
      ok: true,
      deletedAlerts: result.rowCount ?? 0,
      ranAt: new Date().toISOString(),
    });
  } catch (error) {
    console.error("Scheduled alert cleanup failed:", error);
    return NextResponse.json({ error: "cleanup_failed" }, { status: 503 });
  }
}
