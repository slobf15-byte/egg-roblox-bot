"use client";
import {useEffect,useMemo,useState} from "react";
import {Activity,Archive,Clock3,Gem,Radio,RefreshCw,History} from "lucide-react";
type A={id:number;alert_type:string;rarity:string;egg_name:string|null;pet_name:string|null;location:string|null;income:string|null;speed:string|null;image_url:string|null;spawn_at:string|null;created_at:string;message_text?:string|null;raw_payload?:{source_text?:string;raw?:{row_text?:string}}|null};
type Dv={id:number;egg_name?:string|null;pet_name:string;location:string|null;spawn_at:string|null;observed_at:string;image_url:string|null;rarity:string;source_name:string;raw_payload?:{source_text?:string;raw?:{row_text?:string}}|null};
type D={alerts:A[];divines:Dv[];totals:{total:number;today:number};heartbeat:{status:string;last_seen_at:string|null}|null};\ntype VisitorMessage={id:number;display_name:string;message_text:string;created_at:string};
const fmt=(v:string|null)=>v?new Intl.DateTimeFormat("ar-SA",{dateStyle:"medium",timeStyle:"medium",timeZone:"Asia/Riyadh"}).format(new Date(v)):"غير مسجل";
function fieldFromText(text:string|undefined|null, labels:string){
 if(!text)return null;
 const match=text.match(new RegExp("(?:^|[\\n\\r])\\s*(?:"+labels+")\\s*[:：-]\\s*([^\\n\\r]+)","im"));
 return match?.[1]?.replace(/[*_‎‏]/g,"").trim()||null;
}
function alertPetName(a:A){return a.pet_name||fieldFromText(a.message_text,"(?:🐾\\s*)?(?:اسم الحيوان|Animal Name|Pet Name|Hatched Pet|Hatched Animal|Pet|Animal|Name)")||fieldFromText(a.raw_payload?.source_text,"(?:Animal Name|Pet Name|Hatched Pet|Hatched Animal|Pet|Animal|Name)")||a.egg_name||"اسم الحيوان غير متوفر";}
function alertLocation(a:A){return a.location||fieldFromText(a.message_text,"(?:📍\\s*)?(?:المنطقة|الموقع|Biome|Location|Region|Area)")||fieldFromText(a.raw_payload?.source_text||a.raw_payload?.raw?.row_text,"(?:Biome|Location|Region|Area)")||"المنطقة غير محددة";}
function divinePetName(a:Dv){return a.pet_name||fieldFromText(a.raw_payload?.source_text||a.raw_payload?.raw?.row_text,"(?:Animal Name|Pet Name|Hatched Pet|Hatched Animal|Pet|Animal|Name)")||"اسم الحيوان غير متوفر";}
function divineLocation(a:Dv){return a.location||fieldFromText(a.raw_payload?.source_text,"(?:Biome|Location|Region|Area)")||"المنطقة غير محددة";}

type CalendarEvent={title:string;start:string;end:string;image:string;kind:"live"|"upcoming"|"past";description:string};
const eventCalendar:CalendarEvent[]=[
 {title:"Krampus Final Showdown",start:"2026-12-25T18:00:00+03:00",end:"2026-12-29T20:00:00+03:00",image:"https://tr.rbxcdn.com/180DAY-aab2509e1ef1ca96b8e148ff4960256e/576/324/Image/Png/NoFilter",kind:"live",description:"المواجهة الأخيرة لإنقاذ الكريسماس"},
 {title:"New Biome is Coming!",start:"2027-01-02T18:00:00+03:00",end:"2027-01-07T18:00:00+03:00",image:"https://tr.rbxcdn.com/180DAY-4ceb7c4d8c988e92ba82dcc5362f3fb8/256/144/Image/Png/NoFilter",kind:"upcoming",description:"عالم جديد داخل كهف مليء بالكريستالات والبيض"},
 {title:"Christmas Admin Abuse #3",start:"2026-12-26T18:00:00+03:00",end:"2026-12-26T19:00:00+03:00",image:"https://tr.rbxcdn.com/180DAY-927e59e5932888f6b19be8aaebab3fa8/256/144/Image/Png/NoFilter",kind:"past",description:"فعالية الهدايا والإدارة الخاصة بعيد الميلاد"},
 {title:"Krampus Is Coming",start:"2026-12-19T18:00:00+03:00",end:"2026-12-21T22:00:00+03:00",image:"https://tr.rbxcdn.com/180DAY-698639d8217d0f02d28896f339766cda/256/144/Image/Png/NoFilter",kind:"past",description:"اقتحام قلعة Krampus وإنقاذ Santa"},
 {title:"Wrath of Krampus",start:"2026-12-12T18:00:00+03:00",end:"2026-12-16T22:00:00+03:00",image:"https://tr.rbxcdn.com/180DAY-05c86dbecad53298b3b57adb958454f2/256/144/Image/Png/NoFilter",kind:"past",description:"افتتاح عالم الكريسماس وظهور Krampus"},
 {title:"A Strange Chill",start:"2026-12-05T18:00:00+03:00",end:"2026-12-10T09:00:00+03:00",image:"https://tr.rbxcdn.com/180DAY-ebdc7bef339b845ae2054d3ccd32839f/256/144/Image/Png/NoFilter",kind:"past",description:"بداية الشتاء وآثار المخلوق الغامض"}
];
const eventArabic:Record<string,{title:string;description:string}> = {
 "krampus final showdown":{title:"المواجهة الأخيرة مع كرامبوس",description:"المواجهة الأخيرة لإنقاذ أجواء الكريسماس."},
 "new biome is coming!":{title:"عالم جديد قادم!",description:"استعد لاستكشاف عالم جديد داخل كهف مليء بالكريستالات والبيض."},
 "christmas admin abuse #3":{title:"فعالية الإدارة الخاصة بعيد الميلاد #3",description:"فعالية خاصة بالهدايا ومفاجآت الإدارة بمناسبة عيد الميلاد."},
 "krampus is coming":{title:"كرامبوس قادم",description:"استعد لاقتحام قلعة كرامبوس وإنقاذ سانتا."},
 "wrath of krampus":{title:"غضب كرامبوس",description:"اكتشف أحداث عالم الكريسماس وظهور كرامبوس."},
 "a strange chill":{title:"برودة غامضة",description:"بداية الشتاء وظهور آثار المخلوق الغامض."}
};
function arabicEventTitle(title:string){return eventArabic[title.trim().toLowerCase()]?.title??"فعالية جديدة في سرقة البيض"}
function arabicEventDescription(title:string,description:string){return eventArabic[title.trim().toLowerCase()]?.description??"تابع تفاصيل الفعالية ومواعيدها داخل لعبة سرقة البيض."}
const dateLabel=(v:string)=>new Intl.DateTimeFormat("ar-SA",{dateStyle:"medium",timeStyle:"short",timeZone:"Asia/Riyadh"}).format(new Date(v));
function durationLabel(ms:number){const total=Math.max(0,Math.floor(ms/1000)),days=Math.floor(total/86400),hours=Math.floor(total%86400/3600),mins=Math.floor(total%3600/60);return days?days+" يوم "+hours+" ساعة":hours?hours+" ساعة "+mins+" دقيقة":mins+" دقيقة"}
function countdown(ms:number){if(ms<=0)return "00:00:00";const t=Math.floor(ms/1000),d=Math.floor(t/86400),h=Math.floor(t%86400/3600),m=Math.floor(t%3600/60),sec=t%60;return (d?d+"ي ":"")+[h,m,sec].map(x=>String(x).padStart(2,"0")).join(":")}
function EventBanner(){
 const [now,setNow]=useState(Date.now()),[active,setActive]=useState(0),[events,setEvents]=useState<CalendarEvent[]>(eventCalendar);
 const touchStart=useState<{x:number;y:number}|null>(null);
 const [gesture,setGesture]=touchStart;
 useEffect(()=>{
  const clock=setInterval(()=>setNow(Date.now()),1000);
  const rotate=setInterval(()=>setActive(i=>(i+1)%Math.max(events.length,1)),6000);
  return()=>{clearInterval(clock);clearInterval(rotate)};
 },[events.length]);
 useEffect(()=>{
  let alive=true;
  const loadEvents=async()=>{try{const r=await fetch("/api/events",{cache:"no-store"});if(!r.ok)return;const payload=await r.json();if(!alive||!Array.isArray(payload.events)||payload.events.length===0)return;
   const liveEvents:CalendarEvent[]=payload.events.map((x:{id:string;title:string;description?:string;start:string;end:string;image?:string})=>{const fallback=eventCalendar.find(item=>item.title.toLowerCase()===x.title.trim().toLowerCase());return {title:x.title,start:x.start,end:x.end,image:x.image||fallback?.image||"",kind:Date.now()<Date.parse(x.start)?"upcoming":Date.now()<Date.parse(x.end)?"live":"past",description:x.description||"فعالية رسمية في Steal An Egg"};});
   setEvents(liveEvents.filter(item=>Date.parse(item.end)>Date.now()));
  }catch{}};
  loadEvents();const poll=setInterval(loadEvents,300000);return()=>{alive=false;clearInterval(poll)};
 },[]);
 const visibleEvents=events.filter(item=>Date.parse(item.end)>now);
 const safeIndex=((active%Math.max(visibleEvents.length,1))+Math.max(visibleEvents.length,1))%Math.max(visibleEvents.length,1);
 const e=visibleEvents[safeIndex]||eventCalendar.find(item=>Date.parse(item.end)>now)||eventCalendar[0],start=Date.parse(e.start),end=Date.parse(e.end),status=now<start?"قادم":"مباشر الآن";
 const remaining=now<start?start-now:end-now;
 const move=(direction:number)=>{if(visibleEvents.length>1)setActive(i=>(i+direction+visibleEvents.length)%visibleEvents.length)};
 const onTouchStart=(event:React.TouchEvent<HTMLElement>)=>setGesture({x:event.touches[0].clientX,y:event.touches[0].clientY});
 const onTouchEnd=(event:React.TouchEvent<HTMLElement>)=>{if(!gesture)return;const dx=event.changedTouches[0].clientX-gesture.x,dy=event.changedTouches[0].clientY-gesture.y;if(Math.abs(dx)>45&&Math.abs(dx)>Math.abs(dy)*1.2)move(dx<0?1:-1);setGesture(null)};
 return <section className="hero" onTouchStart={onTouchStart} onTouchEnd={onTouchEnd} onMouseDown={event=>setGesture({x:event.clientX,y:event.clientY})} onMouseUp={event=>{if(gesture){const dx=event.clientX-gesture.x;if(Math.abs(dx)>55)move(dx<0?1:-1);setGesture(null)}}} style={{position:"relative",overflow:"hidden",minHeight:190,padding:0,display:"flex",alignItems:"stretch",borderRadius:22,touchAction:"pan-y",userSelect:"none",cursor:"grab"}}>
  {e.image&&<img src={e.image} alt="" aria-hidden="true" onError={event=>{event.currentTarget.style.display="none"}} style={{position:"absolute",inset:0,width:"100%",height:"100%",objectFit:"cover",objectPosition:"center"}}/>}
  <div style={{position:"absolute",inset:0,background:"linear-gradient(90deg,rgba(8,10,18,.98) 0%,rgba(8,10,18,.88) 45%,rgba(8,10,18,.30) 100%)"}}/>
  <div style={{position:"relative",zIndex:1,padding:"22px 24px",width:"100%",display:"flex",flexDirection:"column",justifyContent:"center",gap:7,pointerEvents:"none"}}>
   <div style={{display:"flex",alignItems:"center",gap:8,flexWrap:"wrap"}}><span className="eyebrow">STEAL AN EGG · EVENT TRACKER</span><span style={{fontSize:11,padding:"4px 9px",borderRadius:20,background:status==="مباشر الآن"?"rgba(40,190,120,.2)":status==="قادم"?"rgba(80,150,255,.2)":"rgba(255,255,255,.13)",border:"1px solid rgba(255,255,255,.2)"}}>{status}</span></div>
   <h1 style={{fontSize:25,margin:"2px 0"}}>{arabicEventTitle(e.title)}</h1>
   <p style={{margin:0,maxWidth:520,fontSize:13,color:"rgba(255,255,255,.82)"}}>{arabicEventDescription(e.title,e.description)}</p>
   <div style={{display:"flex",gap:14,flexWrap:"wrap",fontSize:11,color:"rgba(255,255,255,.82)"}}><span>البداية: {dateLabel(e.start)}</span><span>{status==="مباشر الآن"?"ينتهي: ":"يبدأ: "}{dateLabel(e.end)}</span>{<span>{now<start?"يبدأ بعد: ":"المتبقي: "}{countdown(remaining)}</span>}</div>
   <div style={{fontSize:11,color:"rgba(255,255,255,.65)",marginTop:3}}>اسحب للتقليب · يتغير تلقائياً كل 6 ثوانٍ · {safeIndex+1}/{visibleEvents.length}</div>
  </div>
 </section>
}

export default function Home(){
 const [d,S]=useState<D|null>(null),[f,F]=useState("الكل"),[loading,L]=useState(true),[archiveTab,T]=useState<"old"|"divine">("old"),[archivePage,AP]=useState(0);\n const [visitorMessages, setVisitorMessages]=useState<VisitorMessage[]>([]),[visitorName,setVisitorName]=useState(""),[visitorText,setVisitorText]=useState(""),[visitorBusy,setVisitorBusy]=useState(false),[visitorNotice,setVisitorNotice]=useState("");\n async function loadVisitorMessages(){try{const r=await fetch("/api/visitor-messages",{cache:"no-store"});if(r.ok){const data=await r.json();setVisitorMessages(Array.isArray(data.messages)?data.messages:[])}}catch{}}\n async function sendVisitorMessage(event:React.FormEvent<HTMLFormElement>){event.preventDefault();setVisitorBusy(true);setVisitorNotice("");try{const r=await fetch("/api/visitor-messages",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({name:visitorName,message:visitorText})});const data=await r.json();if(!r.ok){setVisitorNotice(data.error||"تعذر إرسال الرسالة.");return}setVisitorName("");setVisitorText("");setVisitorNotice("تم نشر رسالتك بنجاح.");await loadVisitorMessages()}catch{setVisitorNotice("تعذر الاتصال بالخادم، حاول مجدداً.")}finally{setVisitorBusy(false)}}
 async function load(){try{const r=await fetch("/api/alerts",{cache:"no-store"});if(r.ok)S(await r.json())}finally{L(false)}}
 useEffect(()=>{load();const t=setInterval(load,15000);return()=>clearInterval(t)},[]);\n useEffect(()=>{loadVisitorMessages();const t=setInterval(loadVisitorMessages,20000);return()=>clearInterval(t)},[]);
 const list=useMemo(()=>f==="الكل"?(d?.alerts??[]):(d?.alerts??[]).filter(x=>x.rarity.toLowerCase().includes(f.toLowerCase())),[d,f]);
 const last=d?.alerts?.[0];
 const archiveRows=archiveTab==="old"?(d?.alerts??[]):(d?.divines??[]);
 const archivePageSize=6;
 const archivePageCount=Math.max(1,Math.ceil(archiveRows.length/archivePageSize));
 const visibleOldRows=(d?.alerts??[]).slice(archivePage*archivePageSize,(archivePage+1)*archivePageSize);
 const visibleDivineRows=(d?.divines??[]).slice(archivePage*archivePageSize,(archivePage+1)*archivePageSize);
 return <main className="shell">
 <header className="top"><div className="brand"><div className="logo" aria-hidden="true"><span>بيض</span></div><div><b style={{fontSize:18}}>تنبيهات ماب البيض العربي</b></div></div><div className="pill"><Radio size={13} style={{display:"inline",marginLeft:6}}/>{d?.heartbeat?.status==="online"?"البوت متصل":"بانتظار اتصال البوت"}</div></header>
 <section aria-label="حسابات مطورة الموقع" style={{marginTop:-18,marginBottom:22,padding:"16px 18px",border:"1px solid rgba(201,164,91,.34)",borderRadius:18,background:"linear-gradient(120deg,rgba(8,22,15,.98),rgba(18,54,37,.96))",display:"flex",alignItems:"center",justifyContent:"space-between",gap:16,flexWrap:"wrap"}}><div><div style={{fontWeight:700,fontSize:16}}>مطور الموقع عبدالله الحربي</div><div className="muted" style={{fontSize:12,marginTop:4}}>حساباتي</div></div><nav aria-label="حسابات التواصل" style={{display:"flex",alignItems:"center",gap:9,flexWrap:"wrap"}}><a href="https://www.tiktok.com/@slob00" target="_blank" rel="noopener noreferrer" style={{display:"inline-flex",alignItems:"center",gap:7,padding:"9px 13px",border:"1px solid var(--line)",borderRadius:12,background:"rgba(255,255,255,.04)",fontSize:13}}><img className="social-icon" src="https://cdn.simpleicons.org/tiktok/ffffff" alt="" aria-hidden="true"/>TikTok</a><a href="https://t.me/s_lob" target="_blank" rel="noopener noreferrer" style={{display:"inline-flex",alignItems:"center",gap:7,padding:"9px 13px",border:"1px solid var(--line)",borderRadius:12,background:"rgba(255,255,255,.04)",fontSize:13}}><img className="social-icon" src="https://cdn.simpleicons.org/telegram/26A5E4" alt="" aria-hidden="true"/>Telegram</a><a href="https://discord.gg/fPkfHqha" target="_blank" rel="noopener noreferrer" style={{display:"inline-flex",alignItems:"center",gap:7,padding:"9px 13px",border:"1px solid var(--line)",borderRadius:12,background:"rgba(255,255,255,.04)",fontSize:13}}><img className="social-icon" src="https://cdn.simpleicons.org/discord/5865F2" alt="" aria-hidden="true"/>Discord</a></nav></section>
 <EventBanner/>
 <section className="stats"><div className="stat"><span><Activity size={14} style={{display:"inline",marginLeft:5}}/>تنبيهات اليوم</span><strong>{d?.totals?.today??"—"}</strong></div><div className="stat"><span><Archive size={14} style={{display:"inline",marginLeft:5}}/>إجمالي سجل الرصد</span><strong>{d?.totals?.total??"—"}</strong></div><div className="stat"><span><Gem size={14} style={{display:"inline",marginLeft:5}}/>الديفاينات المحفوظة</span><strong>{d?.divines?.length??"—"}</strong></div></section>
 <div className="section-head"><h2><Radio size={19} style={{display:"inline",color:"var(--gold)",marginLeft:8}}/>آخر التنبيهات</h2><button className="btn" onClick={load}><RefreshCw size={15} style={{display:"inline",marginLeft:6}}/>تحديث</button></div>
 <div className="alerts alert-feed" style={{marginTop:14,maxHeight:520,overflowY:"auto",overflowX:"hidden",overscrollBehavior:"contain",touchAction:"pan-y",border:"1px solid var(--line, rgba(255,255,255,.12))",borderRadius:16,padding:12}}>
  <div className="filters rarity-filters" style={{position:"sticky",top:-12,zIndex:2,margin:"-12px -12px 14px",padding:"12px",background:"var(--panel, #151722)",borderBottom:"1px solid var(--line, rgba(255,255,255,.12))"}}>{["الكل","Divine","Eternal","Secret"].map(x=><button key={x} className={f===x?"active":""} onClick={()=>F(x)}>{x}</button>)}</div>
  {loading?<div className="empty">جارٍ تحميل التنبيهات...</div>:list.length===0?<div className="empty">لا توجد تنبيهات محفوظة حتى الآن.<br/><small>ستظهر تلقائياً بعد استقبال البيانات من البوت.</small></div>:list.map(a=><article className="alert" key={a.id}><div className="egg-icon">{a.image_url?<img src={a.image_url} alt="" style={{width:44,height:44,objectFit:"contain"}}/>:"🥚"}</div><div><h3>{a.alert_type==="event"?"📢 حدث جديد":a.rarity==="Divine"?"💎 ظهور بيضة Divine":a.rarity==="Eternal"?"✨ ظهور بيضة Eternal":a.rarity==="Secret"?"🔮 ظهور بيضة Secret":"🥚 ظهور "+a.rarity}</h3><div style={{marginBottom:7}}>{alertPetName(a)}</div><div className="meta"><span>📍 {alertLocation(a)}</span><span>🕒 {fmt(a.spawn_at??a.created_at)}</span>{a.income&&<span>💰 {a.income}</span>}{a.speed&&<span>⚡ {a.speed}</span>}</div></div><span className="rarity">{a.rarity}</span></article>)}
 </div>
 <section className="panel" style={{marginTop:24}}>
 <div className="section-head"><h2><History size={19} style={{display:"inline",marginLeft:8,color:"var(--gold)"}}/>السجلات المحفوظة</h2><span className="muted" style={{fontSize:12}}>تُحدّث تلقائياً كل 15 ثانية</span></div>
 <div className="filters" style={{marginTop:12}}><button className={archiveTab==="old"?"active":""} onClick={()=>{T("old");AP(0)}}>سجل الرصد السابق ({d?.alerts?.length??0})</button><button className={archiveTab==="divine"?"active":""} onClick={()=>{T("divine");AP(0)}}>سجل الديفاينات المحفوظة ({d?.divines?.length??0})</button></div>
 <div className="archive-window" style={{marginTop:14,border:"1px solid var(--line, rgba(255,255,255,.12))",borderRadius:16,overflow:"hidden",background:"rgba(0,0,0,.12)"}}>
  <div className="alerts alert-feed" style={{maxHeight:440,overflowY:"auto",overflowX:"hidden",touchAction:"pan-y",padding:12,marginTop:0}}>
   {archiveTab==="old" ? ((d?.alerts??[]).length===0 ? <div className="empty">لا توجد سجلات رصد قديمة في قاعدة بيانات الموقع حالياً.</div> : visibleOldRows.map(a=><article className="alert" key={"old-"+a.id}><div className="egg-icon">{a.image_url?<img src={a.image_url} alt="" style={{width:40,height:40,objectFit:"contain"}}/>:"🥚"}</div><div><h3>{a.alert_type==="event"?"📢 حدث":a.rarity==="Divine"?"💎 Divine":a.rarity} · {alertPetName(a)}</h3><div className="meta"><span>📍 {alertLocation(a)}</span><span>🕒 {fmt(a.spawn_at??a.created_at)}</span></div></div></article>)) : ((d?.divines??[]).length===0 ? <div className="empty">لا توجد سجلات Divine محفوظة في قاعدة بيانات الموقع حالياً. ستظهر هنا عند وصولها من المتتبع أو من تنبيهات البوت.</div> : visibleDivineRows.map(a=><article className="alert" key={"divine-"+a.id}><div className="egg-icon">{a.image_url?<img src={a.image_url} alt="" style={{width:44,height:44,objectFit:"contain"}}/>:"💎"}</div><div><h3>💎 ظهور Divine محفوظ</h3><div style={{marginBottom:7}}>{divinePetName(a)}</div><div className="meta"><span>📍 {divineLocation(a)}</span><span>🕒 وقت الظهور: {fmt(a.spawn_at)}</span><span>🛰️ وقت الرصد: {fmt(a.observed_at)}</span></div><div className="muted" style={{fontSize:11,marginTop:5}}>المصدر: {a.source_name}</div></div><span className="rarity">Divine</span></article>))}
  </div>
  <div style={{display:"flex",alignItems:"center",justifyContent:"space-between",gap:10,padding:"12px 14px",borderTop:"1px solid var(--line, rgba(255,255,255,.12))"}}>
   <button className="btn" disabled={archivePage===0} onClick={()=>AP(p=>Math.max(0,p-1))}>← السجلات الأحدث</button>
   <span className="muted" style={{fontSize:12}}>صفحة {archivePage+1} من {archivePageCount} · {archiveRows.length} سجل</span>
   <button className="btn" disabled={archivePage+1>=archivePageCount} onClick={()=>AP(p=>Math.min(archivePageCount-1,p+1))}>السجلات الأقدم →</button>
  </div>
 </div>
 <p className="muted" style={{fontSize:12,marginTop:12}}>الأرشيف للعرض والتحليل فقط، ولا يعيد إرسال تنبيهات Telegram.</p>
 </section>
 <section className="panel" style={{marginTop:18,display:"flex",justifyContent:"space-between",alignItems:"center",gap:12,flexWrap:"wrap"}}><div><b>حالة الاتصال</b><div className="muted" style={{fontSize:13,marginTop:5}}>آخر اتصال: {fmt(d?.heartbeat?.last_seen_at??null)}</div></div><span className="muted" style={{fontSize:12}}>توقيت السعودية</span></section>
\n <section className="panel visitor-panel" style={{marginTop:24}} aria-labelledby="visitor-title">\n  <div className="section-head" style={{marginTop:0}}><h2 id="visitor-title">✦ مجلس الزوار</h2><span className="muted" style={{fontSize:12}}>مساحة ودّية للاعبين</span></div>\n  <p className="muted" style={{fontSize:13,marginTop:-4}}>اكتب اسمك ورسالتك وشارك تحيتك مع زوار الموقع. تظهر الرسائل بعد اجتياز الفلترة تلقائياً.</p>\n  <form onSubmit={sendVisitorMessage} className="visitor-form">\n   <label htmlFor="visitor-name">اسم العرض</label><input id="visitor-name" value={visitorName} onChange={event=>setVisitorName(event.target.value)} maxLength={24} minLength={2} required placeholder="اكتب اسمك (2–24 حرفاً)"/>\n   <label htmlFor="visitor-message">رسالتك</label><textarea id="visitor-message" value={visitorText} onChange={event=>setVisitorText(event.target.value)} maxLength={280} minLength={3} required rows={3} placeholder="اكتب رسالة لطيفة للمجتمع..."/>\n   <div className="visitor-form-footer"><span className="muted" style={{fontSize:11}}>{visitorText.length}/280 حرفاً · 5 رسائل كحد يومي</span><button className="btn" type="submit" disabled={visitorBusy}>{visitorBusy?"جارٍ الإرسال...":"نشر الرسالة"}</button></div>\n   {visitorNotice&&<p role="status" className="visitor-notice">{visitorNotice}</p>}\n  </form>\n  <p className="muted" style={{fontSize:11,marginBottom:14}}>يُمنع الإساءة والمحتوى السياسي والروابط والإعلانات. لا تشارك معلوماتك الشخصية. للإدارة حق حذف الرسائل المخالفة.</p>\n  <div className="visitor-messages" aria-live="polite">{visitorMessages.length===0?<div className="empty">كن أول من يترك رسالة في المجلس ✨</div>:visitorMessages.map(message=><article className="visitor-message" key={message.id}><div className="visitor-avatar" aria-hidden="true">✦</div><div className="visitor-message-body"><div className="visitor-message-head"><b>{message.display_name}</b><time>{fmt(message.created_at)}</time></div><p>{message.message_text}</p></div></article>)}</div>\n </section>\n <footer className="foot">EGGSLOB · المصدر: عبدالله الحربي · جميع الأوقات بتوقيت السعودية</footer></main>
}