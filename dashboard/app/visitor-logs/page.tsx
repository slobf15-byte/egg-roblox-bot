"use client";
import {useCallback,useEffect,useState} from "react";
import {ArrowRight,MessageSquareText,RefreshCw,ShieldCheck,Clock3,Sparkles} from "lucide-react";
type VisitorMessage={id:number;display_name:string;message_text:string;created_at:string};
const formatDate=(value:string)=>new Intl.DateTimeFormat("ar-SA",{dateStyle:"medium",timeStyle:"short",timeZone:"Asia/Riyadh"}).format(new Date(value));
export default function VisitorLogs(){
 const [messages,setMessages]=useState<VisitorMessage[]>([]);
 const [loading,setLoading]=useState(true);
 const [error,setError]=useState("");
 const load=useCallback(async()=>{try{const response=await fetch("/api/visitor-messages",{cache:"no-store"});if(!response.ok)throw new Error("تعذر تحميل سجلات الزوار حالياً.");const data=await response.json();setMessages(Array.isArray(data.messages)?data.messages:[]);setError("")}catch(e){setError(e instanceof Error?e.message:"حدث خطأ أثناء تحميل الرسائل.")}finally{setLoading(false)}},[]);
 useEffect(()=>{load();const timer=setInterval(load,15000);return()=>clearInterval(timer)},[load]);
 return <main className="shell visitor-logs-page">
  <header className="top"><div className="brand"><div className="logo" aria-hidden="true"><span>بيض</span></div><div><b style={{fontSize:18}}>سجلات الزوار</b><div className="muted" style={{fontSize:12}}>رسائل مجتمع اللاعبين</div></div></div><a className="btn back-home" href="/"><ArrowRight size={16}/> العودة للرئيسية</a></header>
  <section className="visitor-logs-hero"><div className="visitor-hero-mark"><MessageSquareText size={27}/></div><div><span className="eyebrow">EGGSLOB · COMMUNITY FEED</span><h1>نبض مجتمع اللاعبين</h1><p>كل رسالة من زوار الموقع تظهر هنا بشكل إشعار مستقل، من الأحدث إلى الأقدم.</p></div><div className="visitor-total"><b>{messages.length}</b><span>رسالة ظاهرة</span></div></section>
  <div className="visitor-log-toolbar"><div><h2>آخر رسائل الزوار</h2><p className="muted">تحديث تلقائي كل 15 ثانية</p></div><button className="btn" onClick={load}><RefreshCw size={15}/> تحديث السجلات</button></div>
  {loading?<div className="empty">جارٍ تحميل رسائل الزوار...</div>:error?<div className="empty">{error}<button className="btn" onClick={load}>إعادة المحاولة</button></div>:messages.length===0?<div className="visitor-empty-state"><Sparkles size={28}/><b>لا توجد رسائل حتى الآن</b><p>كن أول من يشارك رسالة لطيفة في مجلس الزوار.</p><a className="btn" href="/#visitor-title">اكتب أول رسالة</a></div>:<div className="visitor-notification-feed" aria-live="polite">{messages.map((message,index)=><article className="visitor-notification" key={message.id}><div className="notification-rail"><span className="notification-dot">{index===0?<Sparkles size={13}/>:<MessageSquareText size={12}/>}</span>{index!==messages.length-1&&<span className="notification-line"/>}</div><div className="notification-card"><div className="notification-topline"><span className="notification-label"><ShieldCheck size={13}/> رسالة منشورة</span><time><Clock3 size={12}/>{formatDate(message.created_at)}</time></div><div className="notification-author"><span className="notification-avatar">{message.display_name.trim().slice(0,1)}</span><b>{message.display_name}</b></div><p>{message.message_text}</p></div></article>)}</div>}
  <footer className="foot">تُعرض الرسائل التي اجتازت الفلترة · الحذف متاح للإدارة فقط</footer>
 </main>
}
