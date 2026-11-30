"""Sample observations for the documented workflow."""
import numpy as np


def observation(i, rng):
    center = int(rng.integers(85, 170))
    reference = int(i % 5 != 0)
    masks = ((1, 1, 1, 0, 0, 0, 0, 0), (1, 1, 0, 0, 0, 1, 0, 0), (0, 0, 0, 0, 0, 0, 0, 0))
    mask = masks[i % len(masks)]
    if not reference and i % 25 == 0:
        mask = (1, 0, 1, 0, 1, 0, 1, 0)
    rotation = int(rng.integers(0, 8))
    neighbors = [center + (16 if flag else -10) + int(rng.integers(-4, 5)) for flag in mask]
    neighbors = neighbors[rotation:] + neighbors[:rotation]
    return {"center": center, "reference": reference, **dict(zip(("nw", "n", "ne", "e", "se", "s", "sw", "w"), neighbors))}


def sample_rows():
    rng = np.random.default_rng(755)
    rows = []
    for i in range(180):
        fields = observation(i, rng)
        values = {key: value.item() if isinstance(value, np.generic) else value for key, value in fields.items()}
        rows.append({"id": f"orchard-lb-{i + 1:03d}", **values})
    return rows
