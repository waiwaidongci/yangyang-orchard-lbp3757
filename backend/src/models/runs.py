from uuid import uuid4

from psycopg.types.json import Jsonb


SUMMARY = ("id, dataset_id, dataset_revision, parameters, state, attempts, created_at, "
           "finished_at, failure, supersedes, superseded_by")


def enqueue(conn, data, actor, key):
    params = Jsonb(data.parameters.model_dump())
    dataset = conn.execute("SELECT revision FROM datasets WHERE id=%s", (data.dataset_id,)).fetchone()
    created = conn.execute(
        f"""INSERT INTO runs(id,dataset_id,dataset_revision,parameters,created_by,request_key)
        VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT(created_by,request_key) DO NOTHING RETURNING {SUMMARY}""",
        (uuid4(), data.dataset_id, dataset["revision"], params, actor, key),
    ).fetchone()
    if created:
        return created, True
    existing = conn.execute(
        f"SELECT {SUMMARY} FROM runs WHERE created_by=%s AND request_key=%s", (actor, key),
    ).fetchone()
    return existing, False


def recount(conn, run, revision, report, failure):
    """Replace an unsigned order's result at the new revision, keeping its request key shape."""
    key = f"recount:{run['id']}:{revision}"
    state = "failed" if failure else "succeeded"
    created = conn.execute(
        f"""INSERT INTO runs(id,dataset_id,dataset_revision,parameters,created_by,request_key,supersedes,
            state,report,failure,finished_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,now()) ON CONFLICT(created_by,request_key) DO NOTHING
        RETURNING {SUMMARY}""",
        (uuid4(), run["dataset_id"], revision, Jsonb(run["parameters"]), run["created_by"], key, run["id"],
         state, None if report is None else Jsonb(report), failure),
    ).fetchone()
    if created:
        return created
    return conn.execute(
        f"SELECT {SUMMARY} FROM runs WHERE created_by=%s AND request_key=%s", (run["created_by"], key),
    ).fetchone()


def retire(conn, run_id, replacement_id):
    """A recount stands in for this order; it stops releasing and cannot be re-signed."""
    return conn.execute(
        "UPDATE runs SET superseded_by=%s WHERE id=%s AND superseded_by IS NULL RETURNING id",
        (replacement_id, run_id),
    ).fetchone()


def replace_in_flight(conn, run_id, revision):
    """An unfinished order re-reads the batch so it reckons on the remaining votes."""
    return conn.execute(
        """UPDATE runs SET dataset_revision=%s, attempts=0, claim_token=NULL, lease_until=NULL,
        state='queued', finished_at=NULL, failure=NULL, report=NULL
        WHERE id=%s AND superseded_by IS NULL AND state IN ('queued','running') RETURNING id""",
        (revision, run_id),
    ).fetchone()


def retrieve(conn, run_id, lock=False):
    statement = "SELECT * FROM runs WHERE id=%s FOR UPDATE" if lock else "SELECT * FROM runs WHERE id=%s"
    return conn.execute(statement, (run_id,)).fetchone()


def latest(conn, state, limit, offset):
    if state is None:
        query = f"SELECT {SUMMARY} FROM runs"
        args = ()
    else:
        query = f"SELECT {SUMMARY} FROM runs WHERE state=%s"
        args = (state,)
    return conn.execute(query + " ORDER BY created_at DESC,id DESC LIMIT %s OFFSET %s", (*args, limit, offset)).fetchall()


def claim(conn):
    job = conn.execute(
        """WITH candidate AS (
            SELECT id FROM runs
            WHERE state='queued' OR (state='running' AND lease_until<now() AND attempts<3)
            ORDER BY created_at,id FOR UPDATE SKIP LOCKED LIMIT 1
        ) UPDATE runs r SET state='running', attempts=r.attempts+1, claim_token=%s,
            lease_until=now()+interval '3 minutes'
        FROM candidate c WHERE r.id=c.id RETURNING r.*""", (uuid4(),),
    ).fetchone()
    if job is None:
        conn.execute(
            """UPDATE runs SET state='failed', failure='Worker lease expired three times.',
            finished_at=now(), claim_token=NULL, lease_until=NULL
            WHERE state='running' AND lease_until<now() AND attempts>=3"""
        )
    return job


def finish(conn, run_id, claim_token, report, failure):
    state = "failed" if failure else "succeeded"
    payload = Jsonb(report) if report is not None else None
    return conn.execute(
        """UPDATE runs SET state=%s, report=%s, failure=%s, finished_at=now(),
        lease_until=NULL, claim_token=NULL
        WHERE id=%s AND claim_token=%s AND state='running' RETURNING id""",
        (state, payload, failure, run_id, claim_token),
    ).fetchone()


def citing(conn, dataset_id):
    """Unretired orders over the batch, locked so recount decisions serialize."""
    return conn.execute(
        """SELECT id, dataset_id, state, dataset_revision, parameters, created_by
        FROM runs
        WHERE dataset_id=%s AND superseded_by IS NULL AND state IN ('succeeded','queued','running')
        ORDER BY created_at, id
        FOR UPDATE""", (dataset_id,),
    ).fetchall()
