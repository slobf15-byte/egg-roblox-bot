# egg-roblox-bot

## مزامنة الموقع

- بعد نجاح إرسال تنبيه Telegram، يرسل البوت نسخة مطابقة إلى لوحة EGGSLOB عبر `/api/ingest`.
- لا يرسل الموقع تنبيهات من مصدر StealEgg الخارجي مباشرة؛ يبقى هذا المصدر للرصد والأرشفة فقط.
- اضبط `BOT_INGEST_TOKEN` في عامل البوت بنفس السر الموجود في إعدادات مشروع Vercel، ويمكن ضبط `DASHBOARD_INGEST_URL` على `https://eggslob-control-royal-draw.vercel.app/api/ingest`.
- مزامنة الموقع تعمل في خيط منفصل ولا تؤخر إرسال Telegram.
