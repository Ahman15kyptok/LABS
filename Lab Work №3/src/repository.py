from uuid import UUID, uuid4

from sqlalchemy import Engine, text

from .models import CheckJob, CheckRequest, CheckView, ReportSubmission


class ProjectRepository:
    def __init__(self, engine: Engine):
        self.engine = engine

    def enqueue(self, run_id: UUID, request: CheckRequest) -> bool:
        with self.engine.begin() as conn:
            saved_id = conn.execute(text("""
                INSERT INTO verification_run (id, plugin_version_id, control_example_id)
                SELECT :run_id, plugin_version_id, control_example_id
                FROM plugin_control_example
                WHERE plugin_version_id = :plugin_version_id
                  AND control_example_id = :control_example_id
                RETURNING id
            """), {"run_id": run_id, **request.model_dump()}).scalar_one_or_none()
        return saved_id is not None

    def claim_next(self, lease_seconds: int) -> CheckJob | None:
        with self.engine.begin() as conn:
            row = conn.execute(text("""
                WITH candidate AS (
                    SELECT id FROM verification_run
                    WHERE state = 'queued'
                       OR (state = 'running' AND claimed_until <= clock_timestamp())
                    ORDER BY requested_at, id
                    LIMIT 1
                    FOR UPDATE SKIP LOCKED
                ), claimed AS (
                    UPDATE verification_run AS run
                    SET state = 'running', attempt_id = :attempt_id,
                        claimed_until = clock_timestamp() + :lease_seconds * interval '1 second'
                    FROM candidate WHERE run.id = candidate.id
                    RETURNING run.*
                )
                SELECT run.id AS run_id, run.attempt_id, run.plugin_version_id, run.control_example_id,
                       version.version AS platform_version, plugin.source_code,
                       example.events, example.expected, example.comparison_rule
                FROM claimed AS run
                JOIN plugin_version AS plugin ON plugin.id = run.plugin_version_id
                JOIN platform_version AS version ON version.id = plugin.platform_version_id
                JOIN control_example AS example ON example.id = run.control_example_id
            """), {"attempt_id": uuid4(), "lease_seconds": lease_seconds}).mappings().one_or_none()
            return CheckJob.model_validate(row) if row is not None else None

    def save_protocol(self, run_id: UUID, submission: ReportSubmission) -> bool:
        params = {
            "run_id": run_id,
            "attempt_id": submission.attempt_id,
            "result": submission.protocol.model_dump_json(),
        }
        with self.engine.begin() as conn:
            updated = conn.execute(text("""
                UPDATE verification_run
                SET state = 'completed', claimed_until = NULL
                WHERE id = :run_id AND attempt_id = :attempt_id
                  AND state = 'running' AND claimed_until > clock_timestamp()
                RETURNING id
            """), params).scalar_one_or_none()
            if updated is not None:
                conn.execute(text("""
                    INSERT INTO verification_protocol (run_id, attempt_id, result)
                    VALUES (:run_id, :attempt_id, CAST(:result AS jsonb))
                """), params)
                return True
            return bool(conn.execute(text("""
                SELECT 1 FROM verification_protocol
                WHERE run_id = :run_id AND attempt_id = :attempt_id
                  AND result = CAST(:result AS jsonb)
            """), params).scalar_one_or_none())

    def get_check(self, run_id: UUID) -> CheckView | None:
        with self.engine.connect() as conn:
            row = conn.execute(text("""
                SELECT run.id AS run_id, run.state, protocol.result AS protocol
                FROM verification_run AS run
                LEFT JOIN verification_protocol AS protocol ON protocol.run_id = run.id
                WHERE run.id = :run_id
            """), {"run_id": run_id}).mappings().one_or_none()
        return CheckView.model_validate(row) if row is not None else None
