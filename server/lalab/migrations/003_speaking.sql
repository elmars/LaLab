-- Time spent learning. A visit reports its own total, so a report that arrives twice counts once.
CREATE TABLE study_time (
    visit uuid NOT NULL,
    learning_day date NOT NULL,
    user_id bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    seconds integer NOT NULL CHECK (seconds >= 0),
    PRIMARY KEY (visit, learning_day)
);
CREATE INDEX study_time_day ON study_time (user_id, learning_day);

-- What the synthetic voice has said already. Saves asking for it again.
CREATE TABLE voice_cache (
    key text PRIMARY KEY,
    audio bytea NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);

-- Verdicts on somebody's pronunciation. The recordings themselves are never stored.
CREATE TABLE speech_results (
    id uuid PRIMARY KEY,
    user_id bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    pack text NOT NULL,
    item text NOT NULL,
    verdict text NOT NULL,
    score real,
    feature text,
    disputed boolean NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL
);
CREATE INDEX speech_results_item ON speech_results (user_id, pack, item, created_at DESC);
CREATE INDEX speech_results_feature ON speech_results (pack, feature) WHERE feature IS NOT NULL;
