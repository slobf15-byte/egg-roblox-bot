
def check_rare_eggs():
    global state

    try:
        records = get_history()

        if not records:
            print("No history records found")
            return

        seen = set(state.get("seen", []))

        if not state.get("initialized"):
            state["seen"] = [
                make_pet_id(record) for record in records
            ][-1000:]
            state["initialized"] = True
            save_json(STATE_FILE, state)
            print("Initial history saved:", len(records))
            return

        processed = set(seen)
        new_records = [
            record for record in records
            if make_pet_id(record) not in seen
        ]

        for pet in reversed(new_records):
            pet_id = make_pet_id(pet)

            details = get_pet_details(pet)
            rarity = details["rarity"].lower().strip()

            # لا تسجل الحيوان إذا تعذر تحديد ندرته
            # حتى تتم إعادة المحاولة في الفحص القادم
            if rarity not in RARE_TYPES:
                if rarity not in ("غير متوفرة", ""):
                    processed.add(pet_id)

                print(
                    "Pet skipped or waiting for details:",
                    pet["name"],
                    details["rarity"]
                )
                continue

            message = make_egg_caption(pet, details)

            broadcast(message, details["image"])

            processed.add(pet_id)

            print(
                "Rare spawn notification:",
                pet["name"],
                rarity
            )

            time.sleep(1)

        state["seen"] = list(processed)[-1000:]
        save_json(STATE_FILE, state)

        print("New records:", len(new_records))

    except requests.RequestException as error:
        print("Website connection error:", error)

    except Exception as error:
        print("Rare egg check error:", error)
