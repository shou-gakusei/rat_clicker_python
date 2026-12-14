"""Monte-Carlo / event-level drop-rate simulator for balance tuning.

This does not play the full game: it feeds attack events directly through the
real drop pipeline in ``main.rat.click(..., "merc", ...)`` and counts what
drops.  Inventory capacity is effectively unlimited so the numbers are raw
drop rates rather than "what fit in the bag" rates.

Usage (from the repository root):

    python tools/balance_sim.py                    # compare original vs v2
    python tools/balance_sim.py --events 500000    # more precise, slower
    python tools/balance_sim.py --config v2        # only the current balance.py

The script temporarily overrides balance.py constants in-process; it does not
modify any file.
"""

from __future__ import annotations

import argparse
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import balance  # noqa: E402
import main  # noqa: E402

ORIGINAL = {
    "ITEM_DROP_BASE_DENOM": 100,
    "LEGENDARY_DROP_DENOM": 150,
    "RARE_DROP_DENOM": 15,
    "MATERIAL_DROP_DENOM": 100,
    "MIN_EQUIPMENT_VALUE": 0,
    "LUCK_DROP_SCALE": 1500,
}
V2 = {
    "ITEM_DROP_BASE_DENOM": 50,
    "LEGENDARY_DROP_DENOM": 60,
    "RARE_DROP_DENOM": 9,
    "MATERIAL_DROP_DENOM": 50,
    "MIN_EQUIPMENT_VALUE": 1,
    "LUCK_DROP_SCALE": 1500,
}


def apply_config(cfg: dict[str, int]) -> None:
    for key, value in cfg.items():
        setattr(balance, key, value)


def run_scenario(
    name: str,
    *,
    events: int,
    events_per_sec: float,
    luck: int,
    full_demonic: bool,
    seed: int,
) -> dict:
    rng = random.Random(seed)
    p = main.player(rng=rng)
    r = main.rat(rng=rng)
    p.level = 100
    p.exp = 1
    p.inventory_size = 10**9
    p.luckpoints = luck
    p._crafting_unlocked = luck > 99
    p._talismans_unlocked = full_demonic
    p.refresh_unlocks()

    equipment: Counter[str] = Counter()
    materials: Counter[str] = Counter()
    necklaces: Counter[str] = Counter()

    for _ in range(events):
        r.click(p, "merc", 1, finalize=False)
        if full_demonic:
            # Simulate immediate talisman crafting so the necklace stage can
            # advance (the drop itself only uses the stage index).
            for it in list(p.inventory):
                if it.is_accessory:
                    idx = it.necklace_index
                    if idx is not None and 0 <= idx < 5 and p.slot.UpgradeSlot[idx] is None:
                        p.slot.UpgradeSlot[idx] = main.item(
                            "upgrade", main.TALISMAN_IDS[idx], 0, name=main.TALISMAN_NAMES[idx]
                        )
                        p.inventory.remove(it)
                    necklaces[it.name] += 1

    for it in p.inventory:
        if it.is_equipment:
            equipment[it.tier] += 1
        elif it.is_material:
            materials[it.name] += it.value

    total_eq = sum(equipment.values())
    total_mat = sum(materials.values())
    total_neck = sum(necklaces.values())
    hours = events / events_per_sec / 3600.0
    return {
        "name": name,
        "events": events,
        "events_per_sec": events_per_sec,
        "hours": hours,
        "equipment": equipment,
        "total_eq": total_eq,
        "materials": materials,
        "total_mat": total_mat,
        "necklaces": necklaces,
        "total_neck": total_neck,
    }


def per_hour(count: int, hours: float) -> float:
    return count / hours if hours else 0.0


def print_result(res: dict) -> None:
    eq = res["equipment"]
    total = res["total_eq"]
    rate_per_sec = total / res["events"] * res["events_per_sec"]
    print(f"\n[{res['name']}] events={res['events']}  events/s={res['events_per_sec']}  span={res['hours']:.2f} h")
    print(f"  equipment: {total}  ({rate_per_sec:.3f}/s, {per_hour(total, res['hours']):.0f}/h)")
    for tier in ("tier-magic", "tier-rare", "tier-legendary"):
        n = eq.get(tier, 0)
        share = (n / total * 100) if total else 0
        print(f"    {tier:16s}: {n:7d}  ({share:5.1f}% of items, {per_hour(n, res['hours']):6.0f}/h)")
    if total:
        print(
            f"    ETA first item={res['events'] / res['events_per_sec'] / total:.1f}s"
            f"  rare={res['events'] / res['events_per_sec'] / max(eq.get('tier-rare', 0), 1):.1f}s"
            f"  legendary={res['events'] / res['events_per_sec'] / max(eq.get('tier-legendary', 0), 1):.1f}s"
        )
    if res["total_mat"] or res["total_neck"]:
        print(
            f"  materials: {res['total_mat']}  ({per_hour(res['total_mat'], res['hours']):.0f}/h)"
            f"  {dict(res['materials'])}"
        )
        print(
            f"  necklaces: {res['total_neck']}  ({per_hour(res['total_neck'], res['hours']):.0f}/h)"
            f"  {dict(res['necklaces'])}"
        )


def main_cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=int, default=200_000)
    parser.add_argument("--seed", type=int, default=20261215)
    parser.add_argument("--config", choices=("both", "original", "v2"), default="both")
    args = parser.parse_args(argv)

    saved = {key: getattr(balance, key) for key in V2}
    configs: list[tuple[str, dict[str, int]]] = []
    if args.config in ("both", "original"):
        configs.append(("original 17yy", ORIGINAL))
    if args.config in ("both", "v2"):
        configs.append(("v2 balance", V2))

    for label, cfg in configs:
        apply_config(cfg)
        print(f"\n================ {label} ================")
        early = run_scenario(
            "early (luck 0, 3 events/s: 3 clicks/s)",
            events=min(args.events, 200_000),
            events_per_sec=3.0,
            luck=0,
            full_demonic=False,
            seed=args.seed,
        )
        print_result(early)
        t2 = run_scenario(
            "T2 click (luck 0, 33 events/s: 3 clicks/s x10 + 3 merc ticks/s)",
            events=min(args.events, 200_000),
            events_per_sec=33.0,
            luck=0,
            full_demonic=False,
            seed=args.seed + 1,
        )
        print_result(t2)
        endgame = run_scenario(
            "endgame (luck 1000, 33 events/s, full demonic, auto-craft talismans)",
            events=max(args.events, 200_000),
            events_per_sec=33.0,
            luck=1000,
            full_demonic=True,
            seed=args.seed + 2,
        )
        print_result(endgame)

    apply_config(saved)
    return 0


if __name__ == "__main__":
    raise SystemExit(main_cli())
