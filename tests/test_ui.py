"""Headless smoke/interaction tests for the PyQt5 UI.

These tests run with Qt's offscreen platform, so they work without a display.
They skip automatically if PyQt5 is not installed (install requirements.txt to
run them).
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

# Must be set before importing PyQt5 widgets.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if not os.environ.get("QT_QPA_FONTDIR"):
    _win_fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    if _win_fonts.exists():
        os.environ["QT_QPA_FONTDIR"] = str(_win_fonts)

try:
    from PyQt5.QtWidgets import QApplication
except ImportError:  # pragma: no cover
    QApplication = None  # type: ignore[assignment]

if QApplication is not None:
    import game
    import main


@unittest.skipIf(QApplication is None, "PyQt5 is not installed")
class UiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(sys.argv)
        cls.app.setStyle("Fusion")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.save_path = Path(self.tmp.name) / "save.json"
        self.win = game.RatClickerWindow(save_path=self.save_path, fresh=True)
        self.win.show()
        self.app.processEvents()

    def tearDown(self):
        for widget in list(self.app.topLevelWidgets()):
            if widget is not self.win:
                widget.close()
        self.win.close()
        self.app.processEvents()
        self.tmp.cleanup()

    def pump(self):
        self.app.processEvents()

    def test_initial_state_and_panels(self):
        w = self.win
        self.assertTrue(w.rat_btn.isEnabled())
        self.assertFalse(w.spell_panel.isVisible())
        self.assertFalse(w.craft_panel.isVisible())
        self.assertFalse(w.talisman_panel.isVisible())
        self.assertEqual(w.level_badge.text(), "Lv.1")
        self.assertEqual(w.gold_label.text(), "0")
        self.assertEqual(w.inv_count_label.text(), "0 / 8")
        self.assertTrue(w.inv_grid.count() >= 1)
        self.assertEqual(len(w.merc_buttons), 4)
        self.assertEqual(len(w.spell_buttons), 6)
        self.assertEqual(len(w.equip_slots), 5)

    def test_click_rat_updates_state_and_ui(self):
        w = self.win
        before_hp = w.player.hp
        before_exp = w.player.exp
        w.rat_btn.click()
        self.pump()
        self.assertLess(w.player.hp, before_hp)
        self.assertGreater(w.player.exp, before_exp)
        self.assertIn("生命", w.hp_bar.format())
        self.assertEqual(w.level_badge.text(), f"Lv.{w.player.level}")
        self.assertIn("经验", w.exp_label.text())

    def test_dead_rat_button_disabled_and_potion_revives(self):
        w = self.win
        p = w.player
        p.hp = 1.0
        p.potions = 2
        w.refresh_ui()
        self.assertFalse(w.rat_btn.isEnabled())
        w.rat_btn.click()  # disabled; no damage/effect
        self.assertEqual(p.hp, 1.0)
        w._drink_health()
        self.pump()
        self.assertAlmostEqual(p.hp, 11.0)
        self.assertTrue(w.rat_btn.isEnabled())
        self.assertEqual(p.potions, 1)

    def test_attribute_point_ui(self):
        w = self.win
        p = w.player
        p.level = 9
        p._touch_all()
        w.refresh_ui()
        self.assertEqual(w.points_label.text(), "可用升级点：3")
        self.assertTrue(w.stat_add_buttons["dmg"].isEnabled())
        w.stat_add_buttons["dmg"].click()
        self.pump()
        self.assertEqual(p.dmgpoints, 1)
        self.assertEqual(w.points_label.text(), "可用升级点：2")
        # Reset button requires gold and allocated points.
        p.gold = 100_000
        w.refresh_ui()
        self.assertTrue(w.reset_points_btn.isEnabled())
        w.reset_points_btn.click()
        self.pump()
        self.assertEqual(p.allocated_points, 0)
        self.assertEqual(p.gold, 0)
        self.assertEqual(w.points_label.text(), "可用升级点：3")

    def test_inventory_card_equip_cube_and_sell(self):
        w = self.win
        p = w.player
        weapon = main.item("equipment", "320", 42, tier="tier-legendary", name="Weapon")
        p.add_item(weapon)
        p._touch_inventory()
        w.refresh_ui()
        self.pump()
        # Find the card's buttons through the callback methods directly and via
        # the generated grid (there should be one item card + spacer).
        cards = w.inv_container.findChildren(game.ItemCard)
        self.assertEqual(len(cards), 1)
        w._equip_from_inventory(weapon)
        self.pump()
        self.assertIs(p.weapon, weapon)
        self.assertEqual(w.equip_slots[0].current_item, weapon)
        self.assertEqual(p.inventory, [])
        # Put it into the cube from the equipment slot callback.
        w._on_equip_clicked(0)  # no-op path via unequip
        self.assertIsNone(p.weapon)
        self.assertIn(weapon, p.inventory)
        w._to_cube(weapon)
        self.pump()
        self.assertEqual(len(p.cube), 1)
        self.assertIn(weapon, p.cube)
        w._take_from_cube(0)
        self.pump()
        self.assertEqual(p.cube, [])
        price = p.sell_item(weapon)
        w.refresh_ui()
        self.assertGreater(price, 0)

    def test_spell_panel_and_casting(self):
        w = self.win
        p = w.player
        staff = main.item("equipment", "423", 100, tier="tier-demonic", name="Staff")
        p.slot.EquipmentSlot[3][1] = staff
        p._touch_equipment()
        p.mana = 100.0
        p._touch_all()
        w.refresh_ui()
        self.pump()
        self.assertTrue(w.spell_panel.isVisible())
        self.assertTrue(w.spell_buttons["lightning"]._enabled)
        before_exp = p.exp
        w.spell_buttons["lightning"].clicked.emit()
        self.pump()
        self.assertGreater(p.exp, before_exp)
        self.assertLess(p.mana, 100.0)
        self.assertIn("闪电", p.logs.LogList[-1])

    def test_mercenary_buy_and_tick(self):
        w = self.win
        p = w.player
        p.gold = 100
        p._sync_timers(now=time.monotonic())
        w.refresh_ui()
        self.pump()
        self.assertTrue(w.merc_buttons[0]._enabled)
        w.merc_buttons[0].clicked.emit()
        self.pump()
        self.assertEqual(p.mercs[0], 1)
        self.assertEqual(p.gold, 90)
        # Advance one attack tick manually.
        p._next_attack = time.monotonic()
        w.rat.tick(p, now=time.monotonic())
        w.refresh_ui()
        self.assertGreater(p.exp, 0)

    def test_craft_panel_visibility_and_crafting(self):
        w = self.win
        p = w.player
        p._crafting_unlocked = True
        p._talismans_unlocked = True
        p.luckpoints = 100
        p.level = 10
        p._touch_all()
        # Prepare a demonic recipe: magic weapon + coal + claw.
        weapon = main.item("equipment", "120", 10, tier="tier-magic", name="Weapon")
        p.add_item(weapon)
        p.add_item(main.item("materials", main.MATERIAL_ID["Coal"], 1, name="Coal"))
        p.add_item(main.item("materials", main.MATERIAL_ID["Claw"], 1, name="Claw"))
        p._touch_inventory()
        for it in list(p.inventory):
            p.to_cube(it)
        w._force_refresh_all()
        self.pump()
        self.assertTrue(w.craft_panel.isVisible())
        self.assertTrue(w.craft_btn.isEnabled())
        self.assertEqual(len(p.cube), 3)
        w.craft_btn.click()
        self.pump()
        self.assertTrue(any(it.tier == "tier-demonic" for it in p.inventory))
        self.assertEqual(p.cube, [])

    def test_filters_toggle(self):
        w = self.win
        p = w.player
        self.assertTrue(p.loot_filters["magic"])
        w.filter_magic.setChecked(False)
        self.pump()
        self.assertFalse(p.loot_filters["magic"])
        w.filter_legendary.setChecked(False)
        self.pump()
        self.assertFalse(p.loot_filters["legendary"])
        self.assertFalse(p.loot_filters["material"])
        w.filter_legendary.setChecked(True)
        self.pump()
        self.assertTrue(p.loot_filters["material"])

    def test_help_dialog_opens(self):
        dlg = game.HelpDialog(self.win)
        dlg.show()
        self.pump()
        self.assertEqual(dlg.windowTitle(), "攻略 / 游戏说明")
        dlg.close()

    def test_reset_game_keeps_prestige(self):
        w = self.win
        p = w.player
        p.gain_exp(500)
        p.gold = 1234
        p._prestige_floor = 949
        p.prestige = 949
        p.bone_stacks = 1
        w._force_refresh_all()
        with mock.patch.object(game.QMessageBox, "question", return_value=game.QMessageBox.Yes):
            w._reset_game()
        self.pump()
        self.assertEqual(p.level, 1)
        self.assertEqual(p.gold, 0)
        self.assertEqual(p.exp, 0)
        self.assertEqual(p.prestige, 949)
        self.assertEqual(w.gold_label.text(), "0")
        self.assertFalse(w.craft_panel.isVisible())
        self.assertEqual(w.inv_count_label.text(), "0 / 8")

    def test_save_and_reload_window(self):
        w = self.win
        p = w.player
        p.gold = 4321
        p.gain_exp(200)
        p.add_item(main.item("equipment", "221", 15, tier="tier-rare", name="Armor"))
        p._touch_inventory()
        w.refresh_ui()
        w._manual_save()
        self.assertTrue(self.save_path.exists())
        w.close()
        self.app.processEvents()

        w2 = game.RatClickerWindow(save_path=self.save_path, fresh=False)
        w2.show()
        self.app.processEvents()
        try:
            self.assertEqual(w2.player.gold, 4321)
            self.assertEqual(w2.player.level, p.level)
            self.assertEqual([it.name for it in w2.player.inventory], ["Armor"])
            self.assertIn("已读取存档", w2.status_label.text())
            self.assertEqual(w2.inv_count_label.text(), "1 / 8")
        finally:
            w2.close()
            self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
