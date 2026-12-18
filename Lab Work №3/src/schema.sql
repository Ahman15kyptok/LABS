CREATE TABLE project (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name text NOT NULL
);

CREATE TABLE platform_version (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    platform text NOT NULL,
    version text NOT NULL,
    UNIQUE (platform, version)
);

CREATE TABLE plugin_version (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id bigint NOT NULL REFERENCES project (id),
    platform_version_id bigint NOT NULL REFERENCES platform_version (id),
    revision integer NOT NULL CHECK (revision > 0),
    source_code text NOT NULL,
    instruction text NOT NULL,
    UNIQUE (project_id, revision),
    UNIQUE (id, project_id)
);

CREATE TABLE control_example (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_id bigint NOT NULL REFERENCES project (id),
    name text NOT NULL,
    events jsonb NOT NULL,
    expected jsonb NOT NULL,
    comparison_rule text NOT NULL,
    UNIQUE (project_id, name),
    UNIQUE (id, project_id)
);

CREATE TABLE plugin_control_example (
    plugin_version_id bigint NOT NULL,
    control_example_id bigint NOT NULL,
    project_id bigint NOT NULL,
    PRIMARY KEY (plugin_version_id, control_example_id),
    FOREIGN KEY (plugin_version_id, project_id) REFERENCES plugin_version (id, project_id),
    FOREIGN KEY (control_example_id, project_id) REFERENCES control_example (id, project_id)
);

CREATE TABLE verification_run (
    id uuid PRIMARY KEY,
    plugin_version_id bigint NOT NULL,
    control_example_id bigint NOT NULL,
    requested_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    state text NOT NULL DEFAULT 'queued' CHECK (state IN ('queued', 'running', 'completed')),
    attempt_id uuid UNIQUE,
    claimed_until timestamptz,
    FOREIGN KEY (plugin_version_id, control_example_id)
        REFERENCES plugin_control_example (plugin_version_id, control_example_id),
    UNIQUE (id, attempt_id),
    CHECK (
        (state = 'queued' AND attempt_id IS NULL AND claimed_until IS NULL)
        OR (state = 'running' AND attempt_id IS NOT NULL AND claimed_until IS NOT NULL)
        OR (state = 'completed' AND attempt_id IS NOT NULL AND claimed_until IS NULL)
    )
);

CREATE TABLE verification_protocol (
    run_id uuid PRIMARY KEY,
    attempt_id uuid NOT NULL UNIQUE,
    result jsonb NOT NULL,
    FOREIGN KEY (run_id, attempt_id) REFERENCES verification_run (id, attempt_id)
);
