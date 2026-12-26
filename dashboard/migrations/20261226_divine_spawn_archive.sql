-- Dedicated Divine-only archive. Retention is enforced by the API
-- using COALESCE(spawn_at, observed_at) and a rolling 30-day window.
CREATE TABLE IF NOT EXISTS divine_spawn_archive (
  id BIGSERIAL PRIMARY KEY,
  source_event_id TEXT NOT NULL UNIQUE,
  divine_name TEXT NOT NULL,
  rarity TEXT NOT NULL DEFAULT 'Divine',
  location TEXT,
  spawn_at TIMESTAMPTZ,
  observed_at TIMESTAMPTZ NOT NULL,
  source_name TEXT NOT NULL DEFAULT 'Eggslob Divine Tracker',
  source_url TEXT,
  pet_image TEXT,
  egg_image TEXT,
  raw_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_divine_spawn_archive_spawn_at
  ON divine_spawn_archive (COALESCE(spawn_at, observed_at) DESC);

CREATE INDEX IF NOT EXISTS idx_divine_spawn_archive_observed_at
  ON divine_spawn_archive (observed_at DESC);
