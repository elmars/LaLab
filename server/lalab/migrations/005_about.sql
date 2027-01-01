-- What people have told about themselves. A row without a value means: no answer to give,
-- or not now, in which case the question comes back.
CREATE TABLE about (
    user_id bigint NOT NULL REFERENCES users ON DELETE CASCADE,
    pack text NOT NULL,
    key text NOT NULL,
    value text,
    pronoun text,
    ask_again timestamptz,
    answered_at timestamptz NOT NULL,
    PRIMARY KEY (user_id, pack, key)
);
