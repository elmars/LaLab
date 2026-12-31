CREATE TABLE users (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    username text NOT NULL UNIQUE,
    created_at timestamptz NOT NULL DEFAULT now()
);

-- One memory state per person, item and skill.
CREATE TABLE item_state (
    user_id bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    pack text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('word', 'grammar')),
    item_id text NOT NULL,
    skill text NOT NULL CHECK (skill IN ('hear', 'read', 'say', 'write', 'use')),
    card jsonb NOT NULL,
    due timestamptz NOT NULL,
    introduced_on date NOT NULL,
    ever_correct boolean NOT NULL DEFAULT false,
    last_scheduled_on date,
    PRIMARY KEY (user_id, pack, kind, item_id, skill)
);
CREATE INDEX item_state_due ON item_state (user_id, pack, due);

CREATE TABLE sessions (
    id uuid PRIMARY KEY,
    user_id bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    pack text NOT NULL,
    learning_day date NOT NULL,
    created_at timestamptz NOT NULL,
    steps jsonb NOT NULL
);

-- Every finished exercise counts once, even if it arrives twice.
CREATE TABLE answers (
    answer_id uuid PRIMARY KEY,
    user_id bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    pack text NOT NULL,
    kind text NOT NULL,
    item_id text NOT NULL,
    skill text NOT NULL,
    exercise_id text,
    outcome text NOT NULL CHECK (outcome IN ('correct', 'corrected', 'wrong')),
    learning_day date NOT NULL,
    answered_at timestamptz NOT NULL,
    seq bigint GENERATED ALWAYS AS IDENTITY
);
CREATE INDEX answers_item ON answers (user_id, pack, kind, item_id, seq DESC);

-- Individual tries within a session.
CREATE TABLE attempts (
    answer_id uuid PRIMARY KEY,
    session_id uuid NOT NULL REFERENCES sessions ON DELETE CASCADE,
    step integer NOT NULL,
    round integer NOT NULL,
    final boolean NOT NULL,
    response jsonb NOT NULL
);
CREATE INDEX attempts_step ON attempts (session_id, step, round);

CREATE TABLE grammar_flags (
    user_id bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    pack text NOT NULL,
    grammar_id text NOT NULL,
    repeat_after_lesson integer NOT NULL,
    PRIMARY KEY (user_id, pack, grammar_id)
);

CREATE TABLE reports (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    user_id bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    pack text NOT NULL,
    kind text NOT NULL CHECK (kind IN ('content', 'pronunciation')),
    exercise_id text NOT NULL,
    note text NOT NULL DEFAULT '' CHECK (length(note) <= 500),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX reports_exercise ON reports (pack, kind, exercise_id);
