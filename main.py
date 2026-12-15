
import os
import json
import time
import requests

TOKEN = os.getenv("BOT_TOKEN")
if not TOKEN:
    raise RuntimeError("BOT_TOKEN is missing in hosting settings")

GAME_UNIVERSE_ID = "10563114921"
GAME_API = (
    "https://games.roblox.com/v1/games"
    f"?universeIds={GAME_UNIVERSE_ID}"
)
TELEGRAM_API = f"https://api.telegram.org/bot{TOKEN}"

SUBSCRIBERS_FILE = "subscribers.json"
STATE_FILE = "game_state.json"
CHECK_INTERVAL = 180  # 3 minutes


def load_json(filename, default):
    try:
        with open(filename, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(filename, data):
    with open(filename, "w", encoding="utf-8") as f:
        json.dump(data, f)


subscribers = load_json(SUBSCRIBERS_FILE, [])
state = load_json(STATE_FILE, {})
offset = 0


def send_message(chat_id, text):
    try:
        response = requests.post(
            f"{TELEGRAM_API}/sendMessage",
            data={"chat_id": chat_id, "text": text},
            timeout=15
        )
        response.raise_for_status()
    except requests.RequestException as error:
        print("Telegram send error:", error)


def check_game_update():
    try:
        response = requests.get(GAME_API, timeout=20)
        response.raise_for_status()
        games = response.json().get("data", [])

        if not games:
            print("Roblox returned no game data")
            return

        game = games[0]
        updated = game.get("updated")
        game_name = game.get("name", "Steal An Egg")

        if not updated:
            print("No update date found")
            return

        previous = state.get("last_updated")

        if previous is None:
            state["last_updated"] = updated
            save_json(STATE_FILE, state)
            print("Saved first update date:", updated)
            return

        if updated != previous:
            state["last_updated"] = updated
            save_json(STATE_FILE, state)

            message = (
                f"🥚 تحديث جديد محتمل في {game_name}!\n"
                f"🕒 تاريخ التحديث: {updated}\n"
                "افتح اللعبة لمعرفة التفاصيل:\n"
                "https://www.roblox.com/games/107778070777162/"
            )

            for chat_id in subscribers:
                send_message(chat_id, message)

            print("New game update detected!")

    except requests.RequestException as error:
        print("Roblox check error:", error)


print("🥚 Egg bot is starting...")
next_check = 0

while True:
    try:
        # Check Roblox every 10 minutes
        if time.time() >= next_check:
            check_game_update()
            next_check = time.time() + CHECK_INTERVAL

        # Receive Telegram messages
        response = requests.get(
            f"{TELEGRAM_API}/getUpdates",
            params={"offset": offset, "timeout": 25},
            timeout=35
        )
        response.raise_for_status()
        data = response.json()

        for update in data.get("result", []):
            offset = update["update_id"] + 1
            message = update.get("message", {})
            chat = message.get("chat", {})
            chat_id = chat.get("id")

            if not chat_id:
                continue

            if chat_id not in subscribers:
                subscribers.append(chat_id)
                save_json(SUBSCRIBERS_FILE, subscribers)

            text = message.get("text", "").strip()

            if text == "/start":
                send_message(
                    chat_id,
                    "🥚 أهلاً بك!\n"
                    "تم تفعيل اشتراكك في تنبيهات تحديثات Steal An Egg.\n"
                    "سأفحص اللعبة كل 10 دقائق."
                )
            else:
                send_message(
                    chat_id,
                    "🥚 أنت مشترك في تنبيهات Steal An Egg!\n"
                    "سأخبرك عندما أكتشف تاريخ تحديث جديد."
                )

    except requests.RequestException as error:
        print("Connection error:", error)
        time.sleep(5)
    except Exception as error:
        print("Unexpected error:", error)
        time.sleep(5)
