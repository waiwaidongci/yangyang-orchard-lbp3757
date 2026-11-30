import json
import logging

from src.database import pool
from src.domain import algorithm, decision
from src.domain.contract import Parameters
from src.models import audit, datasets, runs


logger = logging.getLogger(__name__)


def report_for(dataset, parameters):
    """Compute the published report from a batch's current rows, or a failure reason."""
    parameters = Parameters.model_validate(parameters)
    result = algorithm.evaluate(dataset["rows"], parameters)
    records = result["records"]
    if not records or any(set(record) != set(records[0]) for record in records):
        raise ValueError("Calculation returned inconsistent output rows.")
    report = {
        "dataset_sha256": dataset["checksum"],
        "observations": dataset["row_count"],
        "dataset_revision": dataset["revision"],
        "metrics": result["metrics"],
        "diagnostics": result["diagnostics"],
        "handoff": decision.handoff(result),
        "artifact": {"columns": list(records[0]), "records": records},
    }
    json.dumps(report, allow_nan=False)
    return report


def process_one():
    with pool.connection() as conn:
        job = runs.claim(conn)
        if job is None:
            return False
        dataset = datasets.retrieve(conn, job["dataset_id"])
        if dataset["revision"] != job["dataset_revision"]:
            # 排队期间批次被撤样改写：回到队列，按余票重算。
            runs.replace_in_flight(conn, job["id"], dataset["revision"])
            return True
    report = None
    failure = None
    try:
        report = report_for(dataset, job["parameters"])
    except ValueError as error:
        failure = str(error)[:300]
    except Exception:
        logger.exception("Run %s failed", job["id"])
        failure = "Calculation failed. Review the runtime log and submit a new run."
    with pool.connection() as conn:
        saved = runs.finish(conn, job["id"], job["claim_token"], report, failure)
        if saved:
            audit.record(conn, job["created_by"], "run.failed" if failure else "run.succeeded", job["id"], {"attempt": job["attempts"]})
    return True
