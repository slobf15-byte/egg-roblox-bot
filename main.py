import os
import requests
import time

TOKEN = os.getenv("BOT_TOKEN")
URL = f"https://api.telegram.org/bot{TOKEN}/getUpdates"

offset = 0

while True:
    try:
        response = requests.get(
            URL,
            params={"offset": offset, "timeout": 30}
        ).json()

        for update in response.get("result", []):
            offset = update["update_id"] + 1

            message = update.get("message", {})
            chat_id = message.get("chat", {}).get("id")

            if chat_id:
                requests.post(
                    f"https://api.telegram.org/bot{TOKEN}/sendMessage",
                    data={
                        "chat_id": chat_id,
                        "text": "🥚 بوت سرقة البيض يعمل! سأرسل لك التحديثات عند إعداد مصادر الأخبار."
                    }
                )

    except Exception as e:
        print(e)
        time.sleep(5)
