CREATE TABLE IF NOT EXISTS egg_alerts (id BIGSERIAL PRIMARY KEY, source_event_id TEXT UNIQUE, alert_type TEXT NOT NULL DEFAULT 'egg', rarity TEXT NOT NULL DEFAULT 'Unknown', egg_name TEXT, pet_name TEXT, location TEXT, income TEXT, speed TEXT, game_url TEXT, image_url TEXT, pet_image TEXT, egg_image TEXT, message_text TEXT, source_name TEXT DEFAULT 'عبدالله الحربي', spawn_at TIMESTAMPTZ, alert_sent_at TIMESTAMPTZ, raw_payload JSONB NOT NULL DEFAULT '{}'::jsonb, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE INDEX IF NOT EXISTS egg_alerts_created_at_idx ON egg_alerts (created_at DESC);
CREATE INDEX IF NOT EXISTS egg_alerts_rarity_spawn_idx ON egg_alerts (rarity, spawn_at DESC);
CREATE TABLE IF NOT EXISTS divine_spawn_history (id BIGSERIAL PRIMARY KEY, alert_id BIGINT UNIQUE REFERENCES egg_alerts(id) ON DELETE CASCADE, source_event_id TEXT UNIQUE, egg_name TEXT, pet_name TEXT, location TEXT, spawn_at TIMESTAMPTZ, raw_payload JSONB NOT NULL DEFAULT '{}'::jsonb, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE INDEX IF NOT EXISTS divine_spawn_history_spawn_idx ON divine_spawn_history (spawn_at DESC);
CREATE TABLE IF NOT EXISTS bot_logs (id BIGSERIAL PRIMARY KEY, level TEXT NOT NULL DEFAULT 'info', message TEXT NOT NULL, details JSONB NOT NULL DEFAULT '{}'::jsonb, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
CREATE INDEX IF NOT EXISTS bot_logs_created_at_idx ON bot_logs (created_at DESC);
CREATE TABLE IF NOT EXISTS bot_heartbeat (id SMALLINT PRIMARY KEY DEFAULT 1 CHECK (id = 1), status TEXT NOT NULL DEFAULT 'unknown', last_seen_at TIMESTAMPTZ, last_source_poll_at TIMESTAMPTZ, last_alert_at TIMESTAMPTZ, details JSONB NOT NULL DEFAULT '{}'::jsonb, updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW());
INSERT INTO bot_heartbeat (id, status) VALUES (1, 'awaiting_bot_connection') ON CONFLICT (id) DO NOTHING;
CREATE TABLE IF NOT EXISTS telegram_destinations (id BIGSERIAL PRIMARY KEY, label TEXT NOT NULL, destination_ref TEXT NOT NULL UNIQUE, enabled BOOLEAN NOT NULL DEFAULT TRUE, last_sent_at TIMESTAMPTZ, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW());

ALTER TABLE egg_alerts ADD COLUMN IF NOT EXISTS pet_image TEXT;
ALTER TABLE egg_alerts ADD COLUMN IF NOT EXISTS egg_image TEXT;
