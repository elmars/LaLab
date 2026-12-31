-- Seconds of recordings sent to the speech service, for the monthly limit.
CREATE TABLE speech_usage (
    month timestamptz PRIMARY KEY,
    seconds double precision NOT NULL
);
