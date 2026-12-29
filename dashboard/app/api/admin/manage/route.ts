import { NextRequest, NextResponse } from "next/server";
import { db } from "@/lib/db";
import { ensureAdminAudit, writeAdminAudit } from "@/lib/admin-audit";
export const dynamic = "force-dynamic";
async function ensureSettings() {
  await db.query(`CREATE TABLE IF NOT EXISTS site_settings (id SMALLINT PRIMARY KEY DEFAULT 1 CHECK(id=1),settings JSONB NOT NULL DEFAULT '{}'::jsonb,updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW())`);
  await db.query("INSERT INTO site_settings(id,settings) VALUES(1,'{}'::jsonb) ON CONFLICT(id) DO NOTHING");
}
export async function GET() {
  try {
    await Promise.all([ensureSettings(), ensureAdminAudit()]);
    const [alerts, history, settings, audit] = await Promise.all([
      db.query("SELECT id,alert_type,rarity,egg_name,pet_name,location,income,speed,game_url,spawn_at,alert_sent_at,created_at,message_text FROM egg_alerts WHERE COALESCE(raw_payload->>'source','') <> 'stealegg_live_history' AND LOWER(COALESCE(source_name,'')) <> 'stealegg live stock' ORDER BY COALESCE(spawn_at,created_at) DESC LIMIT 500"),
      db.query("SELECT id,divine_name,rarity,location,spawn_at,observed_at,source_name,source_url FROM divine_spawn_archive ORDER BY COALESCE(spawn_at,observed_at) DESC LIMIT 500"),
      db.query("SELECT settings,updated_at FROM site_settings WHERE id=1"),
      db.query("SELECT id,action,entity_type,entity_ids,details,created_at FROM admin_audit_logs ORDER BY created_at DESC LIMIT 100")
    ]);
    return NextResponse.json({alerts:alerts.rows,history:history.rows,settings:settings.rows[0]?.settings??{},settingsUpdatedAt:settings.rows[0]?.updated_at??null,audit:audit.rows});
  } catch {
    return NextResponse.json({error:"تعذر تحميل بيانات الإدارة"},{status:503});
  }
}
export async function PATCH(req: NextRequest) {
  const body = await req.json().catch(()=>null);
  if (!body || typeof body !== "object") return NextResponse.json({error:"طلب غير صالح"},{status:400});
  try {
    if (body.type === "alert" || body.type === "history") {
      const id = Number(body.id);
      if (!Number.isSafeInteger(id) || id <= 0) return NextResponse.json({error:"معرّف غير صالح"},{status:400});
      const allowed = body.type === "alert" ? ["rarity","egg_name","pet_name","location","income","speed","message_text"] : ["divine_name","rarity","location","source_name"];
      const values = allowed.filter(k=>Object.prototype.hasOwnProperty.call(body,k));
      if (!values.length) return NextResponse.json({error:"لا توجد تعديلات"},{status:400});
      const table = body.type === "alert" ? "egg_alerts" : "divine_spawn_archive";
      const sets = values.map((k,i)=>"\"" + k + "\"=$" + (i+1)).join(",");
      const args:any[] = values.map(k=>body[k]===null?null:String(body[k]).slice(0,2000));
      args.push(id);
      const result = await db.query("UPDATE " + table + " SET " + sets + " WHERE id=$" + args.length + " RETURNING id",args);
      if (!result.rowCount) return NextResponse.json({error:"السجل غير موجود"},{status:404});
      await writeAdminAudit("update",body.type,[id],{fields:values});
      return NextResponse.json({ok:true});
    }
    if (body.type === "settings") {
      const s = body.settings;
      if (!s || typeof s !== "object" || Array.isArray(s)) return NextResponse.json({error:"إعدادات غير صالحة"},{status:400});
      const safe = {storefrontEnabled:s.storefrontEnabled===true,storefrontNotice:typeof s.storefrontNotice==="string"?s.storefrontNotice.slice(0,500):"",homepageNotice:typeof s.homepageNotice==="string"?s.homepageNotice.slice(0,500):"",livePageEnabled:s.livePageEnabled!==false,alertsEnabled:s.alertsEnabled!==false};
      await ensureSettings();
      await db.query("UPDATE site_settings SET settings=$1::jsonb,updated_at=NOW() WHERE id=1",[JSON.stringify(safe)]);
      await writeAdminAudit("update","settings",[],{keys:Object.keys(safe)});
      return NextResponse.json({ok:true,settings:safe});
    }
    return NextResponse.json({error:"نوع العملية غير معروف"},{status:400});
  } catch {
    return NextResponse.json({error:"تعذر حفظ التعديلات"},{status:503});
  }
}
export async function DELETE(req: NextRequest) {
  const body = await req.json().catch(()=>({}));
  const type = body?.type;
  const rawIds = Array.isArray(body?.ids) ? body.ids : [body?.id];
  const ids = [...new Set(rawIds.map((v:unknown)=>Number(v)).filter((v:number)=>Number.isSafeInteger(v)&&v>0))].slice(0,100);
  if (!["alert","history"].includes(type) || !ids.length) return NextResponse.json({error:"حدد سجلاً صالحاً للحذف"},{status:400});
  const table = type === "alert" ? "egg_alerts" : "divine_spawn_archive";
  try {
    const result = await db.query("DELETE FROM " + table + " WHERE id = ANY($1::bigint[]) RETURNING id", [ids]);
    const deleted = result.rows.map((row:any)=>Number(row.id));
    if (deleted.length) await writeAdminAudit("delete",type,deleted,{count:deleted.length});
    return NextResponse.json({ok:true,deleted:deleted.length,ids:deleted});
  } catch {
    return NextResponse.json({error:"تعذر حذف السجلات"},{status:503});
  }
}
