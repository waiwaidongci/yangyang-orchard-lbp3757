from src.database import pool
from src.domain.contract import MIN_ROWS, normalize
from src.domain.digest import rows_sha256
from src.errors import Problem
from src.models import audit, datasets, leaves


def prepare(data):
    try:
        rows = normalize([row.model_dump() for row in data.rows])
    except ValueError as error:
        raise Problem(422, "invalid_observations", str(error)) from None
    if len(rows) < MIN_ROWS:
        raise Problem(422, "insufficient_rows", f"This project requires at least {MIN_ROWS} observations.")
    return rows, rows_sha256(rows)


def ingest(data, actor_id):
    rows, checksum = prepare(data)
    with pool.connection() as conn:
        leaves.lock(conn)
        # 撤过的叶片补传也不入算：补传的小片入批，但不作为可计票的观测。
        withdrawn = leaves.withdrawn(conn)
        rows = [row for row in rows if row["leaf"] not in withdrawn]
        if len(rows) < MIN_ROWS:
            raise Problem(422, "insufficient_rows",
                          "Without the withdrawn leaf this batch no longer meets the minimum observation count.")
        checksum = rows_sha256(rows)
        item, created = datasets.insert(conn, data.name, checksum, rows, actor_id)
        if item["checksum"] != checksum:
            raise Problem(409, "dataset_name_conflict", "That name already identifies different observations.")
        if created:
            audit.record(conn, actor_id, "dataset.ingested", item["id"], {"rows": len(rows), "checksum": checksum})
    return item


def detail(dataset_id):
    with pool.connection() as conn:
        record = datasets.retrieve(conn, dataset_id)
    if record is None:
        raise Problem(404, "dataset_missing", "Observation batch was not found.")
    return {**record, "preview": record["rows"][:5]}


def list_batches(limit, offset):
    with pool.connection() as conn:
        return datasets.latest(conn, limit, offset)
