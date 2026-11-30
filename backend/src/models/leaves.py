"""Leaf withdrawal ledger: one immutable entry per leaf."""
from psycopg.types.json import Jsonb


LEDGER_LOCK = 71929


def lock(conn):
    """Serialize ingestion against withdrawal so a re-upload cannot slip past the ledger."""
    conn.execute("SELECT pg_advisory_xact_lock(%s)", (LEDGER_LOCK,))


def withdrawn(conn):
    return {row["leaf"] for row in conn.execute("SELECT leaf FROM leaf_withdrawals")}


def find(conn, leaf):
    return conn.execute(
        """SELECT w.id, w.leaf, w.reason, w.affected_datasets, w.recounted_runs,
            w.subject_datasets, w.replacement_runs, w.created_at, u.username AS actor
        FROM leaf_withdrawals w LEFT JOIN users u ON u.id=w.actor_id WHERE w.leaf=%s""", (leaf,),
    ).fetchone()


def record(conn, leaf, reason, actor_id, affected_datasets, subject_datasets, replacement_runs):
    """Book the withdrawal once; a retry cannot deduct votes twice."""
    return conn.execute(
        """INSERT INTO leaf_withdrawals(leaf,reason,actor_id,affected_datasets,recounted_runs,
            subject_datasets,replacement_runs)
        VALUES (%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT(leaf) DO NOTHING RETURNING id""",
        (leaf, reason, actor_id, affected_datasets, len(replacement_runs),
         Jsonb([str(item) for item in subject_datasets]),
         Jsonb([str(item) for item in replacement_runs])),
    ).fetchone()


def recent(conn, limit):
    return conn.execute(
        """SELECT w.id, w.leaf, w.reason, w.affected_datasets, w.recounted_runs,
            w.subject_datasets, w.replacement_runs, w.created_at, u.username AS actor
        FROM leaf_withdrawals w LEFT JOIN users u ON u.id=w.actor_id
        ORDER BY w.id DESC LIMIT %s""", (limit,),
    ).fetchall()
