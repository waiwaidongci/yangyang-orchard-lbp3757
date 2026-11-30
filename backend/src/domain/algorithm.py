"""Register orchard leaf macro patches by brightness-invariant circular texture."""
from collections import Counter

from src.domain.contract import leaf_of
from src.domain.numeric import number


NEIGHBORS = ("nw", "n", "ne", "e", "se", "s", "sw", "w")
WIDTH = len(NEIGHBORS)
MASK = (1 << WIDTH) - 1


def describe(row, contrast_delta):
    center = row["center"]
    deltas = [row[direction] - center for direction in NEIGHBORS]
    bits = [int(delta >= contrast_delta) for delta in deltas]
    raw = sum(bit << pos for pos, bit in enumerate(bits))
    canonical = min((raw >> step) | ((raw << (WIDTH - step)) & MASK) for step in range(WIDTH))
    transitions = sum(bits[i] != bits[i - 1] for i in range(WIDTH))
    family = f"uniform-{sum(bits)}" if transitions <= 2 else "complex"
    return raw, canonical, transitions, family


def evaluate(rows, params):
    """Score evaluation patches against reference votes, one vote per leaf and code.

    Several reference shots of the same leaf that encode to the same rotation
    invariant code are one vote. A tested patch cannot borrow its own leaf's vote,
    so only votes from other leaves count as its support.
    """
    ballots = {}
    challenge = []
    for row in rows:
        raw, canonical, transitions, family = describe(row, params.contrast_delta)
        if row["reference"]:
            ballots.setdefault(canonical, set()).add(leaf_of(row))
        else:
            challenge.append((row, raw, canonical, transitions, family))
    inventory = Counter({code: len(leaves) for code, leaves in ballots.items()})
    reference_patches = sum(1 for row in rows if row["reference"])
    if reference_patches < 20 or len(challenge) < 8:
        raise ValueError("Mark at least 20 reference patches and eight evaluation patches.")
    records = []
    for row, raw, canonical, transitions, family in challenge:
        own = leaf_of(row)
        supporting = sorted(leaf for leaf in ballots.get(canonical, ()) if leaf != own)
        records.append({
            "id": row["id"], "leaf": own,
            "clockwise_code": raw, "rotation_invariant_code": canonical,
            "bit_transitions": transitions, "texture_family": family,
            "matching_reference_patches": len(supporting),
            "supporting_reference_leaves": supporting,
            "review": len(supporting) < 3,
        })
    return {
        "metrics": {
            "reference_match_share": number(sum(not row["review"] for row in records) / len(records)),
            "reference_texture_count": len(inventory),
            "challenge_patch_count": len(records),
        },
        "diagnostics": {
            "contrast_delta_gray_levels": params.contrast_delta, "neighbors_clockwise": list(NEIGHBORS),
            "lookup": {str(key): inventory[key] for key in sorted(inventory)},
            "reference_ballots": {str(key): sorted(ballots[key]) for key in sorted(ballots)},
            "review_below_reference_support": 3,
            "one_vote_per_leaf_and_code": True,
        },
        "records": records,
    }
