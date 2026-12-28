import { NextRequest, NextResponse } from "next/server";
import { db } from "@/lib/db";
export const dynamic = "force-dynamic";

async function ensureSettings() {
  await db.query(`CREATE TABLE IF NOT EXISTS site_settings (
    id SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id=1),
    settings JSONB NOT NULL DEFAULT '{}'::jsonb,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
  )`);
  await db.query("INSERT INTO site_settings(id,settings) VALUES(1,'{}'::jsonb) ON CONFLICT(id) DO NOTHING");
}
export async function GET() {
  try {
    await ensureSettings();
    const [alerts, history, settings] = await Promise.all([
      db.query("SELECT id,alert_type,rarity,egg_name,pet_name,location,income,speed,spawn_at,created_at,message_text FROM egg_alerts ORDER BY COALESCE(spawn_at,created_at) DESC LIMIT 150"),
      db.query("SELECT id,divine_name,rarity,location,spawn_at,observed_at,source_name,source_url FROM divine_spawn_archive ORDER BY COALESCE(spawn_at,observed_at) DESC LIMIT 150"),
      db.query("SELECT settings,updated_at FROM site_settings WHERE id=1")
    ]);
    return NextResponse.json({alerts:alerts.rows,history:history.rows,settings:settings.rows[0]?.settings??{},settingsUpdatedAt:settings.rows[0]?.updated_at??null});
  } catch { return NextResponse.json({error:"تعذر تحميل بيانات الإدارة"},{status:503}); }
}
export async function PATCH(req:NextRequest) {
  const body = await req.json().catch(()=>null);
  if (!body || typeof body !== "object") return NextResponse.json({error:"طلب غير صالح"},{status:400});
  try {
    if (body.type === "alert") {
      const id=Number(body.id);
      if (!Number.isSafeInteger(id)||id<=0) return NextResponse.json({error:"معرّف غير صالح"},{status:400});
      const allowed=["rarity","egg_name","pet_name","location","income","speed","message_text"];
      const values=allowed.filter(k=>Object.prototype.hasOwnProperty.call(body,k));
      if (!values.length) return NextResponse.json({error:"لا توجد تعديلات"},{status:400});
      const sets=values.map((k,i)=>"\""+k+"\"=$"+(i+1)).join(",");
      const args=values.map(k=>body[k]===null?null:String(body[k]));
      args.push(id);
      const result=await db.query("UPDATE egg_alerts SET "+sets+" WHERE id=$"+args.length+" RETURNING id",args);
      if (!result.rowCount) return NextResponse.json({error:"التنبيه غير موجود"},{status:404});
      return NextResponse.json({ok:true});
    }
    if (body.type === "history") {
      const id=Number(body.id);
      if (!Number.isSafeInteger(id)||id<=0) return NextResponse.json({error:"معرّف غير صالح"},{status:400});
      const allowed=["divine_name","rarity","location","source_name"];
      const values=allowed.filter(k=>Object.prototype.hasOwnProperty.call(body,k));
      if (!values.length) return NextResponse.json({error:"لا توجد تعديلات"},{status:400});
      const sets=values.map((k,i)=>"\""+k+"\"=$"+(i+1)).join(",");
      const args=values.map(k=>body[k]===null?null:String(body[k]));args.push(id);
      const result=await db.query("UPDATE divine_spawn_archive SET "+sets+" WHERE id=$"+args.length+" RETURNING id",args);
      if (!result.rowCount) return NextResponse.json({error:"السجل غير موجود"},{status:404});
      return NextResponse.json({ok:true});
    }
    if (body.type === "settings") {
      const settings=body.settings;
      if (!settings || typeof settings!=="object" || Array.isArray(settings)) return NextResponse.json({error:"إعدادات غير صالحة"},{status:400});
      const safe={
        storefrontEnabled: settings.storefrontEnabled===true,
        storefrontNotice: typeof settings.storefrontNotice==="string"?settings.storefrontNotice.slice(0,500):"",
        homepageNotice: typeof settings.homepageNotice==="string"?settings.homepageNotice.slice(0,500):"",
        livePageEnabled: settings.livePageEnabled!==false,
        alertsEnabled: settings.alertsEnabled!==false
      };
      await ensureSettings();
      await db.query("UPDATE site_settings SET settings=$1::jsonb,updated_at=NOW() WHERE id=1",[JSON.stringify(safe)]);
      return NextResponse.json({ok:true,settings:safe});
    }
    return NextResponse.json({error:"نوع العملية غير معروف"},{status:400});
  } catch { return NextResponse.json({error:"تعذر حفظ التعديلات"},{status:503}); }
}
export async function DELETE(req:NextRequest) {
  const body=await req.json().catch(()=>({}));
  const id=Number(body.id);
  if(!Number.isSafeInteger(id)||id<=0) return NextResponse.json({error:"معرّف غير صالح"},{status:400});
  try {
    const table=body.type==="alert"?"egg_alerts":body.type==="history"?"divine_spawn_archive":null;
    if(!table) return NextResponse.json({error:"نوع السجل غير معروف"},{status:400});
    const result=await db.query("DELETE FROM "+table+" WHERE id=$1 RETURNING id",[id]);
    if(!result.rowCount) return NextResponse.json({error:"السجل غير موجود"},{status:404});
    return NextResponse.json({ok:true});
  } catch { return NextResponse.json({error:"تعذر حذف السجل"},{status:503}); }
}
