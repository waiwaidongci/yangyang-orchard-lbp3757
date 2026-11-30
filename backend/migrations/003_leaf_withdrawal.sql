-- Leaf withdrawal ledger, batch revisions, order lineage for recounts, acceptance snapshots.
ALTER TABLE datasets DROP CONSTRAINT IF EXISTS datasets_row_count_check;
ALTER TABLE datasets ADD CONSTRAINT datasets_row_count_check CHECK (row_count BETWEEN 0 AND 5000);
ALTER TABLE datasets ADD COLUMN revision integer NOT NULL DEFAULT 0;

ALTER TABLE runs ADD COLUMN dataset_revision integer NOT NULL DEFAULT 0;
ALTER TABLE runs ADD COLUMN supersedes uuid REFERENCES runs(id);
ALTER TABLE runs ADD COLUMN superseded_by uuid REFERENCES runs(id);
CREATE INDEX runs_superseded ON runs (superseded_by) WHERE superseded_by IS NOT NULL;

ALTER TABLE reviews ADD COLUMN snapshot jsonb NOT NULL DEFAULT '{}'::jsonb;

CREATE TABLE leaf_withdrawals (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    leaf text NOT NULL UNIQUE,
    reason text CHECK (reason IS NULL OR char_length(reason) BETWEEN 1 AND 300),
    actor_id uuid REFERENCES users(id),
    affected_datasets integer NOT NULL DEFAULT 0,
    recounted_runs integer NOT NULL DEFAULT 0,
    subject_datasets jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(subject_datasets) = 'array'),
    replacement_runs jsonb NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(replacement_runs) = 'array'),
    created_at timestamptz NOT NULL DEFAULT now()
);
