import pg from "pg";

// Railway injects DATABASE_URL for the Postgres plugin. Locally you can point
// this at any Postgres. We deliberately do NOT fall back to a file store:
// Railway containers have ephemeral disks, so a JSON file would silently lose
// every signup on redeploy -- the exact failure that would be hardest to spot.
const connectionString = process.env.DATABASE_URL;
if (!connectionString) {
  console.error(
    "DATABASE_URL is not set. Add the Postgres plugin in Railway, or export " +
      "DATABASE_URL locally. Refusing to start with no durable store.",
  );
  process.exit(1);
}

// Railway's PUBLIC proxy (*.rlwy.net) needs TLS with a self-signed cert, but
// the PRIVATE network host (*.railway.internal) does not speak TLS at all --
// forcing it there fails the connection outright. So key off the proxy host
// specifically rather than the word "railway", which matches both.
const needsTls = /rlwy\.net/.test(connectionString) || process.env.PGSSL === "1";

export const pool = new pg.Pool({
  connectionString,
  ssl: needsTls ? { rejectUnauthorized: false } : false,
  max: 8,
  idleTimeoutMillis: 30_000,
});

export const q = (text, params) => pool.query(text, params);

const SCHEMA = `
CREATE TABLE IF NOT EXISTS users (
  id          BIGSERIAL PRIMARY KEY,
  email       TEXT UNIQUE NOT NULL,
  name        TEXT NOT NULL DEFAULT '',
  -- Empty string means UNCLAIMED: the row exists (so data can be imported into
  -- it) but nobody has set a password yet. Signing up with that email claims
  -- it. This is how an account gets pre-loaded without a password ever being
  -- generated for, or sent to, the owner.
  pw_hash     TEXT NOT NULL,
  api_token   TEXT UNIQUE,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
ALTER TABLE users ADD COLUMN IF NOT EXISTS api_token TEXT UNIQUE;

CREATE TABLE IF NOT EXISTS sessions (
  token       TEXT PRIMARY KEY,
  user_id     BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  expires_at  TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id);

CREATE TABLE IF NOT EXISTS projects (
  id          BIGSERIAL PRIMARY KEY,
  user_id     BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name        TEXT NOT NULL,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (user_id, name)
);

CREATE TABLE IF NOT EXISTS people (
  id          BIGSERIAL PRIMARY KEY,
  user_id     BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name        TEXT NOT NULL,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (user_id, name)
);

CREATE TABLE IF NOT EXISTS todos (
  id          BIGSERIAL PRIMARY KEY,
  user_id     BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  project_id  BIGINT REFERENCES projects(id) ON DELETE SET NULL,
  text        TEXT NOT NULL,
  bucket      TEXT NOT NULL DEFAULT 'Next time we talk',
  people      TEXT[] NOT NULL DEFAULT '{}',
  done        BOOLEAN NOT NULL DEFAULT false,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  done_at     TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS todos_user_open ON todos(user_id) WHERE done = false;

-- A share is a capability URL: whoever holds the token can read the selected
-- projects, and nothing else. project_ids empty means "all projects".
CREATE TABLE IF NOT EXISTS shares (
  token        TEXT PRIMARY KEY,
  user_id      BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  title        TEXT NOT NULL DEFAULT '',
  recipient    TEXT NOT NULL DEFAULT '',
  project_ids  BIGINT[] NOT NULL DEFAULT '{}',
  revoked      BOOLEAN NOT NULL DEFAULT false,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  last_seen_at TIMESTAMPTZ,
  view_count   INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS shares_user ON shares(user_id);

-- Backlog: ideas written down but not started. Deliberately NOT a todo with a
-- special bucket -- a todo implies a commitment and shows up in the counts you
-- feel bad about, whereas the whole point of a backlog is that it costs nothing
-- to park something there. Promoting an idea creates a real todo and stamps
-- promoted_at, so the idea stays as a record of where the work came from.
CREATE TABLE IF NOT EXISTS ideas (
  id           BIGSERIAL PRIMARY KEY,
  user_id      BIGINT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  title        TEXT NOT NULL,
  description  TEXT NOT NULL DEFAULT '',
  project      TEXT NOT NULL DEFAULT '',
  created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  promoted_at  TIMESTAMPTZ,
  archived     BOOLEAN NOT NULL DEFAULT false
);
CREATE INDEX IF NOT EXISTS ideas_user ON ideas(user_id) WHERE archived = false;
`;

export async function migrate() {
  await q(SCHEMA);
  await q("DELETE FROM sessions WHERE expires_at < now()");
  console.log("[db] schema ready");
}
