-- Two people who learn together. Ending the connection deletes the row, and with it
-- everything they shared: duels, answers in them, stakes.
CREATE TABLE pairs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    pack text NOT NULL,
    inviter bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    invitee bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    connected_at timestamptz NOT NULL,
    CHECK (inviter <> invitee)
);

-- The key allows one partner per person and pack, whoever invited whom.
CREATE TABLE pair_members (
    pack text NOT NULL,
    user_id bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    pair_id bigint NOT NULL REFERENCES pairs ON DELETE CASCADE,
    PRIMARY KEY (pack, user_id)
);
CREATE INDEX pair_members_pair ON pair_members (pair_id);

-- Open invitations only. One at a time for each sender.
CREATE TABLE invitations (
    pack text NOT NULL,
    sender bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    recipient bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    created_at timestamptz NOT NULL,
    PRIMARY KEY (pack, sender),
    CHECK (sender <> recipient)
);
CREATE INDEX invitations_recipient ON invitations (pack, recipient);

CREATE TABLE duels (
    id uuid PRIMARY KEY,
    pair_id bigint NOT NULL REFERENCES pairs ON DELETE CASCADE,
    kind text NOT NULL CHECK (kind IN ('words', 'voice')),
    challenger bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    status text NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'finished', 'expired')),
    -- Frozen, so that both get the same.
    tasks jsonb NOT NULL,
    created_at timestamptz NOT NULL,
    expires_at timestamptz NOT NULL,
    finished_at timestamptz,
    finished_on date, -- the learning day, which decides for which week it counts
    winner bigint REFERENCES users ON DELETE CASCADE, -- empty after a draw
    CHECK ((status = 'finished') = (finished_at IS NOT NULL AND finished_on IS NOT NULL)),
    CHECK (winner IS NULL OR status = 'finished')
);
CREATE UNIQUE INDEX duels_one_open ON duels (pair_id, kind) WHERE status = 'open';
CREATE INDEX duels_pair ON duels (pair_id, created_at DESC);

CREATE TABLE duel_players (
    duel_id uuid NOT NULL REFERENCES duels ON DELETE CASCADE,
    user_id bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    finished_at timestamptz,
    score integer,
    PRIMARY KEY (duel_id, user_id)
);

-- One row per task of a word duel, or per try of a pronunciation duel. Deliberately apart
-- from `answers`: a duel says nothing about when a word should come back.
CREATE TABLE duel_answers (
    duel_id uuid NOT NULL,
    user_id bigint NOT NULL,
    number integer NOT NULL CHECK (number >= 0),
    answer_id uuid NOT NULL,
    points integer NOT NULL CHECK (points >= 0),
    response jsonb NOT NULL,
    PRIMARY KEY (duel_id, user_id, number),
    UNIQUE (duel_id, user_id, answer_id),
    FOREIGN KEY (duel_id, user_id) REFERENCES duel_players ON DELETE CASCADE
);

CREATE TABLE stakes (
    pair_id bigint NOT NULL REFERENCES pairs ON DELETE CASCADE,
    week date NOT NULL, -- its Monday
    -- New with every change, so that nobody agrees to words they have not read.
    proposal uuid NOT NULL,
    proposed_by bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    what text NOT NULL CHECK (length(what) BETWEEN 1 AND 80),
    agreed_at timestamptz,
    PRIMARY KEY (pair_id, week)
);

-- For the weekly goal.
CREATE INDEX answers_day ON answers (user_id, pack, learning_day);
