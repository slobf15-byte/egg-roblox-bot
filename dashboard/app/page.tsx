"use client";
import {useEffect,useMemo,useState} from "react";
import {Activity,Archive,Clock3,Gem,Radio,RefreshCw,MessageSquareText,Users,Send} from "lucide-react";
type A={id:number;alert_type:string;rarity:string;egg_name:string|null;pet_name:string|null;location:string|null;income:string|null;speed:string|null;egg_size?:string|null;image_url:string|null;pet_image?:string|null;egg_image?:string|null;spawn_at:string|null;created_at:string;message_text?:string|null;raw_payload?:{source_text?:string;raw?:{row_text?:string}}|null};
type Dv={id:number;egg_name?:string|null;pet_name:string;location:string|null;spawn_at:string|null;observed_at:string;image_url:string|null;rarity:string;source_name:string;raw_payload?:{source_text?:string;raw?:{row_text?:string}}|null};
type D={alerts:A[];divines:Dv[];totals:{total:number;today:number;divines:number};heartbeat:{status:string;last_seen_at:string|null}|null};
const fmt=(v:string|null)=>v?new Intl.DateTimeFormat("ar-SA",{dateStyle:"medium",timeStyle:"medium",timeZone:"Asia/Riyadh"}).format(new Date(v)):"غير مسجل";
function fieldFromText(text:string|undefined|null, labels:string){
 if(!text)return null;
 const match=text.match(new RegExp("(?:^|[\\n\\r]|(?<=\\s))\\s*(?:"+labels+")\\s*[:：-]\\s*([^\\n\\r|,;]+)","im"));
 return match?.[1]?.replace(/[*_‎‏]/g,"").trim()||null;
}
function alertPetName(a:A){return a.pet_name||fieldFromText(a.message_text,"(?:🐾\\s*)?(?:اسم الحيوان|Animal Name|Pet Name|Hatched Pet|Hatched Animal|Pet|Animal|Name)")||fieldFromText(a.raw_payload?.source_text,"(?:Animal Name|Pet Name|Hatched Pet|Hatched Animal|Pet|Animal|Name)")||"اسم الحيوان غير متوفر";}
function alertRarityLabel(value:string){return ({Divine:"ديفاين",Eternal:"إترنال",Secret:"سيكريت",Rare:"نادرة"} as Record<string,string>)[value]||value;}
function alertRegionSpeed(a:A){
 const known=a.speed||null;if(known)return known;
 const biome=(a.location||"").toLowerCase();
 const speeds:[string,string][]=[["forest","0"],["lake","900"],["desert","10K"],["jungle","40K"],["snow","170K"],["volcano","700K"],["abyss ocean","2.5M"],["prehistoric","18M"],["stormlands","150M"],["cosmic","700M"],["cherry blossom","2.5B"],["titan temple","7B"],["angels & demons","20B"],["enchanted forest","50B"],["alien planet","150B"],["tundra","300B"]];
 const found=speeds.find(([name])=>biome.includes(name));return found?found[1]:"غير متوفرة";
}
function alertLocation(a:A){return a.location||fieldFromText(a.message_text,"(?:📍\\s*)?(?:المنطقة|الموقع|Biome|Location|Region|Area)")||fieldFromText(a.raw_payload?.source_text||a.raw_payload?.raw?.row_text,"(?:Biome|Location|Region|Area)")||"المنطقة غير محددة";}
function normalizedTelegramAlert(a:A){
 const lines=(a.message_text||"").split(/\r?\n/);
 const parsedLocation=fieldFromText(a.message_text,"(?:📍\s*)?(?:المنطقة|الموقع|Biome|Location|Region|Area)");
 const storedLocation=a.location&&!/^(?:غير متوفر(?:ة)?|غير محدد(?:ة)?|unknown|n\/a)$/i.test(a.location.trim())?a.location:null;
 const location=parsedLocation||storedLocation||alertLocation({...a,location:null});
 const speed=alertRegionSpeed({...a,location,speed:null});
 let speedDone=false,sourceDone=false;
 const out=lines.map(line=>{
  if(/(?:السرعة المطلوبة للمنطقة|سرعة المنطقة|required speed|region speed|speed required)/i.test(line)){
   speedDone=true;
   return line.replace(/((?:السرعة المطلوبة للمنطقة|سرعة المنطقة|required speed|region speed|speed required)\s*[:：-]\s*).*/i,"$1"+speed);
  }
  if(/(?:مصدر البلاغ|المصدر|source|server)/i.test(line)){
   sourceDone=true;
   return "مصدر البلاغ: بوت عبدالله الحربي";
  }
  return line;
 });
 if(!speedDone && location!=="المنطقة غير محددة" && speed!=="غير متوفرة") out.push("⚡ السرعة المطلوبة للمنطقة: "+speed);
 if(!sourceDone) out.push("مصدر البلاغ: بوت عبدالله الحربي");
 return out.join("\n");
}
function renderTelegramMessage(message:string){
 const pattern=/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)|(https?:\/\/[^\s]+)/g;
 const nodes:React.ReactNode[]=[];
 let cursor=0,index=0,match:RegExpExecArray|null;
 while((match=pattern.exec(message))!==null){
  const url=match[2]||match[3],label=match[1]||url;
  const preceding=message.slice(Math.max(0,match.index-100),match.index);
  const isGameJoin=/(?:roblox\.com|rbx\.gg|privateServerLinkCode)/i.test(url)||/(?:اضغط\s*هنا|الدخول\s*المباشر|join\s*game)/i.test(preceding);
  if(match.index>cursor){
   let plain=message.slice(cursor,match.index);
   if(isGameJoin) plain=plain.replace(/(?:🎮\s*)?(?:اضغط\s*هنا(?:\s*للدخول)?|الدخول\s*المباشر|join\s*game)\s*[:：-]?\s*$/i,"");
   if(plain)nodes.push(plain);
  }
  nodes.push(isGameJoin?<a key={index++} href={url} target="_blank" rel="noopener noreferrer" aria-label="الدخول المباشر إلى اللعبة" title="الدخول المباشر إلى اللعبة" style={{display:"inline-flex",alignItems:"center",justifyContent:"center",verticalAlign:"middle",margin:"0 5px",width:34,height:34,borderRadius:10,background:"#16a34a",color:"#fff",textDecoration:"none",boxShadow:"0 2px 8px rgba(22,163,74,.3)"}}><svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M14 3h7v7"/><path d="M10 14 21 3"/><path d="M19 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h6"/></svg></a>:<a key={index++} href={url} target="_blank" rel="noopener noreferrer" style={{color:"#8ceadd",textDecoration:"underline",overflowWrap:"anywhere"}}>{label}</a>);
  cursor=pattern.lastIndex;
 }
 if(cursor<message.length)nodes.push(message.slice(cursor));
 return nodes;
}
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
 const [d,S]=useState<D|null>(null),[f,F]=useState("الكل"),[loading,L]=useState(true),[alertPage,AP]=useState(0);
 const [visitorMessages,setVisitorMessages]=useState<{id:number;display_name:string;message_text:string;created_at:string}[]>([]);
 const [visitorIndex,setVisitorIndex]=useState(0);
 const [visitorName,setVisitorName]=useState(""),[visitorText,setVisitorText]=useState(""),[visitorBusy,setVisitorBusy]=useState(false),[visitorNotice,setVisitorNotice]=useState("");
 async function sendVisitorMessage(event:React.FormEvent<HTMLFormElement>){event.preventDefault();setVisitorBusy(true);setVisitorNotice("");try{const r=await fetch("/api/visitor-messages",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({name:visitorName,message:visitorText})});const data=await r.json();if(!r.ok){setVisitorNotice(data.error||"تعذر إرسال الرسالة.");return}setVisitorName("");setVisitorText("");setVisitorNotice("تم نشر رسالتك بنجاح.");loadVisitorMessages()}catch{setVisitorNotice("تعذر الاتصال بالخادم، حاول مجدداً.")}finally{setVisitorBusy(false)}}
 async function load(){try{const r=await fetch("/api/alerts",{cache:"no-store"});if(!r.ok)throw new Error("database unavailable");S(await r.json())}catch{S(null)}finally{L(false)}}
 useEffect(()=>{load();loadVisitorMessages();const t=setInterval(()=>{load();loadVisitorMessages()},60000);return()=>clearInterval(t)},[]);
 useEffect(()=>{setVisitorIndex(0);if(visitorMessages.length<2)return;const timer=setInterval(()=>setVisitorIndex(index=>(index+1)%visitorMessages.length),5500);return()=>clearInterval(timer)},[visitorMessages.length]);
 const list=useMemo(()=>f==="الكل"?(d?.alerts??[]):(d?.alerts??[]).filter(x=>x.rarity.toLowerCase().includes(f.toLowerCase())),[d,f]);
 const alertPageSize=6;
 const alertPageCount=Math.max(1,Math.ceil(list.length/alertPageSize));
 const visibleAlerts=list.slice(alertPage*alertPageSize,(alertPage+1)*alertPageSize);
 async function loadVisitorMessages(){try{const r=await fetch("/api/visitor-messages",{cache:"no-store"});if(r.ok){const data=await r.json();setVisitorMessages(Array.isArray(data.messages)?data.messages:[])}}catch{}}
 return <main className="shell">
 <header className="top"><div className="brand"><div><b style={{fontSize:18}}>تنبيهات ماب البيض العربي</b></div></div></header>

 <EventBanner/>
 <div className="home-feature-links"><a className="telegram-home-cta" href="https://t.me/s_lobegg" target="_blank" rel="noopener noreferrer" aria-label="انضم إلى قناة الرصد والتنبيهات على تيليجرام" style={{display:"flex",alignItems:"center",gap:12,margin:"14px 0 18px",padding:"10px 14px",border:"1px solid rgba(49,212,194,.38)",borderRadius:12,background:"linear-gradient(110deg,#14243a,#17394b 65%,#123b43)",boxShadow:"0 8px 20px rgba(0,0,0,.2)",position:"relative",overflow:"hidden",transition:"transform .2s,border-color .2s"}} onMouseEnter={event=>{event.currentTarget.style.transform="translateY(-3px)";event.currentTarget.style.borderColor="var(--gold)"}} onMouseLeave={event=>{event.currentTarget.style.transform="none";event.currentTarget.style.borderColor="rgba(49,212,194,.48)"}}>
  <img src="https://cdn.simpleicons.org/telegram/26A5E4" alt="صورة قناة الرصد والتنبيهات" onError={event=>{event.currentTarget.style.display="none"}} style={{width:46,height:46,flex:"0 0 46px",borderRadius:12,objectFit:"cover",border:"2px solid rgba(230,169,78,.7)",background:"#0c1728",boxShadow:"0 0 22px rgba(49,212,194,.18)"}}/>
  <div style={{flex:1,minWidth:0}}>
   <div style={{fontSize:11,color:"#8ceadd",fontWeight:700,marginBottom:5}}>TELEGRAM · EGGSLOB</div>
   <div style={{fontSize:15,fontWeight:800,color:"#ffe0a7",marginBottom:4}}>قناة الرصد والتنبيهات</div>
   <div style={{fontSize:12,color:"#c4d5df",lineHeight:1.8}}>تابع ظهور الحيوانات والبيض النادرة أولاً بأول</div>
   <div style={{display:"inline-flex",alignItems:"center",gap:7,marginTop:7,padding:"6px 10px",borderRadius:"10px 4px 10px 4px",background:"linear-gradient(135deg,#31d4c2,#169d9c)",color:"#071725",fontWeight:800,fontSize:12}}> <Send size={14}/> انضم إلى قناة تيليجرام </div>
  </div>
  <Send size={18} style={{color:"#8ceadd",flex:"0 0 auto",opacity:.9}}/>
 </a><a href="/live" aria-label="افتح صفحة الأحداث المباشرة" className="live-home-cta"><span className="live-home-icon"><Radio size={25}/></span><span className="live-home-copy"><small>LIVE · EGGSLOB</small><b>الأحداث المباشرة</b><em>مواعيد الأحداث والفعاليات لحظة بلحظة</em></span><span className="live-home-arrow">←</span></a></div>

 <section className="stats"><div className="stat"><span><Activity size={14} style={{display:"inline",marginLeft:5}}/>تنبيهات اليوم</span><strong>{d?.totals?.today??"—"}</strong></div><div className="stat"><span><Archive size={14} style={{display:"inline",marginLeft:5}}/>سجل المحفوظات</span><strong>{d?.totals?.total??"—"}</strong></div><div className="stat"><span><Gem size={14} style={{display:"inline",marginLeft:5}}/>الديفاينات المحفوظة</span><strong>{d?.totals?.divines??"—"}</strong></div><div className="stat visitor-stat" role="button" tabIndex={0} aria-label="الانتقال إلى مجلس الزوار أسفل الصفحة" onClick={()=>document.getElementById("visitor-panel")?.scrollIntoView({behavior:"smooth",block:"start"})} onKeyDown={event=>{if(event.key==="Enter"||event.key===" "){event.preventDefault();document.getElementById("visitor-panel")?.scrollIntoView({behavior:"smooth",block:"start"})}}} style={{cursor:"pointer"}}><div className="visitor-stat-heading"><span><Users size={16} style={{display:"inline",marginLeft:5}}/>مجلس الزوار</span><strong>{visitorMessages.length}</strong></div><div className="visitor-stat-message" aria-live="polite" key={visitorMessages[visitorIndex]?.id??"empty"}>{visitorMessages.length>0?<><b>{visitorMessages[visitorIndex]?.display_name}</b><p>{visitorMessages[visitorIndex]?.message_text}</p><small>رسالة زائر · تتبدل كل 5.5 ثوانٍ</small></>:<><b>بانتظار زوار المجلس</b><p>ستظهر رسائل الزوار هنا تلقائياً.</p></>}</div></div></section>
 <div className="section-head"><h2><Radio size={19} style={{display:"inline",color:"var(--gold)",marginLeft:8}}/>آخر التنبيهات</h2><button className="btn" onClick={load}><RefreshCw size={15} style={{display:"inline",marginLeft:6}}/>تحديث</button></div>
 <div className="alerts alert-feed" style={{marginTop:14,maxHeight:520,overflowY:"auto",overflowX:"hidden",overscrollBehavior:"contain",touchAction:"pan-y",border:"1px solid var(--line, rgba(255,255,255,.12))",borderRadius:16,padding:12}}>
  <div className="filters rarity-filters" style={{position:"sticky",top:-12,zIndex:2,margin:"-12px -12px 14px",padding:"12px",background:"var(--panel, #151722)",borderBottom:"1px solid var(--line, rgba(255,255,255,.12))"}}>{["الكل","Divine","Eternal","Secret"].map(x=><button key={x} className={f===x?"active":""} onClick={()=>{F(x);AP(0)}}>{x==="Divine"?"ديفاين":x==="Eternal"?"إترنال":x==="Secret"?"سيكريت":x}</button>)}</div>
  {loading?<div className="empty">جارٍ تحميل التنبيهات...</div>:!d?<div className="empty">تعذر الاتصال بقاعدة البيانات حالياً. ستتم إعادة المحاولة تلقائياً.</div>:list.length===0?<div className="empty">لا توجد تنبيهات محفوظة حتى الآن.<br/><small>ستظهر تلقائياً بعد استقبال البيانات من البوت.</small></div>:visibleAlerts.map(a=><article className="alert" key={a.id}><div className="alert-media"><div className="alert-image-wrap pet-image-wrap"><img src={a.pet_image||a.image_url||""} alt={alertPetName(a)} onError={event=>{event.currentTarget.style.display="none"}}/><small>الحيوان</small></div>{a.egg_image&&<div className="alert-image-wrap egg-image-wrap"><img src={a.egg_image} alt={a.egg_name||"البيضة"} onError={event=>{event.currentTarget.style.display="none"}}/><small>البيضة</small></div>}</div><div className="alert-message-content">{a.message_text?<div className="telegram-alert-text" style={{whiteSpace:"pre-wrap",lineHeight:1.9,overflowWrap:"anywhere"}}>{renderTelegramMessage(normalizedTelegramAlert(a))}</div>:<><h3>{a.alert_type==="event"?"📢 حدث جديد":a.rarity==="Divine"?"💎 ظهور بيضة ديفاين":a.rarity==="Eternal"?"✨ ظهور بيضة إترنال":a.rarity==="Secret"?"🔮 ظهور بيضة سيكريت":"🥚 ظهور "+alertRarityLabel(a.rarity)}</h3><div style={{display:"grid",gap:5,marginBottom:8}}>{a.egg_name&&<div>🥚 اسم البيضة: {a.egg_name}</div>}<div>🐾 اسم الحيوان: {alertPetName(a)}</div><div className="meta"><span>📍 المنطقة: {alertLocation(a)}</span><span>⚡ السرعة المطلوبة للمنطقة: {alertRegionSpeed(a)}</span><span>💰 قيمة الحيوان بعد الفقس: {a.income||"غير متوفرة في المصدر"}</span><span>🥚 حجم البيضة: {a.egg_size||"غير متوفر في المصدر"}</span><span>🕒 {fmt(a.spawn_at??a.created_at)}</span></div></div></>}</div>{!a.message_text&&<span className="rarity">{alertRarityLabel(a.rarity)}</span>}</article>)}
 </div>
 <div className="alert-pagination"><button className="btn" disabled={alertPage===0} onClick={()=>AP(p=>Math.max(0,p-1))}>← الأحدث</button><span className="muted">صفحة {alertPage+1} من {alertPageCount}</span><button className="btn" disabled={alertPage+1>=alertPageCount} onClick={()=>AP(p=>Math.min(alertPageCount-1,p+1))}>الأقدم →</button></div>
 <section className="panel" style={{marginTop:18,display:"flex",justifyContent:"space-between",alignItems:"center",gap:12,flexWrap:"wrap"}}><div><b>حالة الاتصال</b><div className="muted" style={{fontSize:13,marginTop:5}}>آخر اتصال: {fmt(d?.heartbeat?.last_seen_at??null)}</div></div><span className="muted" style={{fontSize:12}}>توقيت السعودية</span></section>

 <section id="visitor-panel" className="panel visitor-panel" style={{marginTop:24,scrollMarginTop:24}} aria-labelledby="visitor-title">
  <div className="section-head" style={{marginTop:0}}><h2 id="visitor-title">✦ مجلس الزوار</h2><span className="muted" style={{fontSize:12}}>مساحة ودّية للاعبين</span></div>
  <p className="muted" style={{fontSize:13,marginTop:-4}}>اكتب اسمك ورسالتك وشارك تحيتك مع زوار الموقع. تظهر الرسائل بعد اجتياز الفلترة تلقائياً.</p>
  <form onSubmit={sendVisitorMessage} className="visitor-form">
   <label htmlFor="visitor-name">اسم العرض</label><input id="visitor-name" value={visitorName} onChange={event=>setVisitorName(event.target.value)} maxLength={24} minLength={2} required placeholder="اكتب اسمك (2–24 حرفاً)"/>
   <label htmlFor="visitor-message">رسالتك</label><textarea id="visitor-message" value={visitorText} onChange={event=>setVisitorText(event.target.value)} maxLength={280} minLength={3} required rows={3} placeholder="اكتب رسالة لطيفة للمجتمع..."/>
   <div className="visitor-form-footer"><span className="muted" style={{fontSize:11}}>{visitorText.length}/280 حرفاً · 5 رسائل كحد يومي</span><button className="btn" type="submit" disabled={visitorBusy}>{visitorBusy?"جارٍ الإرسال...":"نشر الرسالة"}</button></div>
   {visitorNotice&&<p role="status" className="visitor-notice">{visitorNotice}</p>}
  </form>
  <p className="muted" style={{fontSize:11,marginBottom:14}}>يُمنع الإساءة والمحتوى السياسي والروابط والإعلانات. لا تشارك معلوماتك الشخصية. للإدارة حق حذف الرسائل المخالفة.</p>
  
 </section>

 <section aria-label="حسابات مطورة الموقع" style={{marginTop:-18,marginBottom:22,padding:"16px 18px",border:"1px solid rgba(201,164,91,.34)",borderRadius:18,background:"linear-gradient(120deg,rgba(8,22,15,.98),rgba(18,54,37,.96))",display:"flex",alignItems:"center",justifyContent:"space-between",gap:16,flexWrap:"wrap"}}><div><div style={{fontWeight:700,fontSize:16}}>مطور الموقع عبدالله الحربي</div><div className="muted" style={{fontSize:12,marginTop:4}}>تابع حسابات المطور على منصات التواصل</div></div><nav aria-label="حسابات التواصل" style={{display:"flex",alignItems:"center",gap:9,flexWrap:"wrap"}}><a href="https://www.tiktok.com/@slob00" target="_blank" rel="noopener noreferrer" style={{display:"inline-flex",alignItems:"center",gap:7,padding:"9px 13px",border:"1px solid var(--line)",borderRadius:12,background:"rgba(255,255,255,.04)",fontSize:13}}><img className="social-icon" src="https://cdn.simpleicons.org/tiktok/ffffff" alt="" aria-hidden="true"/>TikTok</a><a href="https://t.me/s_lobegg" target="_blank" rel="noopener noreferrer" style={{display:"inline-flex",alignItems:"center",gap:7,padding:"9px 13px",border:"1px solid var(--line)",borderRadius:12,background:"rgba(255,255,255,.04)",fontSize:13}}><img className="social-icon" src="https://cdn.simpleicons.org/telegram/26A5E4" alt="" aria-hidden="true"/>Telegram</a><a href="https://discord.gg/fPkfHqha" target="_blank" rel="noopener noreferrer" style={{display:"inline-flex",alignItems:"center",gap:7,padding:"9px 13px",border:"1px solid var(--line)",borderRadius:12,background:"rgba(255,255,255,.04)",fontSize:13}}><img className="social-icon" src="https://cdn.simpleicons.org/discord/5865F2" alt="" aria-hidden="true"/>Discord</a></nav></section>
 <footer className="foot">EGGSLOB · المصدر: عبدالله الحربي · جميع الأوقات بتوقيت السعودية</footer></main>
}