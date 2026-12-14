"""Behavior tests for the standalone Rat Clicker backend.

Run with either:
    py -3.13 -m pytest tests -q
    py -3.13 -m unittest discover -s tests -v
"""

from __future__ import annotations

import math
import random
import tempfile
import unittest
from pathlib import Path

import main


class ZeroRNG:
    """All random() calls return 0.0 -> rnd(1, n) == 1, every roll(n) misses."""

    def random(self) -> float:
        return 0.0


class LuckyRNG:
    """All random() calls return ~1 -> rnd(1, n) == n, every roll(n) hits."""

    def random(self) -> float:
        return 0.999999


class SequenceRNG:
    def __init__(self, values):
        self.values = list(values)
        self.index = 0

    def random(self) -> float:
        value = self.values[self.index % len(self.values)]
        self.index += 1
        return value


def make_equipment(equip_type: str, tier: str, value: int) -> main.item:
    slot = main.SLOT_INDEX_BY_EQUIP_TYPE[equip_type]
    rarity = main.TIER_TO_RARITY[tier]
    return main.item("equipment", f"{rarity}1{slot}", value, tier=tier, name=equip_type)


def equip(p: main.player, equip_type: str, tier: str, value: int) -> main.item:
    it = make_equipment(equip_type, tier, value)
    slot = main.SLOT_INDEX_BY_EQUIP_TYPE[equip_type]
    p.slot.EquipmentSlot[slot][1] = it
    p._touch_equipment()
    p.refresh_unlocks()
    return it


def equip_all_demonic(p: main.player, value: int = 10) -> None:
    for equip_type in ("Weapon", "Armor", "Helmet", "Staff", "Gloves"):
        equip(p, equip_type, "tier-demonic", value)


def material(name: str, count: int = 1) -> main.item:
    return main.item("materials", main.MATERIAL_ID[name], count, name=name)


def necklace(index: int = 0) -> main.item:
    return main.item(
        "accessory",
        f"03{index}",
        140,
        tier="tier-unique",
        name=main.NECKLACE_NAMES[index],
    )


def put_cube(p: main.player, *items: main.item) -> None:
    p._write_cube(items)
    p._touch_cube()


class LevelAndPointTests(unittest.TestCase):
    def test_level_is_floor_exp_to_032(self):
        p = main.player()
        self.assertEqual(p.level, 1)
        for exp, expected in [(1, 1), (8, 1), (9, 2), (1333, 9), (1334, 10), (10**6, 83)]:
            self.assertEqual(p.level_for_exp(exp), expected, exp)
        p.gain_exp(9)
        self.assertEqual(p.level, 2)
        self.assertEqual(p.exp, 9)
        self.assertAlmostEqual(p.exp_progress, 9**0.32 - 2, places=6)
        p.gain_exp(1334 - 9)
        self.assertEqual(p.level, 10)
        self.assertIn("老鼠变得更加强大了", p.logs.LogList[-1])

    def test_points_are_floor_level_over_three_minus_allocated(self):
        p = main.player()
        p.level = 9  # 3 points
        self.assertEqual(p.points, 3)
        self.assertTrue(p.add_point("attack"))
        self.assertTrue(p.add_point("defend"))
        self.assertTrue(p.add_point("magic"))
        self.assertEqual(p.points, 0)
        self.assertFalse(p.add_point("luck"))
        self.assertEqual((p.dmgpoints, p.defpoints, p.magicpoints, p.luckpoints), (1, 1, 1, 0))
        self.assertEqual(p.dmg, 1 + 1)  # no weapon -> base 1
        self.assertEqual(p.defence, 1)
        self.assertEqual(p.magic, 1)

    def test_reset_points_cost_and_return(self):
        p = main.player()
        p.level = 9
        p.add_point("attack")
        p.add_point("magic")
        p.gold = 99_999
        self.assertFalse(p.reset_points())
        p.gold = 100_000
        self.assertTrue(p.reset_points())
        self.assertEqual(p.gold, 0)
        self.assertEqual(p.allocated_points, 0)
        self.assertEqual(p.points, 3)


class CombatTests(unittest.TestCase):
    def test_first_click_and_damage_formula(self):
        p = main.player(rng=ZeroRNG())
        r = main.rat(rng=ZeroRNG())
        r.click(p)
        self.assertAlmostEqual(p.hp, 100 - (1 + 1 / 10 / 200))
        self.assertEqual(p.exp, 2)  # dmg 1 + value 1
        self.assertEqual(p.gold, 0)  # ZeroRNG -> round(0 * dmg)
        self.assertEqual(p.level, 1)

    def test_defense_reduces_damage_and_never_zero(self):
        p = main.player(rng=ZeroRNG())
        r = main.rat(rng=ZeroRNG())
        equip(p, "Armor", "tier-magic", 100)
        equip(p, "Helmet", "tier-magic", 100)
        self.assertEqual(p.defence, 200)
        before = p.hp
        r.click(p)
        expected = 1 - 200 / (200 + 100) + 1 / 10 / 200
        self.assertAlmostEqual(before - p.hp, expected)

    def test_agility_talisman_makes_ten_attacks(self):
        p = main.player(rng=ZeroRNG())
        r = main.rat(rng=ZeroRNG())
        p.level = 100
        p.exp = int(p.exp_for_level(100)) + 1
        p.slot.UpgradeSlot[1] = main.item("upgrade", "142", 0, name=main.TALISMAN_NAMES[1])
        before_exp = p.exp
        r.click(p)
        self.assertEqual(p.exp - before_exp, 20)  # 10 * (1 + 1)
        self.assertAlmostEqual(p.hp, 100 - 10 * (1 + 100 / 10 / 200))

    def test_t2_uses_pre_click_level_for_all_ten_attacks(self):
        # B38: original recomputes level only after the click loop.  Even
        # though the first attack levels the player up (exp 8 -> 10), all ten
        # attacks and their damage use the pre-click level 1.
        p = main.player(rng=ZeroRNG())
        r = main.rat(rng=ZeroRNG())
        p.exp = 8
        p.slot.UpgradeSlot[1] = main.item(
            "upgrade", "142", 0, name=main.TALISMAN_NAMES[1]
        )
        r.click(p)
        self.assertAlmostEqual(p.hp, 100 - 10 * (1 + 1 / 2000))
        self.assertEqual(p.exp, 28)
        self.assertEqual(p.level, 2)  # recomputed after the whole click
        p.update()
        self.assertEqual(p.level, 2)

    def test_death_wipes_gold_and_blocks_until_healed(self):
        p = main.player(rng=ZeroRNG())
        r = main.rat(rng=ZeroRNG())
        p.hp = 1.1
        p.gold = 12345
        r.click(p, now=10.0)
        self.assertEqual(p.hp, 1.0)
        self.assertEqual(p.gold, 0)
        self.assertIn("你已经被击倒了", p.logs.LogList[-1])
        # Clicking at 1 HP is blocked (the original disables the rat button).
        r.click(p, now=11.0)
        self.assertEqual(p.hp, 1.0)
        # Heal tick +1 HP, after which clicking works again.
        p._next_heal = 12.0
        r.tick(p, now=12.0)
        self.assertEqual(p.hp, 2.0)
        r.click(p, now=13.0)
        self.assertLess(p.hp, 2.0)

    def test_heal_is_one_hp_every_three_seconds(self):
        p = main.player(rng=ZeroRNG())
        r = main.rat(rng=ZeroRNG())
        p.hp = 50.0
        p._sync_timers(now=100.0)
        r.tick(p, now=102.9)
        self.assertEqual(p.hp, 50.0)
        r.tick(p, now=103.0)
        self.assertEqual(p.hp, 51.0)
        r.tick(p, now=106.0)
        self.assertEqual(p.hp, 52.0)

    def test_exp_gold_with_enchant(self):
        p = main.player(rng=ZeroRNG())
        r = main.rat(rng=ZeroRNG())
        equip(p, "Weapon", "tier-magic", 10)
        p.enchant_until = 100.0
        p.prestige = 5
        r.click(p, now=50.0)
        # click exp: (10*3) + 1 + 5*10 = 81; gold: round(rand*30)+round(rand*1)=0
        self.assertEqual(p.exp, 81)

    def test_freeze_blocks_damage(self):
        p = main.player(rng=ZeroRNG())
        r = main.rat(rng=ZeroRNG())
        p.freeze_until = 100.0
        r.click(p, now=50.0)
        self.assertEqual(p.hp, 100.0)
        self.assertEqual(p.exp, 2)


class DropTests(unittest.TestCase):
    def test_default_balance_tuning(self):
        # Lock the v2 balance defaults; update these together with balance.py
        # if you intentionally re-tune the game.
        self.assertEqual(main.balance.ITEM_DROP_BASE_DENOM, 50)
        self.assertEqual(main.balance.LEGENDARY_DROP_DENOM, 60)
        self.assertEqual(main.balance.RARE_DROP_DENOM, 9)
        self.assertEqual(main.balance.MATERIAL_DROP_DENOM, 50)
        self.assertEqual(main.balance.MIN_EQUIPMENT_VALUE, 1)
        self.assertEqual(main.balance.LUCK_DROP_SCALE, 1500)

    def test_drop_targets_follow_luck_factor(self):
        # luck 0: q = 1
        self.assertEqual(main.rat._item_drop_target(1.0), 50)
        self.assertEqual(main.rat._legendary_drop_target(1.0), 60)
        self.assertEqual(main.rat._material_drop_target(1.0), 50)
        # luck 100: q = 1500/1600 = 0.9375
        q = 1500 / 1600
        self.assertEqual(main.rat._item_drop_target(q), math.ceil(50 * q))
        self.assertEqual(main.rat._item_drop_target(q), 47)
        self.assertEqual(main.rat._legendary_drop_target(q), 57)
        self.assertEqual(main.rat._material_drop_target(q), 47)
        # luck 1000: q = 1500/2500 = 0.6
        q = 0.6
        self.assertEqual(main.rat._item_drop_target(q), 30)
        self.assertEqual(main.rat._legendary_drop_target(q), 36)
        self.assertEqual(main.rat._material_drop_target(q), 30)

    def test_dropped_equipment_value_is_at_least_one(self):
        p = main.player()
        p.level = 1
        # ZeroRNG: magic Armor would roll 0; v2 balance clamps it to 1.
        armor = main.rat(rng=ZeroRNG())._roll_equipment(p, 1.0)
        self.assertEqual((armor.name, armor.value), ("Armor", 1))
        # Helmet halves a 0 roll -> still clamped to 1.
        helmet = main.rat(rng=SequenceRNG([0.0, 0.0, 0.5, 0.0]))._roll_equipment(p, 1.0)
        self.assertEqual((helmet.name, helmet.value), ("Helmet", 1))

    def test_no_drop_with_zero_rng(self):
        p = main.player(rng=ZeroRNG())
        r = main.rat(rng=ZeroRNG())
        r.click(p)
        self.assertEqual(p.inventory, [])
        self.assertEqual((p.potions, p.manapotions), (0, 0))

    def test_lucky_rng_drops_potions_and_legendary_equipment(self):
        p = main.player(rng=LuckyRNG())
        r = main.rat(rng=LuckyRNG())
        r.click(p)
        self.assertEqual(p.potions, 1)
        self.assertEqual(p.manapotions, 1)
        self.assertEqual(len(p.inventory), 1)
        dropped = p.inventory[0]
        self.assertEqual(dropped.tier, "tier-legendary")
        self.assertEqual(dropped.name, "Gloves")
        # Level 1 legendary: floor(rnd(1.5, 3)) with random ~1 -> 3.
        self.assertEqual(dropped.value, 3)
        self.assertEqual(dropped.id, "314")

    def test_rare_and_magic_filters(self):
        # Orange unchecked -> legendary roll falls through; yellow checked -> rare.
        p = main.player(rng=LuckyRNG())
        r = main.rat(rng=LuckyRNG())
        p.loot_filters["legendary"] = False
        r.click(p)
        self.assertEqual(len(p.inventory), 1)
        self.assertEqual(p.inventory[0].tier, "tier-rare")

        # Yellow also unchecked -> magic.
        p2 = main.player(rng=LuckyRNG())
        r2 = main.rat(rng=LuckyRNG())
        p2.loot_filters["legendary"] = False
        p2.loot_filters["rare"] = False
        r2.click(p2)
        self.assertEqual(len(p2.inventory), 1)
        self.assertEqual(p2.inventory[0].tier, "tier-magic")

        # Blue unchecked and higher tiers unchecked -> no equipment at all.
        p3 = main.player(rng=LuckyRNG())
        r3 = main.rat(rng=LuckyRNG())
        for key in ("legendary", "rare", "magic"):
            p3.loot_filters[key] = False
        r3.click(p3)
        self.assertEqual(p3.inventory, [])

    def test_material_and_necklace_drops_after_luck_100(self):
        p = main.player(rng=LuckyRNG())
        r = main.rat(rng=LuckyRNG())
        p._crafting_unlocked = True
        p._talismans_unlocked = True
        p.luckpoints = 100
        r.click(p)
        names = sorted(it.name for it in p.inventory)
        self.assertEqual(names, ["Crystal", "Gloves", "Ruby necklace"])
        ruby = next(it for it in p.inventory if it.name == "Ruby necklace")
        self.assertEqual(ruby.type, "accessory")
        self.assertEqual(ruby.tier, "tier-unique")
        self.assertEqual(ruby.value, 140)

    def test_necklace_unique_check_and_sequence(self):
        p = main.player(rng=LuckyRNG())
        r = main.rat(rng=LuckyRNG())
        p._crafting_unlocked = True
        p._talismans_unlocked = True
        p.luckpoints = 100
        r.click(p)
        # Second lucky click must not add a second Ruby necklace.
        r.click(p)
        rubies = [it for it in p.inventory if it.name == "Ruby necklace"]
        self.assertEqual(len(rubies), 1)

        # With one talisman, the next necklace is Silver.
        p.slot.UpgradeSlot[0] = main.item("upgrade", "141", 0, name=main.TALISMAN_NAMES[0])
        p.inventory = [it for it in p.inventory if it.type != "accessory"]
        p._touch_inventory()
        r.click(p)
        self.assertEqual(
            len([it for it in p.inventory if it.name == "Silver necklace"]), 1
        )

    def test_equipment_value_formulas(self):
        p = main.player()
        p.level = 100
        r = main.rat(rng=ZeroRNG())
        # Magic: rnd(50, 100) with 0 -> 50; Helmet halves.
        it = r._roll_equipment(p, 1.0)
        # ZeroRNG: legendary roll fails, rare roll fails, magic chosen;
        # type rnd(1,5) -> 1 = Armor; value rnd(50,100) -> 50.
        self.assertEqual((it.tier, it.name, it.value), ("tier-magic", "Armor", 50))

        r2 = main.rat(rng=LuckyRNG())
        it2 = r2._roll_equipment(p, 1.0)
        # Lucky: legendary, type 5 = Gloves, rnd(150,300) -> 300.
        self.assertEqual((it2.tier, it2.name, it2.value), ("tier-legendary", "Gloves", 300))

    def test_no_empty_necklace_item_when_no_stage_matches(self):
        # B1: the original's loose "itype != 0" check means no blank item is
        # created when no necklace stage matched; neither does this port.
        p = main.player(rng=ZeroRNG())
        p._talismans_unlocked = True
        p.luckpoints = 100
        # Outer 1/2 hits, then all five candidate stage rolls miss.
        r = main.rat(rng=SequenceRNG([0.6, 0.0, 0.0, 0.0, 0.0, 0.0]))
        r._drop_necklace(p)
        self.assertEqual(p.inventory, [])
        self.assertNotIn("背包已满", p.logs.LogList)

    def test_blue_unchecked_skips_only_the_item_not_remaining_t2_attacks(self):
        # B3: the original aborted the whole clk() when blue was unchecked and
        # the tier fell through to magic.  This port skips just that item.
        p = main.player(rng=LuckyRNG())
        r = main.rat(rng=LuckyRNG())
        p.slot.UpgradeSlot[1] = main.item(
            "upgrade", "142", 0, name=main.TALISMAN_NAMES[1]
        )
        for key in ("legendary", "rare", "magic"):
            p.loot_filters[key] = False
        r.click(p)
        self.assertEqual(p.inventory, [])
        self.assertEqual(p.potions, 10)  # all 10 attacks still rolled potions
        self.assertEqual(p.manapotions, 10)
        self.assertEqual(p.exp, 20)
        self.assertAlmostEqual(p.hp, 100 - 10 * (1 + 1 / 2000))


class InventoryAndEquipmentTests(unittest.TestCase):
    def test_equip_swap_unequip(self):
        p = main.player()
        w1 = make_equipment("Weapon", "tier-rare", 20)
        w2 = make_equipment("Weapon", "tier-legendary", 50)
        p.add_item(w1)
        p.add_item(w2)
        self.assertTrue(p.equip(w1))
        self.assertIs(p.weapon, w1)
        self.assertEqual(p.dmg, 20)
        self.assertEqual(p.inventory, [w2])
        # Equipping the second swaps the first back to the inventory.
        self.assertTrue(p.equip(w2))
        self.assertIs(p.weapon, w2)
        self.assertEqual(p.dmg, 50)
        self.assertIn(w1, p.inventory)
        # Unequip returns it to inventory.
        self.assertTrue(p.unequip("weapon"))
        self.assertIsNone(p.weapon)
        self.assertEqual(p.dmg, 1)
        self.assertIn(w2, p.inventory)

    def test_unequip_fails_when_inventory_full(self):
        p = main.player()
        p.inventory_size = 8
        equip(p, "Weapon", "tier-magic", 5)
        for i in range(8):
            p.inventory.append(make_equipment("Armor", "tier-magic", i + 1))
        p._touch_inventory()
        self.assertFalse(p.unequip("weapon"))
        self.assertIsNotNone(p.weapon)

    def test_allocation_stats_follow_equipment(self):
        p = main.player()
        p.level = 30
        equip(p, "Armor", "tier-rare", 12)
        equip(p, "Helmet", "tier-rare", 6)
        equip(p, "Staff", "tier-rare", 30)
        equip(p, "Gloves", "tier-rare", 100)
        p.add_point("defend")
        p.add_point("magic")
        p.add_point("luck")
        self.assertEqual(p.defence, 12 + 6 + 1)
        self.assertEqual(p.magic, 30 + 1)
        self.assertEqual(p.luck, 100 + 1)
        self.assertTrue(p.crafting_enabled)  # luck > 99

    def test_inventory_capacity_and_material_stacking(self):
        p = main.player()
        for i in range(8):
            self.assertTrue(p.add_item(make_equipment("Weapon", "tier-magic", i + 1)))
        self.assertEqual(p.inventory_slots_used(), 8)
        self.assertFalse(p.add_item(make_equipment("Weapon", "tier-magic", 99)))
        # A material gets a slot only if inventory is not full...
        self.assertFalse(p.add_item(material("Coal", 1)))
        # ...but once it exists, further units stack without using a new slot.
        p.inventory.pop()
        p._touch_inventory()
        self.assertTrue(p.add_item(material("Coal", 1)))
        self.assertTrue(p.add_item(material("Coal", 5)))
        self.assertEqual(p.inventory_slots_used(), 8)
        coal = next(it for it in p.inventory if it.name == "Coal")
        self.assertEqual(coal.value, 6)

    def test_sell_prices_and_sell_all(self):
        p = main.player()
        magic = make_equipment("Weapon", "tier-magic", 10)
        rare = make_equipment("Weapon", "tier-rare", 20)
        legendary = make_equipment("Weapon", "tier-legendary", 5)
        demonic = make_equipment("Weapon", "tier-demonic", 2)
        mat = material("Coal", 2)
        for it in (magic, rare, legendary, demonic, mat):
            p.add_item(it)
        self.assertEqual(p.sell_item(magic), 100)
        self.assertEqual(p.sell_item(rare), 4000)
        self.assertEqual(p.sell_item(legendary), 15000)
        self.assertEqual(p.sell_item(demonic), 18000)
        self.assertEqual(p.sell_item(mat), 3000)
        self.assertEqual(mat.value, 1)  # one unit sold from the stack
        self.assertEqual(p.gold, 100 + 4000 + 15000 + 18000 + 3000)

        p2 = main.player()
        p2.add_item(make_equipment("Armor", "tier-magic", 10))
        p2.add_item(make_equipment("Armor", "tier-rare", 20))
        p2.add_item(make_equipment("Armor", "tier-legendary", 5))
        p2.add_item(make_equipment("Armor", "tier-demonic", 2))
        p2.add_item(material("Coal", 1))
        gained = p2.sell_all()
        self.assertEqual(gained, 100 + 4000)
        remaining = sorted(it.name for it in p2.inventory)
        self.assertEqual(remaining, ["Armor", "Armor", "Coal"])
        self.assertEqual(p2.gold, 4100)

    def test_buy_space_cost(self):
        p = main.player()
        p.gold = 4095
        self.assertFalse(p.buy_space())
        p.gold = 4096
        self.assertTrue(p.buy_space())
        self.assertEqual(p.gold, 0)
        self.assertEqual(p.inventory_size, 12)
        self.assertEqual(p.inventory_cost, 12**4)

    def test_clear_cube_is_atomic_when_inventory_is_full(self):
        p = main.player()
        p.add_item(material("Coal", 2))
        for i in range(7):
            p.add_item(make_equipment("Weapon", "tier-magic", i + 1))
        self.assertEqual(p.inventory_slots_used(), 8)
        # Cube: one more Coal (would merge into the existing stack) + an Armor
        # (needs a free slot).  The batch cannot fit, so nothing may change.
        coal_before = next(it for it in p.inventory if it.name == "Coal").value
        armor = make_equipment("Armor", "tier-magic", 9)
        put_cube(p, material("Coal", 1), armor)
        self.assertFalse(p.clear_cube())
        self.assertEqual(len(p.cube), 2)
        self.assertEqual(next(it for it in p.inventory if it.name == "Coal").value, coal_before)
        self.assertNotIn(armor, p.inventory)
        # Free one slot: now both items fit.
        p.inventory.pop()
        p._touch_inventory()
        self.assertTrue(p.clear_cube())
        self.assertEqual(p.cube, [])
        self.assertIn(armor, p.inventory)
        self.assertEqual(next(it for it in p.inventory if it.name == "Coal").value, coal_before + 1)
        self.assertEqual(p.inventory_slots_used(), 8)


class CraftAndTalismanTests(unittest.TestCase):
    def setUp(self):
        self.p = main.player(rng=SequenceRNG([0.0]))
        self.p._crafting_unlocked = True
        self.p._talismans_unlocked = True

    def test_craft_blocked_without_luck(self):
        p = main.player(rng=ZeroRNG())
        w = make_equipment("Weapon", "tier-magic", 10)
        put_cube(p, material("Coal"), material("Claw"), w)
        self.assertFalse(p.craft())
        self.assertFalse(p.crafting_enabled)
        self.assertEqual(len(p.cube), 3)

    def test_demonic_recipe(self):
        w = make_equipment("Weapon", "tier-magic", 10)
        put_cube(self.p, material("Coal"), material("Claw"), w)
        self.assertTrue(self.p.craft())
        self.assertEqual(self.p.cube, [])
        out = self.p.inventory[-1]
        # SequenceRNG 0.0 -> rnd(1, level=1) = 1
        self.assertEqual((out.name, out.tier, out.id, out.value), ("Weapon", "tier-demonic", "410", 41))
        self.assertIn("恶魔物品", self.p.logs.LogList[-1])

    def test_demonic_t3_and_t4(self):
        p = self.p
        p.slot.UpgradeSlot[2] = main.item("upgrade", "143", 0, name=main.TALISMAN_NAMES[2])
        w = make_equipment("Weapon", "tier-magic", 10)
        put_cube(p, material("Coal"), material("Claw"), w)
        self.assertTrue(p.craft())
        self.assertEqual(p.inventory[-1].value, 51)  # 10 * 5 + 1

        # T4 lets rare gear be used.
        p.slot.UpgradeSlot[3] = main.item("upgrade", "144", 0, name=main.TALISMAN_NAMES[3])
        rare = make_equipment("Gloves", "tier-rare", 7)
        put_cube(p, material("Coal"), material("Feather"), rare)
        self.assertTrue(p.craft())
        out = p.inventory[-1]
        self.assertEqual((out.name, out.tier), ("Gloves", "tier-demonic"))
        self.assertEqual(out.value, 7 * 5 + 1)

        # Without T4, rare gear does not match.
        p2 = main.player(rng=SequenceRNG([0.0]))
        p2._crafting_unlocked = True
        rare2 = make_equipment("Gloves", "tier-rare", 7)
        put_cube(p2, material("Coal"), material("Feather"), rare2)
        self.assertFalse(p2.craft())
        self.assertEqual(len(p2.cube), 3)

    def test_magna_potion_recipe(self):
        p = self.p
        p.potions = 25
        g1 = make_equipment("Gloves", "tier-magic", 3)
        g2 = make_equipment("Gloves", "tier-magic", 4)
        s = make_equipment("Staff", "tier-magic", 5)
        put_cube(p, g1, g2, s)
        self.assertTrue(p.craft())
        self.assertEqual(p.potions, 5)
        self.assertEqual(p.manapotions, 20)
        self.assertEqual(p.cube, [])

    def test_dragon_sacrifice(self):
        p = self.p
        p.mercs[3] = 1
        p._merc_started[3] = 100.0
        put_cube(p, material("Feather"), material("Feather"), material("Feather"))
        self.assertTrue(p.craft())
        self.assertEqual(p.mercs[3], 0)
        self.assertTrue(any(it.name == "Coal" for it in p.inventory))
        self.assertIn("牺牲了一条龙", p.logs.LogList[-1])

    def test_crystal_conversion(self):
        p = self.p
        p.rng = SequenceRNG([0.2])  # rnd(1, 6) -> 2 -> Wing
        put_cube(p, material("Crystal"), material("Coal"))
        self.assertTrue(p.craft())
        self.assertEqual(len(p.inventory), 1)
        self.assertEqual(p.inventory[0].name, "Wing")
        self.assertEqual(p.cube, [])

    def test_crystal_conversion_consumes_necklace_like_original(self):
        # In the original, necklaces are tier "material"; [Crystal, necklace]
        # converts the necklace into a base material (B21).
        p = self.p
        p.rng = SequenceRNG([0.99])  # rnd(1, 6) -> 6 -> Leg
        put_cube(p, material("Crystal"), necklace(0))
        self.assertTrue(p.craft())
        self.assertEqual(len(p.inventory), 1)
        self.assertEqual(p.inventory[0].name, "Leg")
        self.assertEqual(p.cube, [])
        self.assertIn("转化出了一种材料", p.logs.LogList[-1])

    def test_crystal_conversion_consumes_equipment_mixed_in_cube(self):
        # The original whole-cube consumption also eats gear accidentally mixed
        # with Crystal + material; this is documented in the help/README.
        p = self.p
        p.rng = SequenceRNG([0.4])  # rnd(1, 6) -> 3 -> Eye
        gear = make_equipment("Weapon", "tier-magic", 10)
        put_cube(p, material("Crystal"), material("Coal"), gear)
        self.assertTrue(p.craft())
        self.assertEqual(p.cube, [])
        self.assertEqual([it.name for it in p.inventory], ["Eye"])
        self.assertIn("转化出了一种材料", p.logs.LogList[-1])

    def test_legendary_recipe_and_helmet_penalty(self):
        p = self.p
        p.level = 10
        p.rng = SequenceRNG([0.0])  # rnd(15, 30) -> 15
        m = make_equipment("Helmet", "tier-magic", 5)
        r = make_equipment("Helmet", "tier-rare", 8)
        put_cube(p, m, r, material("Crystal"))
        self.assertTrue(p.craft())
        out = p.inventory[-1]
        self.assertEqual((out.name, out.tier, out.id), ("Helmet", "tier-legendary", "312"))
        self.assertEqual(out.value, 7)  # floor(15 / 2)
        self.assertIn("变换出了一件物品", p.logs.LogList[-1])

    def test_crafted_legendary_helmet_is_also_clamped_to_one(self):
        p = self.p
        p.level = 1
        p.rng = SequenceRNG([0.0])  # rnd(1.5, 3) -> 1; helmet floor(1/2) -> 0
        m = make_equipment("Helmet", "tier-magic", 2)
        r = make_equipment("Helmet", "tier-rare", 3)
        put_cube(p, m, r, material("Crystal"))
        self.assertTrue(p.craft())
        self.assertEqual(p.inventory[-1].value, 1)

    def test_talisman_sequence_prestige_and_stacking(self):
        p = self.p
        self.assertEqual(p.prestige, 0)
        for idx in range(5):
            put_cube(p, necklace(idx), material("Crystal"), material("Crystal"))
            self.assertTrue(p.craft(), f"talisman {idx + 1}")
            self.assertIsNotNone(p.slot.UpgradeSlot[idx])
            self.assertEqual(p.talismans, list(main.TALISMAN_IDS[: idx + 1]))
        self.assertEqual(p.prestige, 11 + 23 + 70 + 211 + 634)
        self.assertEqual(p.talisman_count, 5)
        self.assertEqual(p.bone_stacks, 1)
        self.assertEqual(p.cube, [])

        # Wrong order / already owned cannot craft.
        put_cube(p, necklace(0), material("Crystal"), material("Crystal"))
        self.assertFalse(p.craft())

        # Reset keeps prestige, clears talismans and gear, keeps bone stacks.
        p._prestige_floor = p.prestige
        p.reset_progress()
        self.assertEqual(p.prestige, 949)
        self.assertEqual(p.talisman_count, 0)
        self.assertEqual(p.bone_stacks, 1)
        # A second full set adds another 634 via T5 (prestige stacking).
        p._crafting_unlocked = True
        p._talismans_unlocked = True
        for idx in range(5):
            put_cube(p, necklace(idx), material("Crystal"), material("Crystal"))
            self.assertTrue(p.craft())
        self.assertEqual(p.prestige, 315 + 2 * 634)  # 1583
        self.assertEqual(p.bone_stacks, 2)

    def test_talisman_bonuses(self):
        p = self.p
        # T3 effect handled above; here check T1/T2/T4 flags and descriptions.
        self.assertEqual(len(main.TALISMAN_CN), 5)
        p.slot.UpgradeSlot[0] = main.item("upgrade", "141", 0, name=main.TALISMAN_NAMES[0])
        p.slot.UpgradeSlot[1] = main.item("upgrade", "142", 0, name=main.TALISMAN_NAMES[1])
        p.slot.UpgradeSlot[3] = main.item("upgrade", "144", 0, name=main.TALISMAN_NAMES[3])
        self.assertTrue(p.has_talisman(1))
        self.assertTrue(p.has_talisman(2))
        self.assertFalse(p.has_talisman(3))
        self.assertTrue(p.has_talisman(4))
        self.assertFalse(p.has_talisman(5))


class MercenaryTests(unittest.TestCase):
    def setUp(self):
        self.rng = ZeroRNG()
        self.p = main.player(rng=ZeroRNG())
        self.r = main.rat(rng=ZeroRNG())

    def test_prices(self):
        p = self.p
        self.assertEqual(p.merc_price(0), 10)
        self.assertEqual(p.merc_price(1), 1000)
        self.assertEqual(p.merc_price(2), 10000)
        self.assertEqual(p.merc_price(3), 1000000)
        p.mercs = [3, 2, 1, 1]
        self.assertEqual(p.merc_price(0), 10 + main.js_round(3**1.6))
        self.assertEqual(p.merc_price(1), 1000 + main.js_round(2**1.9))
        self.assertEqual(p.merc_price(2), 10000 + main.js_round(1**2.5))
        self.assertEqual(p.merc_price(3), 1000000 + main.js_round(1**3.33))

    def test_buy_and_attack_per_second(self):
        p, r = self.p, self.r
        p.gold = 100
        p._sync_timers(now=100.0)
        self.assertTrue(r.buy_merc(p, 0, now=100.0))
        self.assertEqual(p.mercs[0], 1)
        self.assertEqual(p.gold, 90)
        r.tick(p, now=101.0)
        # skeleton power=1 -> exp = power + prestige*10 = 1, gold 0 with ZeroRNG
        self.assertEqual(p.exp, 1)
        self.assertEqual(p.gold, 90)

    def test_mercenary_deaths_and_refund(self):
        p, r = self.p, self.r
        p.gold = 100_000
        p._sync_timers(now=100.0)
        r.buy_merc(p, 2, now=100.0)  # golem cost 10000
        self.assertEqual(p.mercs[2], 1)
        self.assertEqual(p.gold, 90_000)
        r.tick(p, now=279.0)
        self.assertEqual(p.mercs[2], 1)
        r.tick(p, now=280.0)  # 180 s elapsed
        self.assertEqual(p.mercs[2], 0)
        self.assertEqual(p.gold, 90_000 + 5000)  # half of 10000
        self.assertIn("石像人", p.logs.LogList[-1])

    def test_endurance_talisman_extends_lifetimes(self):
        p, r = self.p, self.r
        p.slot.UpgradeSlot[0] = main.item("upgrade", "141", 0, name=main.TALISMAN_NAMES[0])
        p.gold = 1_000_000
        p._sync_timers(now=0.0)
        r.buy_merc(p, 0, now=0.0)
        r.tick(p, now=15.0 + 1.0)  # normal skeleton would die at 15s
        self.assertEqual(p.mercs[0], 1)
        self.assertEqual(r.merc_lifetime(p, 0), 150.0)
        r.tick(p, now=150.0)
        self.assertEqual(p.mercs[0], 0)

    def test_freeze_prevents_mercenary_death(self):
        p, r = self.p, self.r
        p.gold = 100
        p._sync_timers(now=100.0)
        r.buy_merc(p, 0, now=100.0)
        p.freeze_until = 200.0
        r.tick(p, now=116.0)
        self.assertEqual(p.mercs[0], 1)
        p.freeze_until = 0.0
        r.tick(p, now=120.0)
        self.assertEqual(p.mercs[0], 0)

    def test_lifetimes_and_t1_multipliers(self):
        p, r = self.p, self.r
        # No T1: skeleton 15 s; goblin 30 s + 0.06 s per defence point.
        equip(p, "Armor", "tier-magic", 100)
        self.assertEqual(r.merc_lifetime(p, 0), 15.0)
        self.assertAlmostEqual(r.merc_lifetime(p, 1), 36.0)
        self.assertEqual(r.merc_lifetime(p, 2), 180.0)
        self.assertIsNone(r.merc_lifetime(p, 3))
        # T1: simplified per-unit model applies x10; goblin's 300 s cap.
        p.slot.UpgradeSlot[0] = main.item("upgrade", "141", 0, name=main.TALISMAN_NAMES[0])
        self.assertEqual(r.merc_lifetime(p, 0), 150.0)
        self.assertEqual(r.merc_lifetime(p, 1), 300.0)
        self.assertEqual(r.merc_lifetime(p, 2), 1800.0)
        self.assertIsNone(r.merc_lifetime(p, 3))


class SpellTests(unittest.TestCase):
    def setUp(self):
        self.p = main.player(rng=ZeroRNG())
        self.r = main.rat(rng=ZeroRNG())

    def test_cost_formula_and_requirements(self):
        p = self.p
        equip(p, "Staff", "tier-magic", 50)
        self.assertEqual(p.magic, 50)
        # floor(20 * (1 - 5/905)) = 19
        self.assertEqual(p.spell_cost("lightning"), 19)
        self.assertTrue(p.spell_available("lightning", now=0.0))
        # freeze requires magic >= 20 and cost <= mana; magic 50 satisfies req.
        self.assertTrue(p.spell_available("freeze", now=0.0))
        self.assertFalse(p.spell_available("enchant", now=0.0))  # needs 100

    def test_lightning_damage_exp_and_gold(self):
        p, r = self.p, self.r
        equip(p, "Staff", "tier-magic", 50)  # magic 50, req 50
        p.mana = 100.0
        r.spell(p, "lightning", now=10.0)
        cost = p.spell_cost("lightning")
        self.assertEqual(p.mana, 100 - cost)
        power = 50 * 21
        self.assertEqual(p.exp, power + p.prestige * 10)
        self.assertEqual(p.inventory, [])
        self.assertIn("闪电", p.logs.LogList[-1])

    def test_meteor_kills_without_gold(self):
        p, r = self.p, self.r
        equip(p, "Staff", "tier-magic", 170)
        p.mana = 100.0
        r.spell(p, "meteor", now=10.0)
        self.assertEqual(p.gold, 0)
        self.assertEqual(p.exp, 170 * 181)
        self.assertEqual(p.inventory, [])

    def test_freeze_duration_and_blocking(self):
        p, r = self.p, self.r
        equip(p, "Staff", "tier-magic", 20)
        p.mana = 100.0
        r.spell(p, "freeze", now=100.0)
        self.assertTrue(p.is_frozen(100.5))
        self.assertFalse(p.is_frozen(110.0))
        r.click(p, now=105.0)
        self.assertEqual(p.hp, 100.0)
        self.assertFalse(r.spell(p, "freeze", now=105.0))  # cannot recast

    def test_enchant_triples_click(self):
        p, r = self.p, self.r
        equip(p, "Staff", "tier-magic", 100)
        equip(p, "Weapon", "tier-magic", 10)
        p.mana = 100.0
        r.spell(p, "enchant", now=50.0)
        self.assertTrue(p.is_enchant_active(60.0))
        self.assertEqual(p.current_dmg(60.0), 30)
        before_exp = p.exp
        r.click(p, now=60.0)
        # exp: dmg*3 + value + prestige*10 = 30 + 1 + 0
        self.assertEqual(p.exp - before_exp, 31)
        self.assertAlmostEqual(p.hp, 100 - 1.0005)

    def test_poison_ticks_each_second(self):
        p, r = self.p, self.r
        equip(p, "Staff", "tier-magic", 250)
        p.mana = 100.0
        p._sync_timers(now=100.0)
        r.spell(p, "poison", now=100.0)
        self.assertTrue(p.is_poison_active(101.0))
        before = p.exp
        r.tick(p, now=101.0)
        self.assertEqual(p.exp - before, 250 * 7)  # power
        r.tick(p, now=102.0)
        self.assertEqual(p.exp - before, 2 * (250 * 7))
        # Expires after 60 s.
        r.tick(p, now=160.0)
        self.assertFalse(p.is_poison_active(160.0))

    def test_wealth_doubles_luck(self):
        p, r = self.p, self.r
        equip(p, "Staff", "tier-magic", 350)
        equip(p, "Gloves", "tier-magic", 100)
        p.mana = 100.0
        self.assertAlmostEqual(r._luck_factor(p, 100.0), 1 - 100 / 1600)
        r.spell(p, "wealth", now=100.0)
        self.assertEqual(p.effective_luck(105.0), 200)
        self.assertAlmostEqual(r._luck_factor(p, 105.0), 1 - 200 / 1700)
        self.assertFalse(p.is_wealth_active(110.0))

    def test_mana_potion_health_potion(self):
        p = self.p
        p.hp = 50.0
        p.mana = 50.0
        p.add_item(main.item("potion", "000", 1))
        p.add_item(main.item("potion", "001", 1))
        self.assertEqual(p.potions, 1)
        self.assertEqual(p.manapotions, 1)
        self.assertTrue(p.drink_potion())
        self.assertTrue(p.drink_mana_potion())
        self.assertEqual((p.hp, p.mana), (60.0, 60.0))
        self.assertEqual((p.potions, p.manapotions), (0, 0))
        p.hp = 100.0
        p.mana = 100.0
        self.assertFalse(p.drink_potion())
        self.assertFalse(p.drink_mana_potion())
        self.assertEqual((p.potions, p.manapotions), (0, 0))

    def test_mana_must_be_strictly_greater_than_cost(self):
        p, r = self.p, self.r
        equip(p, "Staff", "tier-magic", 50)
        cost = p.spell_cost("freeze")
        p.mana = float(cost)
        self.assertFalse(p.spell_available("freeze"))
        self.assertFalse(r.spell(p, "freeze", now=1.0))
        self.assertEqual(p.mana, float(cost))
        p.mana = float(cost + 1)
        self.assertTrue(p.spell_available("freeze"))
        self.assertTrue(r.spell(p, "freeze", now=1.0))
        self.assertEqual(p.mana, 1.0)


class SaveLoadTests(unittest.TestCase):
    def test_save_load_roundtrip(self):
        p = main.player(rng=random.Random(7))
        p.gain_exp(500)
        p.gold = 12345
        p.potions = 4
        p.manapotions = 3
        p.hp = 77.5
        p.mana = 42.0
        equip(p, "Weapon", "tier-demonic", 30)
        equip(p, "Armor", "tier-demonic", 20)
        p.add_item(make_equipment("Helmet", "tier-rare", 11))
        p.add_item(material("Coal", 5))
        p.add_item(necklace(2))
        p._crafting_unlocked = True
        p._talismans_unlocked = True
        p._prestige_floor = 315
        p.prestige = 315
        p.bone_stacks = 1
        put_cube(p, material("Crystal"), material("Wing"), material("Eye"))
        p.mercs = [2, 1, 0, 0]
        p.loot_filters["rare"] = False

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "save.json"
            self.assertTrue(p.save(path))
            self.assertTrue(path.exists())
            loaded = main.load_game(path)
            self.assertIsNotNone(loaded)
            assert loaded is not None
            self.assertEqual(loaded.level, p.level)
            self.assertEqual(loaded.exp, p.exp)
            self.assertEqual(loaded.gold, p.gold)
            self.assertEqual((loaded.potions, loaded.manapotions), (4, 3))
            self.assertAlmostEqual(loaded.hp, 77.5)
            self.assertAlmostEqual(loaded.mana, 42.0)
            self.assertEqual(loaded.weapon.id, "410")
            self.assertEqual(loaded.weapon.value, 30)
            self.assertEqual(loaded.armor.value, 20)
            self.assertEqual([it.name for it in loaded.inventory], ["Helmet", "Coal", "Diamond necklace"])
            self.assertEqual(loaded.inventory[1].value, 5)
            self.assertEqual([it.name for it in loaded.cube], ["Crystal", "Wing", "Eye"])
            self.assertEqual(loaded.mercs, [2, 1, 0, 0])
            self.assertEqual(loaded.prestige, 315)
            self.assertEqual(loaded.bone_stacks, 1)
            self.assertFalse(loaded.loot_filters["rare"])
            self.assertTrue(loaded._crafting_unlocked)
            # Timers and transient spell state reset safely.
            self.assertFalse(loaded.is_frozen())
            self.assertEqual(loaded._merc_started[0] > 0, True)

    def test_missing_and_corrupt_save(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nope.json"
            self.assertIsNone(main.load_game(path))
            path.write_text("{bad json", encoding="utf-8")
            self.assertIsNone(main.load_game(path))

    def test_reset_keeps_prestige_and_clears_progress(self):
        p = main.player(rng=ZeroRNG())
        p.gain_exp(500)
        p.gold = 999
        p.add_item(make_equipment("Weapon", "tier-magic", 5))
        p._prestige_floor = 949
        p.prestige = 949
        p.bone_stacks = 1
        p.slot.UpgradeSlot[0] = main.item("upgrade", "141", 0, name=main.TALISMAN_NAMES[0])
        p.reset_progress()
        self.assertEqual(p.level, 1)
        self.assertEqual(p.exp, 0)
        self.assertEqual(p.gold, 0)
        self.assertEqual(p.inventory, [])
        self.assertEqual(p.mercs, [0, 0, 0, 0])
        self.assertEqual(p.talisman_count, 0)
        self.assertEqual(p.inventory_size, main.INVENTORY_BASE)
        self.assertEqual(p.prestige, 949)
        self.assertEqual(p.bone_stacks, 1)
        self.assertEqual(p.hp, 100.0)
        self.assertFalse(p.crafting_enabled)

    def test_t5_reload_does_not_farm_extra_prestige(self):
        p = main.player(rng=ZeroRNG())
        p.slot.UpgradeSlot[4] = main.item(
            "upgrade", "145", 0, name=main.TALISMAN_NAMES[4]
        )
        p._prestige_floor = 949
        p.prestige = 949
        p.bone_stacks = 1
        p._recompute_prestige()
        self.assertEqual((p.prestige, p.bone_stacks), (949, 1))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "save.json"
            self.assertTrue(p.save(path))
            loaded = main.load_game(path)
            assert loaded is not None
            loaded.update()
            self.assertEqual(loaded.bone_stacks, 1)
            self.assertEqual(loaded.prestige, 949)
            # A reload must not increment bone_stacks; only a new T5 craft may.
            loaded._recompute_prestige()
            self.assertEqual((loaded.prestige, loaded.bone_stacks), (949, 1))


if __name__ == "__main__":
    unittest.main()
