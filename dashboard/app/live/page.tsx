"use client";
import {useEffect,useMemo,useState} from "react";
import Link from "next/link";
import {Activity,ArrowRight,CalendarDays,Clock3,Mountain,RefreshCw,Radio,Sparkles,Flower2,Egg} from "lucide-react";

type GameEvent={id:string;title:string;description?:string;start:string;end:string;image?:string};
type AlertItem={id:number;alert_type:string;rarity:string;egg_name:string|null;pet_name:string|null;location:string|null;image_url:string|null;pet_image?:string|null;egg_image?:string|null;message_text?:string|null;raw_payload?:unknown;created_at:string;spawn_at:string|null};
const fmt=(value:string)=>new Intl.DateTimeFormat("ar-SA",{dateStyle:"medium",timeStyle:"short",timeZone:"Asia/Riyadh"}).format(new Date(value));
const countdown=(ms:number)=>{if(ms<=0)return "00:00:00";const t=Math.floor(ms/1000),d=Math.floor(t/86400),h=Math.floor(t%86400/3600),m=Math.floor(t%3600/60),s=t%60;return (d?d+"ي ":"")+[h,m,s].map(x=>String(x).padStart(2,"0")).join(":")};
function nextSlot(now:number,minutes:number[]){const d=new Date(now);d.setSeconds(0,0);d.setMinutes(d.getMinutes()+1);for(let add=0;add<=120;add++){const candidate=new Date(d.getTime()+add*60000);if(minutes.includes(candidate.getMinutes()))return candidate.getTime()}return d.getTime()+3600000}
function LastSeenCard({title,subtitle,image,icon,record,accent,location}:{title:string;subtitle:string;image:string;icon:React.ReactNode;record:AlertItem|undefined;accent:string;location:string}){
 const [now,setNow]=useState(Date.now());
 useEffect(()=>{const id=setInterval(()=>setNow(Date.now()),1000);return()=>clearInterval(id)},[]);
 const stamp=record?.spawn_at||record?.created_at;
 const elapsed=stamp?Date.parse(stamp):NaN;
 const ago=Number.isFinite(elapsed)?countdown(now-elapsed):"—";
 return <article className="live-timer-card live-last-seen-card" style={{["--timer-accent" as string]:accent}}>
  <div className="live-last-seen-icon">{image?<img src={image} alt={title} onError={e=>{e.currentTarget.style.display="none"}}/>:icon}<span className="live-last-seen-clock" dir="ltr">{ago}</span></div>
  <div className="live-timer-content"><span className="live-kicker">آخر ظهور مسجل</span><h3>{title}</h3><p>{subtitle}</p>
   <div className="live-status-pill">{stamp?fmt(stamp):"لا يوجد سجل ظهور محفوظ حتى الآن"}</div>
   <small>الموقع: {record?.location||location}</small>
   <small>{record?"المؤقت يحسب الوقت المنقضي منذ آخر تنبيه محفوظ.":"سيبدأ المؤقت تلقائياً عند وصول أول تنبيه مطابق."}</small>
  </div>
 </article>
}
function TimerCard({title,subtitle,icon,minutes,accent,image}:{title:string;subtitle:string;icon:React.ReactNode;minutes:number[];accent:string;image:string}){
 const [now,setNow]=useState(Date.now());useEffect(()=>{const id=setInterval(()=>setNow(Date.now()),1000);return()=>clearInterval(id)},[]);
 const target=nextSlot(now,minutes);
 return <article className="live-timer-card live-timer-with-image" style={{["--timer-accent" as string]:accent}}><div className="live-last-seen-icon live-timer-image-icon"><img src={image} alt={title} onError={e=>{e.currentTarget.style.display="none"}}/><span className="live-last-seen-clock" dir="ltr">{countdown(target-now)}</span></div><div className="live-timer-content"><span className="live-kicker">الموعد الدوري المتوقع</span><h3>{title}</h3><p>{subtitle}</p><small>الموعد القادم: {new Intl.DateTimeFormat("ar-SA",{hour:"2-digit",minute:"2-digit",timeZone:"Asia/Riyadh"}).format(target)} بتوقيت السعودية</small></div></article>
}
export default function LivePage(){
 const [now,setNow]=useState(Date.now()),[events,setEvents]=useState<GameEvent[]>([]),[alerts,setAlerts]=useState<AlertItem[]>([]),[updated,setUpdated]=useState<string|null>(null),[loading,setLoading]=useState(true),[error,setError]=useState("");
 useEffect(()=>{const id=setInterval(()=>setNow(Date.now()),1000);return()=>clearInterval(id)},[]);
 async function refresh(){try{setError("");const [eventRes,alertRes]=await Promise.all([fetch("/api/events",{cache:"no-store"}),fetch("/api/alerts",{cache:"no-store"})]);if(eventRes.ok){const data=await eventRes.json();setEvents(Array.isArray(data.events)?data.events:[])}if(alertRes.ok){const data=await alertRes.json();setAlerts(Array.isArray(data.alerts)?data.alerts:[])}setUpdated(new Date().toISOString())}catch{setError("تعذر تحديث البيانات الآن. حاول مرة أخرى.")}finally{setLoading(false)}}
 useEffect(()=>{refresh();const id=setInterval(refresh,60000);return()=>clearInterval(id)},[]);
 const currentEvents=useMemo(()=>events.filter(e=>Date.parse(e.end)>now).sort((a,b)=>Date.parse(a.start)-Date.parse(b.start)),[events,now]);
 const currentAlerts=alerts.slice(0,12);
 const alertText=(a:AlertItem)=>[a.egg_name,a.pet_name,a.location,a.message_text,typeof a.raw_payload==="string"?a.raw_payload:JSON.stringify(a.raw_payload??"")].join(" ").toLowerCase();
 const lastButterfly=alerts.find(a=>/butterfly bloom|butterflies|butterfly event/.test(alertText(a)));
 const lastSlickRick=alerts.find(a=>/slick\s?rick|black market dealer/.test(alertText(a)));
 const butterflyImage=lastButterfly?.image_url||lastButterfly?.pet_image||lastButterfly?.egg_image||"https://files.bo3.gg/uploads/image/131511/image/webp-84bdd2cbd77206cb85353c03f972c42d.webp";
 const slickRickImage=lastSlickRick?.pet_image||lastSlickRick?.image_url||lastSlickRick?.egg_image||"https://techwiser.com/wp-content/uploads/2026/11/Steal-An-Egg-Slick-Rick-NPC-1024x576.webp";

 const cosmicImage="https://www.eldorado.gg/blog/wp-content/uploads/2026/11/Cosmic-Eclipse-event.webp";
 const officialEventImages:Record<string,string>={
  "krampus final showdown":"https://tr.rbxcdn.com/180DAY-aab2509e1ef1ca96b8e148ff4960256e/576/324/Image/Png/NoFilter",
  "new biome is coming!":"https://tr.rbxcdn.com/180DAY-4ceb7c4d8c988e92ba82dcc5362f3fb8/256/144/Image/Png/NoFilter",
  "christmas admin abuse #3":"https://tr.rbxcdn.com/180DAY-927e59e5932888f6b19be8aaebab3fa8/256/144/Image/Png/NoFilter",
  "krampus is coming":"https://tr.rbxcdn.com/180DAY-698639d8217d0f02d28896f339766cda/256/144/Image/Png/NoFilter",
  "wrath of krampus":"https://tr.rbxcdn.com/180DAY-05c86dbecad53298b3b57adb958454f2/256/144/Image/Png/NoFilter",
  "a strange chill":"https://tr.rbxcdn.com/180DAY-ebdc7bef339b845ae2054d3ccd32839f/256/144/Image/Png/NoFilter"
 };
 const eventImage=(event:GameEvent)=>event.image||officialEventImages[event.title.trim().toLowerCase()]||alerts.find(a=>a.alert_type==="event"&&alertText(a).includes(event.title.toLowerCase()))?.image_url||"";
 const eventArabicNames:Record<string,string>={"santa's sleigh has arrived!":"وصول مزلجة سانتا","gift rush":"اندفاع الهدايا","golden gift":"الهدية الذهبية","new biome is coming!":"عالم جديد قادم","krampus final showdown":"المواجهة الأخيرة مع كرامبوس","christmas admin abuse #3":"فعالية الإدارة الخاصة بعيد الميلاد","krampus is coming":"كرامبوس قادم","wrath of krampus":"غضب كرامبوس","a strange chill":"برودة غامضة"};
 const eventArabicDescriptions:Record<string,string>={"santa's sleigh has arrived!":"حلّق مع مزلجة سانتا واجمع الهدايا المتساقطة في عالم الكريسماس.","gift rush":"حدث تزيد فيه سرعة سقوط الهدايا ومكافآتها.","golden gift":"ابحث عن الهدية الذهبية قبل بقية اللاعبين.","new biome is coming!":"استعد لاستكشاف منطقة جديدة داخل اللعبة.","krampus final showdown":"المواجهة الأخيرة لإنقاذ أجواء الكريسماس."};
 const arabicTitle=(title:string)=>eventArabicNames[title.trim().toLowerCase()]||"فعالية جديدة";
 const arabicDescription=(event:GameEvent)=>eventArabicDescriptions[event.title.trim().toLowerCase()]||"فعالية جديدة داخل لعبة سرقة البيض. تابع الصورة والتوقيت لمعرفة تفاصيلها.";
 const [spawnOpen,setSpawnOpen]=useState(false);
 return <main className="shell live-page">
  <header className="top"><div className="brand"><div><b style={{fontSize:18}}>تنبيهات ماب البيض العربي</b><div className="muted" style={{fontSize:11}}>مركز متابعة الأحداث والمواعيد</div></div></div><Link href="/" className="live-back"><ArrowRight size={16}/> الرئيسية</Link></header>
  <section className="live-hero"><div className="live-hero-glow"/><div className="live-hero-copy"><span className="eyebrow"><Radio size={14}/> EGGSLOB · LIVE TRACKER</span><h1>الأحداث المباشرة</h1><p>تابع مواعيد الأحداث الدورية، الفعاليات الرسمية، وآخر عمليات ظهور الحيوانات والبيض في مكان واحد.</p><div className="live-hero-meta"><span><span className="live-pulse"/> التوقيت المحلي: السعودية (UTC+3)</span><span><Clock3 size={14}/> {new Intl.DateTimeFormat("ar-SA",{dateStyle:"full",timeStyle:"medium",timeZone:"Asia/Riyadh"}).format(now)}</span></div></div><div className="live-hero-art"><Radio size={76}/><span>LIVE</span></div></section>
  <div className="live-section-title"><div><span className="live-kicker">EVENT SCHEDULE</span><h2><Clock3/> مؤقتات الأحداث</h2><p>العدّادات التالية محسوبة حسب المواعيد الدورية المعروفة بتوقيت السعودية.</p></div><button className="btn" onClick={refresh}><RefreshCw size={15}/> تحديث البيانات</button></div>
  <section className="live-timers">
   <TimerCard title="مناجم الكريسماس" subtitle="تتكرر نافذة الحدث عند بداية ونصف كل ساعة." icon={<Mountain size={25}/>} minutes={[0,30]} accent="#e6a94e" image="https://media.bloxodes.com/storage/v1/object/public/bloxodes-media/articles/steal-an-egg-christmas-world-guide/sources/flint-mine-old-cave-4ea056d8e651.webp"/>
   <TimerCard title="الكسوف الكوني · Cosmic Eclipse" subtitle="الموعد الدوري المتوقع في :25 و:55 من كل ساعة." icon={<Sparkles size={25}/>} minutes={[25,55]} accent="#9b8cff" image={cosmicImage}/>
   <LastSeenCard title="ازدهار الفراشات · Butterfly Bloom" subtitle="آخر ظهور مسجل في سجل تنبيهات الموقع. يظهر الحدث عشوائياً في Enchanted Forest قرب Enchanted Tree." image={butterflyImage} icon={<Flower2 size={25}/>} record={lastButterfly} accent="#31d4c2" location="Enchanted Tree · Enchanted Forest"/>
   <LastSeenCard title="Slick Rick · التاجر الأسود" subtitle="آخر ظهور مسجل في سجل تنبيهات الموقع. ظهوره عشوائي ولا يوجد موعد ثابت." image={slickRickImage} icon={<Egg size={25}/>} record={lastSlickRick} accent="#d8b16a" location="Alien Biome · Alien Lagoon"/>
  </section>
  <div className="live-section-title"><div><span className="live-kicker">فعاليات اللعبة</span><h2><CalendarDays/> الفعاليات الرسمية</h2><p>أسماء الفعاليات وتفاصيلها باللغة العربية مع صور الحدث.</p></div><span className="live-source-tag">تحديث تلقائي كل دقيقة</span></div>
  {loading?<div className="empty">جارٍ تحميل الفعاليات...</div>:currentEvents.length===0?<div className="live-empty"><CalendarDays size={28}/><b>لا توجد فعاليات قادمة معلنة حالياً</b><span>سيتم تحديث القائمة تلقائياً عند توفر فعاليات رسمية.</span></div>:<section className="live-events-grid">{currentEvents.map(event=>{const started=Date.parse(event.start)<=now;return <article className="live-event-card" key={event.id}>{eventImage(event)?<img src={eventImage(event)} alt={"صورة "+arabicTitle(event.title)} onError={e=>{e.currentTarget.style.display="none";const fallback=e.currentTarget.nextElementSibling as HTMLElement|null;if(fallback)fallback.style.display="grid"}}/>:<></>}<div className="live-event-placeholder" style={{display:eventImage(event)?"none":"grid"}}><span>صورة الفعالية غير متاحة</span></div><div className="live-event-body"><span className={started?"live-event-badge active":"live-event-badge"}>{started?"مباشر الآن":"فعالية قادمة"}</span><h3>{arabicTitle(event.title)}</h3><p>{arabicDescription(event)}</p><div className="live-event-dates"><span>البداية: {fmt(event.start)}</span><span>النهاية: {fmt(event.end)}</span></div>{!started&&<b className="live-event-countdown">تبدأ بعد {countdown(Date.parse(event.start)-now)}</b>}</div></article>})}</section>}
  <div className="live-section-title"><div><span className="live-kicker">رصد البوت</span><h2><Activity/> آخر عمليات الرصد</h2><p>آخر التنبيهات التي وصلت إلى الموقع من البوت.</p></div><span className="live-source-tag">آخر تحديث: {updated?fmt(updated):"—"}</span></div>
  {error&&<div className="empty">{error}</div>}
  <section className="live-spawn-dialog"><button type="button" className="live-spawn-toggle" aria-expanded={spawnOpen} onClick={()=>setSpawnOpen(value=>!value)}><span><Activity size={19}/><b>عرض أحدث تنبيهات الرصد</b><small>{currentAlerts.length} تنبيه · اضغط للفتح أو الإغلاق</small></span><span className={"live-spawn-chevron"+(spawnOpen?" open":"")}>⌄</span></button>{spawnOpen&&<div className="live-spawn-list">{currentAlerts.length===0?<div className="live-empty"><b>لا توجد عمليات رصد حديثة</b><span>ستظهر هنا التنبيهات فور استقبالها من البوت.</span></div>:currentAlerts.map(item=><article className="live-spawn-row" key={item.id}><div className="live-spawn-icon"><Egg size={19}/></div><div className="live-spawn-main"><b>{item.pet_name||item.egg_name||"ظهور جديد"}</b><span>{item.location||"المنطقة غير محددة"} · {item.rarity}</span></div><time>{fmt(item.spawn_at||item.created_at)}</time></article>)}</div>}</section>
  <aside className="live-disclaimer"><Activity size={18}/><p><b>ملاحظة حول دقة البيانات:</b> مؤقتات المناجم والكسوف مبنية على النمط الدوري المعروف وقد تتغير مواعيد اللعبة. سجل الرصد هنا يعرض ما استقبله بوت الموقع فقط، وليس بثاً مباشراً لكل خوادم Roblox. مؤقتا الفراشات وSlick Rick يعرضان الوقت المنقضي منذ آخر ظهور مسجل في تنبيهات الموقع، ولا يمثلان توقعاً لموعد الظهور القادم.</p></aside>
  <footer className="foot">EGGSLOB · الأحداث المباشرة · جميع الأوقات بتوقيت السعودية</footer>
 </main>
}
