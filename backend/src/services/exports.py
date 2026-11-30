import csv
import io

from src.database import pool
from src.domain.contract import PRIMARY_OUTPUT, RESOURCE
from src.enums import Verdict
from src.errors import Problem
from src.models import reviews, runs


def publication(run_id):
    with pool.connection() as conn:
        run = runs.retrieve(conn, run_id)
        if run is None:
            raise Problem(404, "run_missing", "Run was not found.")
        # 撤样后重算的续发单：沿 supersedes 链找到最近一张已签收的原单。
        signed = reviews.retrieve(conn, run_id)
        ancestor, ancestor_id, steps = run, run_id, 1
        while signed is None and ancestor["supersedes"] is not None and steps < 64:
            ancestor = runs.retrieve(conn, ancestor["supersedes"])
            if ancestor is None:
                break
            ancestor_id = ancestor["id"]
            signed = reviews.retrieve(conn, ancestor_id)
            steps += 1
    if signed is None or signed["verdict"] != Verdict.APPROVE:
        raise Problem(409, "release_not_approved", "Publication requires reviewer approval.")
    if not run["report"]["handoff"]["eligible"]:
        # 过原门槛才续发：重算单必须仍达到交接门槛，否则按未通过处理。
        raise Problem(409, "gate_not_met", "The batch no longer meets the original handoff gate.")
    release_source = ancestor_id
    snapshot = signed["snapshot"] or {}
    return {
        "release_id": run_id,
        "resource": RESOURCE,
        "dataset_id": run["dataset_id"],
        "dataset_sha256": run["report"]["dataset_sha256"],
        "handoff": run["report"]["handoff"],
        "diagnostics": run["report"]["diagnostics"],
        "artifact": run["report"]["artifact"],
        "review": reviews.retrieve(conn, run_id),
        "acceptance": {
            "source_run_id": release_source,
            "verdict": snapshot.get("verdict"),
            "note": snapshot.get("note"),
            "handoff": snapshot.get("handoff"),
            "patch_count": len(snapshot.get("patches", [])),
            "patches": snapshot.get("patches", []),
            "superseded_by": run["superseded_by"],
        },
    }


def render_csv(release):
    artifact = release["artifact"]
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=artifact["columns"])
    writer.writeheader()
    for row in artifact["records"]:
        # Untrusted sample IDs and categories must not become spreadsheet formulas.
        safe = {
            key: "'" + value if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")) else value
            for key, value in row.items()
        }
        writer.writerow(safe)
    return buffer.getvalue()


def artifact_slice(run_id, mode, limit, offset):
    """Read a release's lineage and matching rows in their published order."""
    release = publication(run_id)
    artifact = release["artifact"]
    rows = artifact["records"]
    if mode == "review":
        rows = [row for row in rows if row["review"]]
    elif mode == "routine":
        rows = [row for row in rows if not row["review"]]
    return release, artifact["columns"], rows, rows[offset:offset + limit]


def view_metadata(release, total, offset):
    return {"run_id": release["release_id"], "dataset_sha256": release["dataset_sha256"],
            "action": release["handoff"]["action"], "total": total, "offset": offset}

def workflow_view(run_id, mode, limit, offset, selecting):
    """Project an approved encoding or calibrated representation onto a consumer schema."""
    release, columns, rows, page = artifact_slice(run_id, mode, limit, offset)
    requested = [field.strip() for field in selecting.split(",")] if selecting else columns
    if len(set(requested)) != len(requested) or any(field not in columns for field in requested):
        raise Problem(422, "unknown_projection_field", "Projection fields must be unique published columns.")
    selected = ["id", *(field for field in requested if field != "id")]
    return {**view_metadata(release, len(rows), offset), "columns": selected,
            "calibration": release["diagnostics"], "items": [{field: row[field] for field in selected} for row in page]}


GROUP_FIELD = 'texture_family'
QUANTITY_FIELD = None


def group_key(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def grouped_view(run_id, mode, limit, offset, selecting, group):
    """Group eligible records before an optional per-group page is selected."""
    release, _, candidates, _ = artifact_slice(run_id, mode, limit, offset)
    groups = {}
    for row in candidates:
        key = group_key(row[GROUP_FIELD])
        aggregate = groups.setdefault(key, {"count": 0, "review_count": 0})
        aggregate["count"] += 1
        aggregate["review_count"] += int(row["review"])
        if QUANTITY_FIELD:
            aggregate["quantity"] = aggregate.get("quantity", 0) + row[QUANTITY_FIELD]
    if QUANTITY_FIELD:
        for aggregate in groups.values():
            aggregate["quantity"] = round(aggregate["quantity"], 6)
    if group is not None and group not in groups:
        raise Problem(404, "handoff_group_missing", "No released records match that group and mode.")
    if group is None:
        view = workflow_view(run_id, mode, limit, offset, selecting)
    else:
        rows = [row for row in candidates if group_key(row[GROUP_FIELD]) == group]
        # Select after filtering by group so large groups still paginate correctly.
        template = workflow_view(run_id, mode, 1, 0, selecting)
        columns = template.get("columns")
        page = rows[offset:offset + limit]
        if columns:
            items = [{column: row[column] for column in columns} for row in page]
        elif "estimate_field" in template:
            items = [work_item(row) for row in page]
        else:
            items = page
        view = {**template, **view_metadata(release, len(rows), offset), "items": items}
    view.update(group_by=GROUP_FIELD, group_totals=groups, quantity_field=QUANTITY_FIELD,
                selected_group=group)
    return view
