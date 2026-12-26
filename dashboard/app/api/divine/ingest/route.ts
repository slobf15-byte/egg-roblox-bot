import { NextRequest, NextResponse } from "next/server";
import { db } from "@/lib/db";

export const dynamic = "force-dynamic";

const RIYADH_OFFSET = "+03:00";

function parseTimestamp(value: unknown, fallback: string | null = null): string | null {
  if (value === null || value === undefined || value === "") return fallback;
  const raw = String(value).trim();
  let normalized = raw;
  // The source history timestamps without an explicit zone are interpreted
  // as Saudi local time, matching the bot's existing Divine analyzer.
  if (/^\\d{4}-\\d{2}-\\d{2} \\d{2}:\\d{2}(?::\\d{2})?$/.test(raw)) {
    normalized = raw.replace(" ", "T") + RIYADH_OFFSET;
  } else if (/^\\d{4}-\\d{2}-\\d{2}$/.test(raw)) {
    normalized = raw + "T00:00:00" + RIYADH_OFFSET;
  } else if (/^\\d{4}-\\d{2}-\\d{2}T.*$/.test(raw)
      && !/(Z|[+-]\\d{2}:?\\d{2})$/i.test(raw)) {
    normalized = raw + RIYADH_OFFSET;
  }
  const parsed = new Date(normalized);
  return Number.isNaN(parsed.getTime()) ? fallback : parsed.toISOString();
}

export async function POST(req: NextRequest) {
  const token = process.env.BOT_INGEST_TOKEN;
  if (!token || req.headers.get("authorization") !== "Bearer " + token) {
    return NextResponse.json({ error: "unauthorized" }, { status: 401 });
  }

  let body: any;
  try {
    body = await req.json();
  } catch {
    return NextResponse.json({ error: "invalid_json" }, { status: 400 });
  }

  const sourceEventId = String(body.source_event_id ?? "").trim();
  const divineName = String(body.divine_name ?? "").trim();
  const rarity = String(body.rarity ?? "Divine").trim();
  if (!sourceEventId || !divineName) {
    return NextResponse.json({ error: "missing_event_id_or_name" }, { status: 400 });
  }
  if (!/divine|ديفاين|إلهي|إلهية/i.test(rarity)) {
    return NextResponse.json({ error: "not_divine" }, { status: 400 });
  }

  const now = new Date().toISOString();
  const observedAt = parseTimestamp(body.observed_at, now) ?? now;
  const spawnAt = parseTimestamp(body.spawn_time, null);
  const rawPayload = body.raw_payload && typeof body.raw_payload === "object"
    ? body.raw_payload : {};

  // Ignore old backfill rows outside the 30-day archive window.
  const effectiveTime = spawnAt ?? observedAt;
  if (new Date(effectiveTime).getTime() < Date.now() - 30 * 24 * 60 * 60 * 1000) {
    return NextResponse.json({ ok: true, stored: false, expired: true });
  }

  const client = await db.connect();
  try {
    await client.query("BEGIN");
    await client.query(
      "DELETE FROM divine_spawn_archive WHERE COALESCE(spawn_at, observed_at) < NOW() - INTERVAL '30 days'"
    );
    const result = await client.query(
      `INSERT INTO divine_spawn_archive
        (source_event_id, divine_name, rarity, location, spawn_at, observed_at,
         source_name, source_url, pet_image, egg_image, raw_payload)
       VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11::jsonb)
       ON CONFLICT (source_event_id) DO UPDATE SET
         divine_name = EXCLUDED.divine_name,
         rarity = EXCLUDED.rarity,
         location = COALESCE(EXCLUDED.location, divine_spawn_archive.location),
         spawn_at = COALESCE(EXCLUDED.spawn_at, divine_spawn_archive.spawn_at),
         source_url = COALESCE(EXCLUDED.source_url, divine_spawn_archive.source_url),
         pet_image = COALESCE(EXCLUDED.pet_image, divine_spawn_archive.pet_image),
         egg_image = COALESCE(EXCLUDED.egg_image, divine_spawn_archive.egg_image),
         raw_payload = EXCLUDED.raw_payload
       RETURNING id`,
      [
        sourceEventId, divineName, rarity,
        body.location ? String(body.location) : null,
        spawnAt, observedAt,
        body.source_name ? String(body.source_name) : "Eggslob Divine Tracker",
        body.source_url ? String(body.source_url) : null,
        body.pet_image ? String(body.pet_image) : null,
        body.egg_image ? String(body.egg_image) : null,
        JSON.stringify(rawPayload),
      ]
    );
    await client.query("COMMIT");
    return NextResponse.json({ ok: true, stored: true, id: result.rows[0]?.id ?? null });
  } catch (error) {
    await client.query("ROLLBACK");
    console.error("Divine archive ingest failed:", error);
    return NextResponse.json({ error: "archive_insert_failed" }, { status: 500 });
  } finally {
    client.release();
  }
}
