from uuid import uuid4

from psycopg.types.json import Jsonb

from src.domain.contract import leaf_of
from src.domain.digest import rows_sha256


SUMMARY = "id, name, checksum, row_count, revision, created_at"


def insert(conn, name, checksum, rows, actor_id):
    created = conn.execute(
        f"INSERT INTO datasets(id,name,checksum,rows,row_count,created_by) "
        f"VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT(name) DO NOTHING RETURNING {SUMMARY}",
        (uuid4(), name, checksum, Jsonb(rows), len(rows), actor_id),
    ).fetchone()
    if created:
        return created, True
    return conn.execute(f"SELECT {SUMMARY} FROM datasets WHERE name=%s", (name,)).fetchone(), False


def retrieve(conn, dataset_id, lock=False):
    statement = "SELECT * FROM datasets WHERE id=%s FOR UPDATE" if lock else "SELECT * FROM datasets WHERE id=%s"
    return conn.execute(statement, (dataset_id,)).fetchone()


def latest(conn, limit, offset):
    return conn.execute(
        f"SELECT {SUMMARY} FROM datasets ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s",
        (limit, offset),
    ).fetchall()


def holding_leaf(conn, leaf):
    """Batches holding any patch of this leaf, ordered for a stable lock order.

    Rows saved before leaves were named carry no `leaf`; for those the patch id
    stands in as its own leaf, so the id is matched as well.
    """
    return conn.execute(
        """SELECT id, revision FROM datasets
        WHERE EXISTS (
            SELECT 1 FROM jsonb_array_elements(rows) AS patch
            WHERE coalesce(patch->>'leaf', patch->>'id') = %s
        )
        ORDER BY id""", (leaf,),
    ).fetchall()


def strip_leaf(conn, dataset_id, leaf):
    """Drop a leaf's patches and gray values in place; the revision marks the edit."""
    record = conn.execute(
        "SELECT rows, revision FROM datasets WHERE id=%s", (dataset_id,),
    ).fetchone()
    kept = [row for row in record["rows"] if leaf_of(row) != leaf]
    revision = record["revision"]
    if len(kept) != len(record["rows"]):
        revision += 1
        conn.execute(
            "UPDATE datasets SET rows=%s, row_count=%s, checksum=%s, revision=%s WHERE id=%s",
            (Jsonb(kept), len(kept), rows_sha256(kept), revision, dataset_id),
        )
    return revision
