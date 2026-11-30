"""Handoff criterion for 果园叶片纹理抽查."""


RULE = {"metric": 'reference_match_share', "operator": '>=', "threshold": 0.65,
        "success_action": 'release_orchard_texture_register', "fallback_action": 'expand_leaf_reference_patches'}


def handoff(result):
    value = result["metrics"][RULE["metric"]]
    eligible = value >= RULE["threshold"]
    return {
        **RULE, "observed": value, "eligible": eligible,
        "action": RULE["success_action"] if eligible else RULE["fallback_action"],
        "review_ids": [row["id"] for row in result["records"] if row["review"]],
    }
