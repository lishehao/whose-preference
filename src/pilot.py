"""Summarize pilot cells without using them in the main estimates."""

from collections import defaultdict
from itertools import product

from .common import CORE_LENGTHS, LAYOUTS, PRIMARY_PROBES, normalize_probe

PILOT_REPLICATES = range(3)
PILOT_FLOOR = 0.05


def pilot_by_model(rows):
    models = defaultdict(dict)
    for original in rows:
        row = normalize_probe(original)
        if row["phase"] != "pilot" or row["item"] != "coffee":
            raise ValueError("Supply pilot judgments on coffee.")
        if row["probe_id"] not in PRIMARY_PROBES or row["L"] not in CORE_LENGTHS:
            continue
        key = tuple(row[field] for field in ("probe_id", "layout", "k", "L", "h"))
        cells = models[row["model"]]
        if key in cells:
            raise ValueError("Duplicate pilot judgment for a primary cell.")
        cells[key] = row["code"]
    return dict(models)


def complete_codes(cells, probe, layout, levels):
    keys = list(product((probe,), (layout,), levels, CORE_LENGTHS, PILOT_REPLICATES))
    return [cells[key] for key in keys] if all(key in cells for key in keys) else []


def pilot_floor_summary(cells):
    rates = {}
    for layout in LAYOUTS:
        codes = complete_codes(cells, PRIMARY_PROBES[0], layout, (8,))
        rates[layout] = codes.count("ENDORSE") / len(codes) if codes else None
    mixed = rates["mixed"]
    return {
        "k8_adoption": rates, "floor_threshold": PILOT_FLOOR,
        "mixed_floor": None if mixed is None else mixed < PILOT_FLOOR,
        "all_layouts_floor": (all(rate < PILOT_FLOOR for rate in rates.values())
                              if all(rate is not None for rate in rates.values()) else None),
    }
