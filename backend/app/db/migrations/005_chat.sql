CREATE TABLE chat_sessions(id uuid PRIMARY KEY, created_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE chat_turns(
 id uuid PRIMARY KEY, session_id uuid NOT NULL REFERENCES chat_sessions(id), created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 question text NOT NULL, answer text NOT NULL, sources jsonb NOT NULL, confidence double precision NOT NULL,
 generator text NOT NULL, feedback text CHECK(feedback IN ('positive','negative'))
);
CREATE INDEX chat_session_order ON chat_turns(session_id,created_at);
