"""Withdraw a leaf: drop its gray values, retire its votes, recount every batch that quoted it."""
from src.cache import wake_worker
from src.database import pool
from src.enums import RunState
from src.models import audit, datasets, leaves, runs
from src.services.compute import report_for


def withdraw(leaf, reason, actor_id):
    with pool.connection() as conn:
        leaves.lock(conn)
        existing = leaves.find(conn, leaf)
        if existing is not None:
            # 撤样重试不重复扣票：同一叶片不再入账，原样返回首次记录。
            return existing
        touched = datasets.holding_leaf(conn, leaf)
        retired, replacements = [], []
        for record in touched:
            revision = datasets.strip_leaf(conn, record["id"], leaf)
            batch = datasets.retrieve(conn, record["id"], lock=True)
            for order in runs.citing(conn, record["id"]):
                if order["state"] == RunState.SUCCEEDED:
                    # 引用过这片叶的批次按余票重算；即使旧单已签收也重算，签收快照照原单保留。
                    report, failure = None, None
                    try:
                        report = report_for(batch, order["parameters"])
                    except ValueError as error:
                        failure = str(error)[:300]
                    replacement = runs.recount(conn, order, revision, report, failure)
                    if runs.retire(conn, order["id"], replacement["id"]):
                        retired.append(order["id"])
                        replacements.append(replacement["id"])
                elif runs.replace_in_flight(conn, order["id"], revision):
                    retired.append(order["id"])
        entry = leaves.record(conn, leaf, reason, actor_id, len(touched), retired, replacements)
        if entry is None:
            return leaves.find(conn, leaf)
        audit.record(conn, actor_id, "leaf.withdrawn", leaf, {
            "datasets": [str(record["id"]) for record in touched],
            "retired_runs": [str(item) for item in retired],
            "replacement_runs": [str(item) for item in replacements],
        })
        entry = leaves.find(conn, leaf)
    wake_worker()
    return entry


def listing(limit):
    with pool.connection() as conn:
        return leaves.recent(conn, limit)
