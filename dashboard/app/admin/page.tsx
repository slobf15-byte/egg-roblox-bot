"use client";
import { useCallback,useEffect,useMemo,useState } from "react";
type Row={id:number;[key:string]:any};
const stamp=(v:string|null)=>v?new Date(v).toLocaleString("ar-SA",{timeZone:"Asia/Riyadh"}):"—";
const PAGE=20;
export default function Admin(){
 const [tab,setTab]=useState("home"),[data,setData]=useState<any>({}),[busy,setBusy]=useState(false),[msg,setMsg]=useState(""),[error,setError]=useState("");
 const [settings,setSettings]=useState<any>({storefrontEnabled:false,storefrontNotice:"",homepageNotice:"",livePageEnabled:true,alertsEnabled:true});
 const [search,setSearch]=useState(""),[rarity,setRarity]=useState("all"),[page,setPage]=useState(0),[selected,setSelected]=useState<number[]>([]);
 const [currentPassword,setCurrentPassword]=useState(""),[newPassword,setNewPassword]=useState(""),[passwordMessage,setPasswordMessage]=useState("");
 const [cleanupResult,setCleanupResult]=useState<any>(null);
 const load=useCallback(async()=>{
  setError("");
  try{
   const [a,b,c]=await Promise.all([fetch("/api/admin/overview",{cache:"no-store"}),fetch("/api/admin/manage",{cache:"no-store"}),fetch("/api/admin/visitor-messages",{cache:"no-store"})]);
   if(!a.ok||!b.ok)throw new Error("تعذر تحميل بيانات الإدارة. حدّث الصفحة أو سجّل الدخول مجدداً.");
   const x=await a.json(),y=await b.json(),z=c.ok?await c.json():{};
   setData({...x,...y,messages:z.messages||[]});
   setSettings((s:any)=>({...s,...y.settings}));
  }catch(e){setError(e instanceof Error?e.message:"تعذر التحميل");}
 },[]);
 useEffect(()=>{load()},[load]);
 useEffect(()=>{setPage(0);setSelected([])},[tab,search,rarity]);
 async function requestDelete(type:string,ids:number[]){
  if(!ids.length)return;
  if(!confirm("سيتم حذف "+ids.length+" سجل نهائياً. هل تريد المتابعة؟"))return;
  setBusy(true);setError("");setMsg("");
  try{
   const endpoint=type==="visitor"?"/api/admin/visitor-messages":"/api/admin/manage";
   const r=await fetch(endpoint,{method:"DELETE",headers:{"Content-Type":"application/json"},body:JSON.stringify({type:type==="visitor"?undefined:type,ids})});
   const result=await r.json().catch(()=>({}));
   if(!r.ok)throw new Error(result.error||"تعذر الحذف");
   setMsg("تم حذف "+(result.deleted??ids.length)+" سجل بنجاح.");
   setSelected([]);await load();
  }catch(e){setError(e instanceof Error?e.message:"فشل الحذف")}finally{setBusy(false)}
 }
 async function edit(type:string,row:Row){
  const isHistory=type==="history";
  const name=prompt(isHistory?"اسم الديفاين":"اسم الحيوان",row.pet_name||row.divine_name||"");
  if(name===null)return;
  const region=prompt("المنطقة",row.location||"");if(region===null)return;
  const body=isHistory?{type,id:row.id,divine_name:name,location:region}:{type,id:row.id,pet_name:name,location:region};
  setBusy(true);
  try{const r=await fetch("/api/admin/manage",{method:"PATCH",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)});if(!r.ok)throw new Error("تعذر حفظ التعديل");setMsg("تم تحديث السجل.");await load()}
  catch(e){setError(e instanceof Error?e.message:"فشل الحفظ")}finally{setBusy(false)}
 }
 async function saveSettings(){
  setBusy(true);setError("");try{const r=await fetch("/api/admin/manage",{method:"PATCH",headers:{"Content-Type":"application/json"},body:JSON.stringify({type:"settings",settings})});const v=await r.json().catch(()=>({}));if(!r.ok)throw new Error(v.error||"تعذر حفظ الإعدادات");setMsg("تم حفظ الإعدادات.");await load()}
  catch(e){setError(e instanceof Error?e.message:"فشل الحفظ")}finally{setBusy(false)}
 }
 async function changePassword(e:React.FormEvent){e.preventDefault();setPasswordMessage("");setBusy(true);try{const r=await fetch("/api/admin/change-password",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({currentPassword,newPassword})});const v=await r.json();if(!r.ok)throw new Error(v.error||"تعذر تغيير كلمة المرور");setPasswordMessage(v.message);setCurrentPassword("");setNewPassword("")}catch(e){setPasswordMessage(e instanceof Error?e.message:"تعذر تغيير كلمة المرور")}finally{setBusy(false)}}
 async function runManualCleanup(){
  const confirmation=prompt("سيتم حذف التنبيهات وأرشيف Divine وسجلات النظام فقط. سجل الزوار والإعدادات ووجهات الإرسال ستبقى كما هي. اكتب تنظيف للمتابعة:");
  if(confirmation!=="تنظيف")return;
  setBusy(true);setError("");setMsg("");setCleanupResult(null);
  try{
   const r=await fetch("/api/admin/cleanup",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({confirm:"CLEAN_OPERATIONAL_DATA"})});
   const v=await r.json().catch(()=>({}));if(!r.ok)throw new Error(v.error||"تعذر تنفيذ التنظيف");
   setCleanupResult(v.deleted);setMsg("اكتمل التنظيف اليدوي مع الحفاظ على سجل الزوار.");await load();
  }catch(e){setError(e instanceof Error?e.message:"فشل التنظيف")}finally{setBusy(false)}
 }
 async function logout(){if(!confirm("تسجيل الخروج من لوحة الإدارة؟"))return;await fetch("/api/admin/logout",{method:"POST"});location.href="/admin/login"}
 function exportCsv(rows:Row[],filename:string){
  if(!rows.length){setMsg("لا توجد سجلات لتصديرها.");return}
  const keys=Object.keys(rows[0]);const csv=[keys.join(","),...rows.map(r=>keys.map(k=>'"'+String(r[k]??"").replace(/"/g,'""')+'"').join(","))].join("\\r\\n");
  const blob=new Blob(["\\uFEFF"+csv],{type:"text/csv;charset=utf-8"}),url=URL.createObjectURL(blob),a=document.createElement("a");a.href=url;a.download=filename;a.click();URL.revokeObjectURL(url);
 }
 const rowsForTab=useMemo(()=>{
  const src:Row[]=tab==="alerts"?(data.alerts||[]):tab==="history"?(data.history||[]):(data.messages||[]);
  const q=search.trim().toLowerCase();
  return src.filter((r:Row)=>{
   const hay=[r.egg_name,r.pet_name,r.divine_name,r.location,r.rarity,r.display_name,r.message_text,r.income].join(" ").toLowerCase();
   return (!q||hay.includes(q))&&(rarity==="all"||r.rarity===rarity);
  });
 },[tab,data,search,rarity]);
 const pageCount=Math.max(1,Math.ceil(rowsForTab.length/PAGE)),visible=rowsForTab.slice(page*PAGE,(page+1)*PAGE);
 const allVisibleSelected=visible.length>0&&visible.every((r:Row)=>selected.includes(r.id));
 const toggleVisible=()=>setSelected(allVisibleSelected?selected.filter(id=>!visible.some((r:Row)=>r.id===id)):[...new Set([...selected,...visible.map((r:Row)=>r.id)])]);
 const nav=[["home","نظرة عامة"],["alerts","سجل التنبيهات"],["history","أرشيف Divine"],["visitors","سجل الزوار"],["logs","سجلات النظام"],["activity","سجل عمليات الإدارة"],["cleanup","تنظيف يدوي"],["settings","إعدادات الموقع"],["security","الأمان وكلمة المرور"]];
 const sectionTitle=nav.find(x=>x[0]===tab)?.[1]||"الإدارة";
 const renderToolbar=(type:string,rows:Row[])=><div className="panel" style={{display:"flex",gap:10,flexWrap:"wrap",alignItems:"center",marginBottom:14}}>
  <input value={search} onChange={e=>setSearch(e.target.value)} placeholder="ابحث بالاسم أو المنطقة أو النص..." style={{flex:"1 1 230px",minWidth:180}}/>
  {(type==="alert"||type==="history")&&<select value={rarity} onChange={e=>setRarity(e.target.value)}><option value="all">كل الندرات</option><option value="Divine">Divine</option><option value="Eternal">Eternal</option><option value="Secret">Secret</option></select>}
  <button className="btn" disabled={!rows.length} onClick={()=>exportCsv(rows,"eggslob-"+type+".csv")}>تصدير CSV</button>
  <button className="btn" disabled={!selected.length||busy} onClick={()=>requestDelete(type,selected)}>حذف المحدد ({selected.length})</button>
  <button className="btn" onClick={()=>{setSearch("");setRarity("all");setSelected([])}}>مسح الفلاتر</button>
 </div>;
 return <main className="shell">
  <header className="top"><div className="brand"><div className="logo">🥚</div><div><b>EGGSLOB CONTROL</b><div className="muted">لوحة إدارة المالك</div></div></div><div style={{display:"flex",gap:8,flexWrap:"wrap"}}><a className="btn" href="/">عرض الموقع</a><button className="btn" onClick={logout}>تسجيل الخروج</button></div></header>
  <h1>مركز التحكم الإداري</h1><p className="muted">إدارة سجلات الموقع ومراجعة نشاطه من مكان واحد.</p>
  <nav style={{display:"flex",gap:8,flexWrap:"wrap",margin:"18px 0"}}>{nav.map(([id,label])=><button key={id} className="btn" aria-pressed={tab===id} style={tab===id?{borderColor:"var(--gold)",background:"rgba(201,164,91,.16)"}:{}} onClick={()=>setTab(id)}>{label}</button>)}</nav>
  {error&&<div className="panel" role="alert" style={{borderColor:"#b44"}}>{error}</div>}{msg&&<p role="status" className="muted">{msg}</p>}
  {tab==="home"&&<>
   <section className="stats"><div className="stat"><span>كل التنبيهات</span><strong>{data.counts?.alerts??0}</strong></div><div className="stat"><span>تنبيهات اليوم</span><strong>{data.counts?.today??0}</strong></div><div className="stat"><span>أرشيف Divine</span><strong>{data.divine?.total??0}</strong></div><div className="stat"><span>رسائل الزوار</span><strong>{data.visitors?.total??data.messages?.length??0}</strong></div></section>
   <section className="panel"><h2>حالة الاتصال</h2><p><b>{data.heartbeat?.status||"بانتظار الاتصال"}</b></p><p className="muted">آخر نبضة: {stamp(data.heartbeat?.last_seen_at)}</p><p className="muted">آخر فحص للمصدر: {stamp(data.heartbeat?.last_source_poll_at)}</p><p className="muted">آخر تنبيه: {stamp(data.heartbeat?.last_alert_at)}</p><p className="muted">آخر ظهور Divine: {stamp(data.divine?.latest)}</p></section>
   <section className="panel" style={{marginTop:16}}><h2>آخر عمليات الإدارة</h2>{(data.audit||[]).slice(0,8).map((x:Row)=><p key={x.id}>{x.action==="delete"?"حذف":x.action==="update"?"تعديل":x.action} · {x.entity_type} · {stamp(x.created_at)}</p>)}{!(data.audit||[]).length&&<p className="muted">لا توجد عمليات مسجلة بعد.</p>}</section>
  </>}
  {tab==="alerts"&&<><h2>{sectionTitle} · {(data.alerts||[]).length}</h2>{renderToolbar("alert",rowsForTab)}<section className="panel"><label style={{display:"flex",gap:10,alignItems:"center",paddingBottom:10}}><input type="checkbox" checked={allVisibleSelected} onChange={toggleVisible}/> تحديد كل النتائج في هذه الصفحة</label>{visible.map((x:Row)=><article className="visitor-message" key={x.id} style={{marginTop:10,display:"flex",gap:10,alignItems:"center",flexWrap:"wrap"}}><input type="checkbox" checked={selected.includes(x.id)} onChange={e=>setSelected(s=>e.target.checked?[...s,x.id]:s.filter(id=>id!==x.id))}/><div className="visitor-message-body" style={{flex:1,minWidth:180}}><b>{x.egg_name||"تنبيه"} · {x.pet_name||"غير محدد"}</b><p>{x.alert_type} · {x.rarity} · {x.location||"غير محدد"} · {x.income||"الدخل غير متوفر"}</p><small>{stamp(x.spawn_at||x.created_at)} · #{x.id}</small></div>{x.game_url&&<a className="btn" href={x.game_url} target="_blank" rel="noreferrer">رابط اللعبة</a>}<button className="btn" disabled={busy} onClick={()=>edit("alert",x)}>تعديل</button><button className="btn" disabled={busy} onClick={()=>requestDelete("alert",[x.id])}>حذف</button></article>)}{!visible.length&&<p className="muted">لا توجد نتائج مطابقة.</p>}</section><Pager page={page} pages={pageCount} setPage={setPage}/></>}
  {tab==="history"&&<><h2>{sectionTitle} · {(data.history||[]).length}</h2>{renderToolbar("history",rowsForTab)}<section className="panel"><label style={{display:"flex",gap:10,alignItems:"center",paddingBottom:10}}><input type="checkbox" checked={allVisibleSelected} onChange={toggleVisible}/> تحديد كل النتائج في هذه الصفحة</label>{visible.map((x:Row)=><article className="visitor-message" key={x.id} style={{marginTop:10,display:"flex",gap:10,alignItems:"center",flexWrap:"wrap"}}><input type="checkbox" checked={selected.includes(x.id)} onChange={e=>setSelected(s=>e.target.checked?[...s,x.id]:s.filter(id=>id!==x.id))}/><div className="visitor-message-body" style={{flex:1,minWidth:180}}><b>{x.divine_name}</b><p>{x.rarity} · {x.location||"غير محدد"} · {x.source_name||""}</p><small>{stamp(x.spawn_at||x.observed_at)} · #{x.id}</small></div><button className="btn" disabled={busy} onClick={()=>edit("history",x)}>تعديل</button><button className="btn" disabled={busy} onClick={()=>requestDelete("history",[x.id])}>حذف</button></article>)}{!visible.length&&<p className="muted">لا توجد نتائج مطابقة.</p>}</section><Pager page={page} pages={pageCount} setPage={setPage}/></>}
  {tab==="visitors"&&<><h2>{sectionTitle} · {(data.messages||[]).length}</h2>{renderToolbar("visitor",rowsForTab)}<section className="panel"><label style={{display:"flex",gap:10,alignItems:"center",paddingBottom:10}}><input type="checkbox" checked={allVisibleSelected} onChange={toggleVisible}/> تحديد كل الرسائل في هذه الصفحة</label>{visible.map((x:Row)=><article className="visitor-message" key={x.id} style={{marginTop:10,display:"flex",gap:10,alignItems:"center"}}><input type="checkbox" checked={selected.includes(x.id)} onChange={e=>setSelected(s=>e.target.checked?[...s,x.id]:s.filter(id=>id!==x.id))}/><div className="visitor-message-body" style={{flex:1}}><b>{x.display_name}</b><p>{x.message_text}</p><small>{stamp(x.created_at)} · #{x.id}</small></div><button className="btn" disabled={busy} onClick={()=>requestDelete("visitor",[x.id])}>حذف</button></article>)}{!visible.length&&<p className="muted">لا توجد رسائل مطابقة.</p>}</section><Pager page={page} pages={pageCount} setPage={setPage}/></>}
  {tab==="cleanup"&&<section className="panel"><h2>تنظيف يدوي للبيانات التشغيلية</h2><p className="muted">يحذف التنبيهات وأرشيف Divine وسجلات النظام فقط. لا يلمس سجل الزوار أو رسائلهم أو إعدادات الموقع أو نبضة الاتصال أو وجهات الإرسال أو سجل عمليات الإدارة.</p><p className="muted">سيطلب منك تأكيداً كتابياً قبل التنفيذ، وتتم العملية داخل معاملة قاعدة بيانات واحدة حتى لا تبقى عملية تنظيف جزئية.</p><button className="btn" disabled={busy} onClick={runManualCleanup}>{busy?"جارٍ التنفيذ...":"تنفيذ التنظيف اليدوي"}</button>{cleanupResult&&<div style={{marginTop:14}}><b>ملخص آخر عملية تنظيف</b><p>التنبيهات: {cleanupResult.alerts??0}</p><p>أرشيف Divine: {cleanupResult.divineArchive??0}</p><p>سجلات النظام: {cleanupResult.systemLogs??0}</p><p className="muted">سجل الزوار: محفوظ دون حذف.</p></div>}</section>}
  {tab==="logs"&&<section className="panel"><h2>{sectionTitle}</h2><button className="btn" onClick={load}>تحديث السجلات</button>{(data.logs||[]).map((x:Row)=><article key={x.id} style={{padding:"12px 0",borderBottom:"1px solid var(--line)"}}><b>{x.level}</b> · {x.message}<small className="muted" style={{display:"block"}}>{stamp(x.created_at)}</small></article>)}</section>}
  {tab==="activity"&&<section className="panel"><h2>{sectionTitle}</h2><p className="muted">سجل يوثق التعديلات والحذف الذي يتم من لوحة الإدارة.</p>{(data.audit||[]).map((x:Row)=><article key={x.id} style={{padding:"12px 0",borderBottom:"1px solid var(--line)"}}><b>{x.action==="delete"?"حذف":x.action==="update"?"تعديل":x.action}</b> · {x.entity_type} · {Array.isArray(x.entity_ids)?x.entity_ids.join(", "):""}<small className="muted" style={{display:"block"}}>{stamp(x.created_at)}</small></article>)}</section>}
  {tab==="settings"&&<section className="panel"><h2>{sectionTitle}</h2><p className="muted">إعدادات العرض ورسائل الموقع المحفوظة.</p>{[["alertsEnabled","إظهار التنبيهات في إعدادات الموقع"],["livePageEnabled","تفعيل صفحة السجل المباشر"],["storefrontEnabled","تفعيل صفحة شراء الأكواد"]].map(([k,label])=><label key={k} style={{display:"flex",gap:10,padding:"12px 0",alignItems:"center"}}><input type="checkbox" checked={!!settings[k]} onChange={e=>setSettings((s:any)=>({...s,[k]:e.target.checked}))}/>{label}</label>)}<label style={{display:"block",marginTop:12}}>إعلان الصفحة الرئيسية<textarea rows={3} maxLength={500} value={settings.homepageNotice||""} onChange={e=>setSettings((s:any)=>({...s,homepageNotice:e.target.value}))}/></label><label style={{display:"block",marginTop:12}}>رسالة صفحة شراء الأكواد<textarea rows={3} maxLength={500} value={settings.storefrontNotice||""} onChange={e=>setSettings((s:any)=>({...s,storefrontNotice:e.target.value}))}/></label><button className="btn" disabled={busy} onClick={saveSettings}>حفظ الإعدادات</button><p className="muted" style={{fontSize:12}}>آخر تحديث: {stamp(data.settingsUpdatedAt)}</p></section>}
  {tab==="security"&&<section className="panel"><h2>تغيير كلمة مرور الإدارة</h2><p className="muted">غيّر كلمة المرور المؤقتة إلى كلمة قوية لا تستخدمها في مواقع أخرى. الحد الأدنى 10 أحرف.</p><form onSubmit={changePassword} style={{display:"grid",gap:12,maxWidth:460}}><label>كلمة المرور الحالية<input type="password" autoComplete="current-password" value={currentPassword} onChange={e=>setCurrentPassword(e.target.value)} required /></label><label>كلمة المرور الجديدة<input type="password" autoComplete="new-password" minLength={10} value={newPassword} onChange={e=>setNewPassword(e.target.value)} required /></label><button className="btn" disabled={busy}>حفظ كلمة المرور الجديدة</button></form>{passwordMessage&&<p role="status" className="muted">{passwordMessage}</p>}</section>}
  <button className="btn" style={{marginTop:16}} onClick={load} disabled={busy}>تحديث بيانات اللوحة</button><footer className="foot">لوحة خاصة بالمالك · جميع الأوقات بتوقيت السعودية · احفظ بيانات الدخول بسرية</footer>
 </main>;
}
function Pager({page,pages,setPage}:{page:number;pages:number;setPage:(n:number)=>void}){
 return <div style={{display:"flex",justifyContent:"center",alignItems:"center",gap:14,padding:16}}><button className="btn" disabled={page===0} onClick={()=>setPage(Math.max(0,page-1))}>الأحدث</button><span className="muted">صفحة {page+1} من {pages}</span><button className="btn" disabled={page+1>=pages} onClick={()=>setPage(Math.min(pages-1,page+1))}>الأقدم</button></div>;
}
