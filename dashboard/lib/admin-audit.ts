import { db } from "@/lib/db";

export async function ensureAdminAudit() {
  await db.query(`
    CREATE TABLE IF NOT EXISTS admin_audit_logs (
      id BIGSERIAL PRIMARY KEY,
      action TEXT NOT NULL,
      entity_type TEXT NOT NULL,
      entity_ids BIGINT[] NOT NULL DEFAULT '{}',
      details JSONB NOT NULL DEFAULT '{}'::jsonb,
      created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
    );
    CREATE INDEX IF NOT EXISTS admin_audit_logs_created_idx ON admin_audit_logs(created_at DESC);
  `);
}
export async function writeAdminAudit(action: string, entityType: string, ids: number[], details: Record<string, unknown> = {}) {
  await ensureAdminAudit();
  await db.query(
    "INSERT INTO admin_audit_logs(action,entity_type,entity_ids,details) VALUES($1,$2,$3,$4::jsonb)",
    [action, entityType, ids, JSON.stringify(details)]
  );
}
