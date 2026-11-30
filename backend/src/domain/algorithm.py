"""Register orchard leaf macro patches by brightness-invariant circular texture."""
from collections import Counter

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
    inventory = Counter()
    challenge = []
    for row in rows:
        raw, canonical, transitions, family = describe(row, params.contrast_delta)
        if row["reference"]:
            inventory[canonical] += 1
        else:
            challenge.append((row["id"], raw, canonical, transitions, family))
    if sum(inventory.values()) < 20 or len(challenge) < 8:
        raise ValueError("Mark at least 20 reference patches and eight evaluation patches.")
    records = []
    for ident, raw, canonical, transitions, family in challenge:
        support = inventory[canonical]
        records.append({
            "id": ident, "clockwise_code": raw, "rotation_invariant_code": canonical,
            "bit_transitions": transitions, "texture_family": family,
            "matching_reference_patches": support, "review": support < 3,
        })
    return {
        "metrics": {
            "reference_match_share": number(sum(row["matching_reference_patches"] >= 3 for row in records) / len(records)),
            "reference_texture_count": len(inventory),
            "challenge_patch_count": len(records),
        },
        "diagnostics": {
            "contrast_delta_gray_levels": params.contrast_delta, "neighbors_clockwise": list(NEIGHBORS),
            "lookup": {str(key): inventory[key] for key in sorted(inventory)},
            "review_below_reference_support": 3,
        },
        "records": records,
    }
