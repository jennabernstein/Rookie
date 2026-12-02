-- The coach's usage caps and answer log.

-- One row per visitor per day (Pacific time, when Gemini's free quota resets).
CREATE TABLE coach_usage (
    day      date    NOT NULL,
    visitor  text    NOT NULL,            -- a keyed hash of the IP, never the IP itself
    answers  integer NOT NULL DEFAULT 0,
    PRIMARY KEY (day, visitor)
);

-- Every question the coach answered, for spotting bad answers and writing new evals.
CREATE TABLE coach_log (
    id        bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    asked_at  timestamptz NOT NULL DEFAULT now(),
    visitor   text NOT NULL,
    mode      text NOT NULL,              -- rookie | pro
    player_a  text,
    player_b  text,
    question  text NOT NULL,
    answer    text NOT NULL,
    source    text NOT NULL,              -- the Gemini model, 'template' or 'limit'
    rejected  integer NOT NULL DEFAULT 0, -- models that failed or whose answer the number check threw out
    ms        integer NOT NULL
);
CREATE INDEX coach_log_asked_at ON coach_log (asked_at DESC);
