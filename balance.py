"""Balance tuning for the Rat Clicker recreation.

These are deliberate, centralized deviations from the original 17yy JS drop
rates.  Everything else about the drop pipeline (the luck factor, nested rolls,
the three checkboxes, the necklace stage order, the recipe economy) is kept.

The goal of the default "v2" tuning is to make equipment feel rewarding without
turning the game into an instant-loot simulator:

* Equipment arrives twice as often (2% base instead of 1% per attack event).
* Rare and legendary items are more attainable (1/9 and 1/60 of item rolls,
  instead of 1/15 and 1/150).
* Materials arrive about four times as often (2% second roll instead of 1%,
  combined with the doubled item frequency), so demonic crafting is not blocked
  behind hours of waiting.
* Dropped/crafted equipment always has at least 1 point of value (the original
  could roll a useless 0).

To restore the original 17yy rates exactly, set:

    ITEM_DROP_BASE_DENOM = 100
    LEGENDARY_DROP_DENOM = 150
    RARE_DROP_DENOM = 15
    MATERIAL_DROP_DENOM = 100
    MIN_EQUIPMENT_VALUE = 0
    LUCK_DROP_SCALE = 1500

The reasoning, resulting rates and simulation numbers are documented in
``docs/balance-notes.md``.  Keep this module dependency-free so both the
backend and the tests can import it.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Drop rates
# ---------------------------------------------------------------------------

# Equipment frequency per attack event:
#     p = 1 / ceil(ITEM_DROP_BASE_DENOM * q)
# where q = LUCK_DROP_SCALE / (LUCK_DROP_SCALE + effective_luck).
ITEM_DROP_BASE_DENOM = 50          # original: 100  (1% -> 2% at zero luck)

# Legendary roll per successful item roll:
#     p = 1 / ceil(LEGENDARY_DROP_DENOM * q)
LEGENDARY_DROP_DENOM = 60          # original: 150  (0.67% -> 1.67% per item at zero luck)

# Conditional rare roll after the legendary roll misses:
#     p = 1 / RARE_DROP_DENOM
RARE_DROP_DENOM = 9                # original: 15   (6.6% -> 10.9% per item at zero luck)

# Material roll (only when raw luck > 99 and the orange filter is on):
#     p = 1 / ceil(MATERIAL_DROP_DENOM * q), rolled after an item drop
MATERIAL_DROP_DENOM = 50           # original: 100  (1% -> 2% second roll)

# Highest rarity weight stays "magic" (the fallback); the three constants above
# determine the rare/legendary shares.  Set the original values to restore the
# exact 17yy distribution.

# ---------------------------------------------------------------------------
# Luck
# ---------------------------------------------------------------------------

# q = LUCK_DROP_SCALE / (LUCK_DROP_SCALE + effective_luck)
# effective_luck = luck, or 2*luck while the Wealth spell is active.
LUCK_DROP_SCALE = 1500             # original: 1500

# ---------------------------------------------------------------------------
# Item values
# ---------------------------------------------------------------------------

# Equipment (drops, legendary craft, demonic craft, legacy recipe API) never
# rolls below this value.  Original allowed 0, which made low-level drops
# useless (a 0-value weapon is even worse than being unarmed).
MIN_EQUIPMENT_VALUE = 1            # original: 0
