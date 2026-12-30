-- Persistent Discord verification state.
-- Short-lived one-time codes survive restarts while they are still valid.
CREATE TABLE IF NOT EXISTS verification_codes(
	code TEXT PRIMARY KEY,
	discord_id TEXT NOT NULL,
	created_at REAL NOT NULL,
	expires_at REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_verification_codes_expires_at
	ON verification_codes(expires_at);
CREATE INDEX IF NOT EXISTS idx_verification_codes_discord_id
	ON verification_codes(discord_id);

-- Remembered (IPID, HDID) sessions so verified players do not need to
-- re-verify after a server restart.
CREATE TABLE IF NOT EXISTS verification_sessions(
	ipid INTEGER NOT NULL,
	hdid TEXT NOT NULL,
	discord_id TEXT NOT NULL,
	expires_at REAL NOT NULL,
	PRIMARY KEY (ipid, hdid),
	FOREIGN KEY (ipid) REFERENCES ipids(ipid)
		ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_verification_sessions_expires_at
	ON verification_sessions(expires_at);
CREATE INDEX IF NOT EXISTS idx_verification_sessions_discord_id
	ON verification_sessions(discord_id);

PRAGMA user_version = 9;
