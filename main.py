"""Backend / game rules for the Rat Clicker recreation.

This module is a standalone, GUI-independent Python port of the original
17yy HTML5 game "无尽的灭鼠大战中文版" (Rat Clicker).  The Qt UI lives in
``game.py``; everything here can be imported and tested without PyQt.

The rules intentionally follow the original JavaScript (``main.js``,
``crafting.js``, ``magic.js``, ``init.js`` and ``cookie.js`` that were saved
with the 17yy page).  A few obvious original bugs are fixed and marked with
``FIX:`` comments / documented in ``docs/frontend-spec.md`` and the README.
"""

from __future__ import annotations

import json
import math
import random
import time
from pathlib import Path
from typing import Any, Iterable, Optional

import balance

# ---------------------------------------------------------------------------
# Constants (kept in one place so the UI and tests can share them)
# ---------------------------------------------------------------------------

EXP_RATIO = 0.32
MAX_HP = 100.0
MAX_MANA = 100.0
MAX_POTIONS = 999
INVENTORY_BASE = 8
INVENTORY_STEP = 4
MAX_CUBE = 3
CRAFT_LUCK_REQ = 99
POINT_RESET_COST = 100_000
PRESTIGE_PER_ATTACK = 10
DEFAULT_SAVE_PATH = Path(__file__).resolve().parent / "savegame.json"
SAVE_VERSION = 2

SLOT_ORDER = ("weapon", "armor", "helmet", "staff", "gloves")
SLOT_LABELS = {
    "weapon": "武器",
    "armor": "盔甲",
    "helmet": "头盔",
    "staff": "法杖",
    "gloves": "手套",
}
EQUIP_TYPE_BY_SLOT = {
    "weapon": "Weapon",
    "armor": "Armor",
    "helmet": "Helmet",
    "staff": "Staff",
    "gloves": "Gloves",
}
SLOT_BY_EQUIP_TYPE = {v: k for k, v in EQUIP_TYPE_BY_SLOT.items()}
SLOT_INDEX_BY_EQUIP_TYPE = {
    "Weapon": 0,
    "Armor": 1,
    "Helmet": 2,
    "Staff": 3,
    "Gloves": 4,
}

RARITY_TO_TIER = {
    "1": "tier-magic",
    "2": "tier-rare",
    "3": "tier-legendary",
    "4": "tier-demonic",
}
TIER_TO_RARITY = {v: k for k, v in RARITY_TO_TIER.items()}
TIER_LABELS = {
    "tier-magic": "魔法",
    "tier-rare": "稀有",
    "tier-legendary": "传奇",
    "tier-demonic": "恶魔",
    "material": "材料",
    "tier-unique": "独特",
    "potion": "药水",
}
TIER_COLORS = {
    "tier-magic": "#68f",
    "tier-rare": "#ff0",
    "tier-legendary": "#ff8c00",
    "tier-demonic": "#9400d3",
    "tier-unique": "#32cd32",
    "material": "#ff8c00",
}
EQUIP_STAT_LABELS = {
    "weapon": "攻击力",
    "armor": "护甲",
    "helmet": "护甲",
    "staff": "魔法",
    "gloves": "幸运",
}
EQUIP_STAT_KEYS = {
    "weapon": "dmg",
    "armor": "defence",
    "helmet": "defence",
    "staff": "magic",
    "gloves": "luck",
}

# ID scheme (compatible with the original recreation's 3-digit ids):
#   equipment:  <rarity 1-4><1><slot 0-4>      e.g. 120 = 魔法武器
#   materials:  02<index 0-6>                  e.g. 020 = 水晶, 021 = 煤炭
#   necklace:   03<index 0-4>                  e.g. 030 = 红宝石项链
#   upgrade:    14<index 1-5>                  e.g. 141 = 耐力护身符
#   potions:    000 = 生命药水, 001 = 魔法药水
MATERIAL_ORDER = ("Crystal", "Coal", "Claw", "Wing", "Eye", "Leg", "Feather")
MATERIAL_CN = {
    "Crystal": "水晶",
    "Coal": "煤炭",
    "Claw": "爪子",
    "Wing": "翅膀",
    "Eye": "眼睛",
    "Leg": "腿部",
    "Feather": "羽毛",
}
MATERIAL_ID = {name: f"02{idx}" for idx, name in enumerate(MATERIAL_ORDER)}
ID_TO_MATERIAL = {v: k for k, v in MATERIAL_ID.items()}

# Equipment type -> material needed for the demonic recipe.
EQUIP_TO_MATERIAL = {
    "Armor": "Wing",
    "Weapon": "Claw",
    "Helmet": "Eye",
    "Staff": "Leg",
    "Gloves": "Feather",
}
MATERIAL_TO_EQUIP = {v: k for k, v in EQUIP_TO_MATERIAL.items()}

NECKLACE_NAMES = (
    "Ruby necklace",
    "Silver necklace",
    "Diamond necklace",
    "Sapphire necklace",
    "Bone necklace",
)
NECKLACE_CN = ("红宝石项链", "银项链", "钻石项链", "蓝宝石项链", "骨项链")
# Filenames are the ones used by the original game assets.  The Bone one is
# spelled with a capital N on the asset server, but Windows saved it lower-case.
NECKLACE_ICONS = (
    "Ruby necklace.png",
    "Silver necklace.png",
    "Diamond necklace.png",
    "Sapphire necklace.png",
    "Bone necklace.png",
)

TALISMAN_NAMES = (
    "Talisman of Endurance",
    "Talisman of Agility",
    "Talisman of Blacksmithing",
    "Talisman of Enchantment",
    "Talisman of The Ancients",
)
TALISMAN_CN = (
    "耐力护身符",
    "敏捷护身符",
    "锻造护身符",
    "附魔护身符",
    "远古护身符",
)
TALISMAN_IDS = ("141", "142", "143", "144", "145")
TALISMAN_BONUS = (11, 23, 70, 211, 634)
TALISMAN_DESCRIPTIONS = (
    "佣兵寿命延长 10 倍；声望 +11。",
    "每次点击会连续攻击 10 次（也会承受 10 次反伤）；声望 +23。",
    "恶魔装备合成时的基础倍率由 ×4 提高到 ×5（只影响恶魔装备合成）；声望 +70。",
    "允许用稀有装备代替魔法装备来合成恶魔装备；声望 +211。",
    "解锁声望叠加：每次重新合成远古护身符额外获得 634 声望；声望 +634。",
)

MERC_ORDER = ("skeleton", "goblin", "golem", "dragon")
MERC_CN = {
    "skeleton": "骷髅",
    "goblin": "地精",
    "golem": "石像人",
    "dragon": "神龙",
}
MERC_ICONS = {
    "skeleton": "skeleton.png",
    "goblin": "goblin.png",
    "golem": "golem.png",
    "dragon": "dragon.png",
}
MERC_DPS = (1, 5, 10, 100)
MERC_BASE_PRICE = (10, 1_000, 10_000, 1_000_000)
MERC_PRICE_POWER = (1.6, 1.9, 2.5, 3.33)
MERC_LIFETIME = (15.0, 30.0, 180.0, None)  # seconds; dragon is immortal
MERC_LIFETIME_TEXT = ("15 秒", "30 秒", "3 分钟", "不朽")
MERC_DESCRIPTIONS = (
    "每秒造成 1 点伤害；每隔 15 秒会散架一个。",
    "每秒造成 5 点伤害；每隔 30 秒会死亡一个（护甲可略微延长寿命）。",
    "每秒造成 10 点伤害；每隔 3 分钟死亡一个，并返还 50% 金币。",
    "每秒造成 100 点伤害；不朽的。",
)

SPELL_ORDER = ("freeze", "lightning", "enchant", "meteor", "poison", "wealth")
SPELL_INFO: dict[str, dict[str, Any]] = {
    "freeze": {
        "name": "冰冻",
        "icon": "S_Ice05.png",
        "req": 20,
        "cost_base": 60,
        "duration": 10.0,
        "hotkey": "1",
        "desc": "10 秒内老鼠无法攻击你，佣兵也不会死亡。",
    },
    "lightning": {
        "name": "闪电",
        "icon": "S_Thunder04.png",
        "req": 50,
        "cost_base": 20,
        "duration": 0.0,
        "hotkey": "2",
        "desc": "立即造成 魔法×21 点伤害，正常获得经验与金币，但不会掉落物品。",
    },
    "enchant": {
        "name": "附魔武器",
        "icon": "S_Sword10.png",
        "req": 100,
        "cost_base": 60,
        "duration": 20.0,
        "hotkey": "3",
        "desc": "20 秒内每次点击造成三倍伤害，并获得三倍经验与金币。",
    },
    "meteor": {
        "name": "流星",
        "icon": "S_Fire05.png",
        "req": 170,
        "cost_base": 50,
        "duration": 0.0,
        "hotkey": "4",
        "desc": "立即造成 魔法×181 点伤害；不会获得金币，也不会掉落物品。",
    },
    "poison": {
        "name": "毒液",
        "icon": "S_Poison07.png",
        "req": 250,
        "cost_base": 80,
        "duration": 60.0,
        "hotkey": "5",
        "desc": "60 秒内每秒造成 魔法×7 点伤害，并正常获得经验、金币和掉落。",
    },
    "wealth": {
        "name": "财富",
        "icon": "S_Holy04.png",
        "req": 350,
        "cost_base": 100,
        "duration": 10.0,
        "hotkey": "6",
        "desc": "10 秒内幸运值翻倍，提高物品掉落频率。",
    },
}
SPELL_BY_HOTKEY = {info["hotkey"]: name for name, info in SPELL_INFO.items()}


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def js_round(value: float) -> int:
    """JavaScript Math.round: halves round towards +infinity."""
    return int(math.floor(float(value) + 0.5))


def rnd(min_value: float, max_value: float, rng: Any = None) -> int:
    """Port of the game's rnd(min, max) = floor(random * (max-min+1) + min)."""
    source = rng if rng is not None else random
    return int(math.floor(source.random() * (max_value - min_value + 1) + min_value))


def fmt_num(value: float | int) -> str:
    """Format a number with thousands separators, like the original UI."""
    try:
        ivalue = int(value)
    except (TypeError, ValueError, OverflowError):
        return str(value)
    return f"{ivalue:,}"


def fmt_duration(seconds: float) -> str:
    seconds = max(0, int(seconds))
    if seconds < 60:
        return f"{seconds} 秒"
    minutes, sec = divmod(seconds, 60)
    return f"{minutes} 分 {sec} 秒" if sec else f"{minutes} 分钟"


def _now(now: Optional[float] = None) -> float:
    return time.monotonic() if now is None else float(now)


# ---------------------------------------------------------------------------
# Items
# ---------------------------------------------------------------------------

class item:
    """One item.

    ``type`` is the broad category used by the original Python recreation
    (``equipment`` / ``materials`` / ``accessory`` / ``upgrade`` / ``potion``),
    while ``id`` carries the rarity, kind and slot.  ``value`` is the stat roll
    for equipment, the stack count for materials and the fixed 140 for
    necklaces.  ``name`` is the original English game name (``Armor``,
    ``Ruby necklace`` ...), used by recipes and the save file.
    """

    def __init__(
        self,
        type: str,
        id: str | int,
        value: float | int = 0,
        *,
        tier: Optional[str] = None,
        name: Optional[str] = None,
    ) -> None:
        type_aliases = {
            "accessories": "accessory",
            "material": "materials",
            "equip": "equipment",
            "equipments": "equipment",
        }
        self.type = type_aliases.get(str(type), str(type))
        self.id = str(id).zfill(3) if str(id).isdigit() else str(id)
        self.value = value
        self.tier = tier if tier is not None else self._derive_tier()
        self.name = name if name is not None else self._derive_name()

    # -- construction helpers -------------------------------------------------
    def _derive_tier(self) -> str:
        if self.type == "equipment":
            return RARITY_TO_TIER.get(self.id[:1], "tier-magic")
        if self.type == "materials":
            return "material"
        if self.type in ("accessory", "upgrade"):
            return "tier-unique"
        if self.type == "potion":
            return "potion"
        return "material"

    def _derive_name(self) -> str:
        if self.type == "equipment":
            try:
                return EQUIP_TYPE_BY_SLOT[SLOT_ORDER[int(self.id[2])]]
            except (ValueError, IndexError, KeyError):
                return "Weapon"
        if self.type == "materials":
            return ID_TO_MATERIAL.get(self.id, "Coal")
        if self.type == "accessory":
            try:
                return NECKLACE_NAMES[int(self.id[2])]
            except (ValueError, IndexError):
                return NECKLACE_NAMES[0]
        if self.type == "upgrade":
            try:
                return TALISMAN_NAMES[int(self.id[2]) - 1]
            except (ValueError, IndexError):
                return TALISMAN_NAMES[0]
        if self.type == "potion":
            return "Mana Potion" if self.id.endswith("1") else "Health Potion"
        return str(self.id)

    # -- read-only descriptors ------------------------------------------------
    @property
    def is_equipment(self) -> bool:
        return self.type == "equipment"

    @property
    def is_material(self) -> bool:
        return self.type == "materials"

    @property
    def is_accessory(self) -> bool:
        return self.type == "accessory"

    @property
    def is_upgrade(self) -> bool:
        return self.type == "upgrade"

    @property
    def is_potion(self) -> bool:
        return self.type == "potion"

    @property
    def rarity(self) -> str:
        return self.tier

    @property
    def rarity_digit(self) -> str:
        return self.id[:1]

    @property
    def slot_index(self) -> Optional[int]:
        if not self.is_equipment:
            return None
        try:
            return int(self.id[2])
        except (ValueError, IndexError):
            return None

    @property
    def slot_name(self) -> Optional[str]:
        idx = self.slot_index
        return SLOT_ORDER[idx] if idx is not None and 0 <= idx < len(SLOT_ORDER) else None

    @property
    def equipment_type(self) -> Optional[str]:
        slot = self.slot_name
        return EQUIP_TYPE_BY_SLOT.get(slot) if slot else None

    @property
    def material_name(self) -> Optional[str]:
        return self.name if self.is_material else None

    @property
    def necklace_index(self) -> Optional[int]:
        if self.is_accessory:
            try:
                return int(self.id[2])
            except (ValueError, IndexError):
                return None
        return None

    @property
    def talisman_index(self) -> Optional[int]:
        if self.is_upgrade:
            try:
                return int(self.id[2]) - 1
            except (ValueError, IndexError):
                return None
        return None

    @property
    def display_name(self) -> str:
        if self.is_equipment:
            return SLOT_LABELS.get(self.slot_name or "", "装备")
        if self.is_material:
            return MATERIAL_CN.get(self.name, self.name)
        if self.is_accessory:
            idx = self.necklace_index
            return NECKLACE_CN[idx] if idx is not None and 0 <= idx < len(NECKLACE_CN) else self.name
        if self.is_upgrade:
            idx = self.talisman_index
            return TALISMAN_CN[idx] if idx is not None and 0 <= idx < len(TALISMAN_CN) else self.name
        if self.is_potion:
            return "魔法药水" if self.id.endswith("1") else "生命药水"
        return self.name

    @property
    def full_name(self) -> str:
        if self.is_equipment:
            return f"{TIER_LABELS.get(self.tier, '')} {self.display_name}".strip()
        return self.display_name

    @property
    def icon_file(self) -> str:
        """Path relative to ``assets/``."""
        if self.is_equipment:
            return f"tiers/{self.slot_name}-{self.tier}.png"
        if self.is_material:
            return f"craft/{self.name}.png"
        if self.is_accessory:
            idx = self.necklace_index or 0
            return f"craft/{NECKLACE_ICONS[idx]}"
        if self.is_upgrade:
            idx = self.talisman_index or 0
            return f"craft/{NECKLACE_ICONS[idx]}"
        if self.is_potion:
            return "P_Blue02.png" if self.id.endswith("1") else "P_Red02.png"
        return "rat.png"

    @property
    def stat_description(self) -> str:
        if not self.is_equipment:
            return ""
        stat = EQUIP_STAT_LABELS.get(self.slot_name or "", "属性")
        return f"{stat} +{self.value}"

    @property
    def sell_price(self) -> int:
        """Gold received for selling one unit (matches the original .del handler)."""
        if self.is_material or self.is_accessory:
            return 3000
        if not self.is_equipment:
            return 0
        if self.tier == "tier-rare":
            return int(math.floor(self.value * 200))
        if self.tier == "tier-magic":
            return int(math.floor(self.value * 10))
        if self.tier == "tier-legendary":
            return int(math.floor(self.value * 3000))
        if self.tier == "tier-demonic":
            return int(math.floor(self.value * 9000))
        return 3000

    # -- serialisation --------------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "id": self.id,
            "value": self.value,
            "tier": self.tier,
            "name": self.name,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "item":
        return cls(
            data.get("type", "equipment"),
            data.get("id", "120"),
            data.get("value", 0),
            tier=data.get("tier"),
            name=data.get("name"),
        )

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return f"<item {self.type} {self.id} {self.name!r} value={self.value} tier={self.tier}>"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, item):
            return NotImplemented
        return (
            self.type == other.type
            and self.id == other.id
            and self.value == other.value
            and self.tier == other.tier
            and self.name == other.name
        )


# ---------------------------------------------------------------------------
# Equipment / crafting / talisman slots
# ---------------------------------------------------------------------------

class slot:
    """Container mirroring the original ``player.slot`` object.

    ``EquipmentSlot`` is a list of ``[name, item | None]`` pairs (weapon first,
    then armor, helmet, staff, gloves) for compatibility with the original
    recreation.  ``CrafterSlot`` always has three cells and ``UpgradeSlot``
    always has five cells; empty cells are ``None``.
    """

    def __init__(self) -> None:
        self.EquipmentSlot: list[list[Any]] = [[name, None] for name in SLOT_ORDER]
        self.CrafterSlot: list[Optional[item]] = [None] * MAX_CUBE
        self.UpgradeSlot: list[Optional[item]] = [None] * 5


# ---------------------------------------------------------------------------
# Logs
# ---------------------------------------------------------------------------

class logs:
    def __init__(self, max_length: int = 120) -> None:
        self.LogList: list[str] = []
        self.MaxLength = max_length

    def NewLog(self, log: Any) -> None:
        stamp = time.strftime("%H:%M:%S")
        self.LogList.append(f"{stamp} {log}")
        if len(self.LogList) > self.MaxLength:
            del self.LogList[: len(self.LogList) - self.MaxLength]

    def add(self, log: Any) -> None:
        self.NewLog(log)

    def clear(self) -> None:
        self.LogList.clear()

    def to_list(self) -> list[str]:
        return list(self.LogList)

    def from_list(self, entries: Iterable[Any]) -> None:
        self.LogList = [str(entry) for entry in entries][-self.MaxLength :]


# ---------------------------------------------------------------------------
# Legacy recipe object (kept for API compatibility / direct unit tests)
# ---------------------------------------------------------------------------

class recipe:
    """A recipe descriptor.

    The live game uses :meth:`player.craft`, which evaluates recipes in the
    original order and handles side effects.  ``recipe.craft`` is retained so
    old code/tests that call it directly keep working.
    """

    def __init__(self, type: str, id: int) -> None:
        self.type = type
        self.id = id

    def craft(self, item_input: list[item], player: "player") -> Any:
        items = [it for it in item_input if it is not None]
        if self.type == "magna potion":
            gloves = [it for it in items if it.is_equipment and it.name == "Gloves" and it.tier == "tier-magic"]
            staffs = [it for it in items if it.is_equipment and it.name == "Staff" and it.tier == "tier-magic"]
            if len(gloves) >= 2 and len(staffs) >= 1 and player.potions >= 20:
                player.potions -= 20
                return item("potion", "001", 20)
            return False

        if self.type == "legendary equipment":
            for eq_type in ("Weapon", "Armor", "Helmet", "Gloves", "Staff"):
                if (
                    any(it.is_equipment and it.name == eq_type and it.tier == "tier-magic" for it in items)
                    and any(it.is_equipment and it.name == eq_type and it.tier == "tier-rare" for it in items)
                    and any(it.is_material and it.name == "Crystal" for it in items)
                ):
                    value = rnd(player.level * 1.5, player.level * 3, player.rng)
                    if eq_type == "Helmet":
                        value = int(math.floor(value / 2))
                    value = max(balance.MIN_EQUIPMENT_VALUE, int(value))
                    return item(
                        "equipment",
                        f"31{SLOT_INDEX_BY_EQUIP_TYPE[eq_type]}",
                        value,
                        tier="tier-legendary",
                    )
            return False

        if self.type in ("devil equipment", "enhanced devil equipment"):
            allowed_tiers = {"tier-magic"}
            if self.type == "enhanced devil equipment" or player.has_talisman(4):
                allowed_tiers.add("tier-rare")
            for eq_type in ("Armor", "Weapon", "Helmet", "Staff", "Gloves"):
                equip = next(
                    (
                        it
                        for it in items
                        if it.is_equipment and it.name == eq_type and it.tier in allowed_tiers
                    ),
                    None,
                )
                if equip is None:
                    continue
                if not any(it.is_material and it.name == "Coal" for it in items):
                    continue
                if not any(it.is_material and it.name == EQUIP_TO_MATERIAL[eq_type] for it in items):
                    continue
                base = 4 + (1 if player.has_talisman(3) else 0)
                value = int(equip.value * base + rnd(1, player.level, player.rng))
                value = max(balance.MIN_EQUIPMENT_VALUE, value)
                return item(
                    "equipment",
                    f"41{SLOT_INDEX_BY_EQUIP_TYPE[eq_type]}",
                    value,
                    tier="tier-demonic",
                )
            return False

        if self.type == "upgrade accessories":
            crystals = [it for it in items if it.is_material and it.name == "Crystal"]
            necklace = next((it for it in items if it.is_accessory), None)
            if len(crystals) == 2 and necklace is not None and player.talisman_count < 5:
                idx = player.talisman_count
                return item("upgrade", TALISMAN_IDS[idx], 0, name=TALISMAN_NAMES[idx])
            return False

        return False


# ---------------------------------------------------------------------------
# Player state and inventory / crafting / progression API
# ---------------------------------------------------------------------------

class player:
    def __init__(self, prestige: int = 0, rng: Any = None) -> None:
        self.rng = rng if rng is not None else random.Random()
        self.logs = logs()
        self.slot = slot()

        # Core stats
        self.level: int = 1
        self.exp: int = 0
        self.gold: int = 0
        self.hp: float = MAX_HP
        self.mana: float = MAX_MANA
        self.potions: int = 0
        self.manapotions: int = 0
        self.inventory: list[item] = []

        # Progression / attributes
        self.dmgpoints = 0
        self.defpoints = 0
        self.magicpoints = 0
        self.luckpoints = 0
        self.inventory_size = INVENTORY_BASE
        self.mercs: list[int] = [0, 0, 0, 0]  # skeleton, goblin, golem, dragon
        self._merc_started: list[float] = [-1.0, -1.0, -1.0, -1.0]
        self._next_attack: float = 0.0
        self._next_heal: float = 0.0
        self.last_tier_log: int = 0

        # Spell effects (absolute monotonic timestamps).  They deliberately are
        # not persisted: the original game did not save active spells either.
        self.freeze_until: float = 0.0
        self.enchant_until: float = 0.0
        self.poison_until: float = 0.0
        self.wealth_until: float = 0.0

        # Unlock flags (mirror the original craftingEnabled/talismansEnabled)
        self._crafting_unlocked = False
        self._talismans_unlocked = False

        # Prestige (声望).  _prestige_floor is the permanent, reset-preserved
        # value; prestige is derived from floor + current talismans + bone stacks.
        self._prestige_floor = max(0, int(prestige))
        self.prestige = self._prestige_floor
        self.bone_stacks = 0

        # Loot drop checkboxes (original #check-blue / -yellow / -orange)
        self.loot_filters = {
            "magic": True,  # 蓝色 / 魔法装备
            "rare": True,  # 黄色 / 稀有装备
            "legendary": True,  # 橙色 / 传奇装备
            "material": True,  # 材料与项链（橙色彩蛋）
        }

        # UI change counters (avoid rebuilding widgets every tick)
        self.inventory_rev = 0
        self.equipment_rev = 0
        self.cube_rev = 0
        self.upgrade_rev = 0
        self.points_rev = 0
        self.log_rev = 0

        self.last_saved_at: float = 0.0
        self.ALLRecipies = [
            recipe("enhanced devil equipment", 4),
            recipe("upgrade accessories", 5),
            recipe("magna potion", 1),
            recipe("legendary equipment", 2),
            recipe("devil equipment", 3),
        ]
        self.UnlockedRecipies: list[recipe] = []

        self._sync_timers()

    # ------------------------------------------------------------------ timers
    def _sync_timers(self, now: Optional[float] = None) -> None:
        """Start timers relative to *now* (used at init / load / reset)."""
        now = _now(now)
        self._next_attack = now + 1.0
        self._next_heal = now + 3.0
        for idx, count in enumerate(self.mercs):
            self._merc_started[idx] = now if count > 0 else -1.0

    # ----------------------------------------------------------- compat aliases
    @property
    def CurrentStorage(self) -> list[item]:
        return self.inventory

    @CurrentStorage.setter
    def CurrentStorage(self, value: Iterable[item]) -> None:
        self.inventory = list(value)
        self._touch_inventory()

    @property
    def MaxStorage(self) -> int:
        return self.inventory_size

    @MaxStorage.setter
    def MaxStorage(self, value: int) -> None:
        self.inventory_size = max(INVENTORY_BASE, int(value))

    @property
    def CurrentHealth(self) -> float:
        return self.hp

    @CurrentHealth.setter
    def CurrentHealth(self, value: float) -> None:
        self.hp = float(value)

    @property
    def MaxHealth(self) -> float:
        return MAX_HP

    @property
    def CurrentManga(self) -> float:
        return self.mana

    @CurrentManga.setter
    def CurrentManga(self, value: float) -> None:
        self.mana = float(value)

    @property
    def CurrentMana(self) -> float:
        return self.mana

    @CurrentMana.setter
    def CurrentMana(self, value: float) -> None:
        self.mana = float(value)

    @property
    def MaxManga(self) -> float:
        return MAX_MANA

    @property
    def MaxMana(self) -> float:
        return MAX_MANA

    @property
    def CurrentPotions(self) -> list[int]:
        return [self.potions, self.manapotions]

    @CurrentPotions.setter
    def CurrentPotions(self, value: Iterable[int]) -> None:
        values = list(value) + [0, 0]
        self.potions = max(0, min(MAX_POTIONS, int(values[0])))
        self.manapotions = max(0, min(MAX_POTIONS, int(values[1])))

    @property
    def CurrentExpBarLength(self) -> int:
        return self.exp_to_next

    @property
    def ActivePrestige(self) -> int:
        return self.prestige

    @property
    def InactivePrestige(self) -> int:
        return self.bone_stacks

    @property
    def FreeAttributePoints(self) -> int:
        return self.points

    @property
    def attack(self) -> float:
        return self.dmg

    @property
    def defence(self) -> float:
        armor = self.slot.EquipmentSlot[1][1]
        helmet = self.slot.EquipmentSlot[2][1]
        return (armor.value if armor is not None else 0) + (helmet.value if helmet is not None else 0) + self.defpoints

    @property
    def defense(self) -> float:
        return self.defence

    # ------------------------------------------------------------------ stats
    @property
    def weapon(self) -> Optional[item]:
        return self.slot.EquipmentSlot[0][1]

    @property
    def armor(self) -> Optional[item]:
        return self.slot.EquipmentSlot[1][1]

    @property
    def helmet(self) -> Optional[item]:
        return self.slot.EquipmentSlot[2][1]

    @property
    def staff(self) -> Optional[item]:
        return self.slot.EquipmentSlot[3][1]

    @property
    def gloves(self) -> Optional[item]:
        return self.slot.EquipmentSlot[4][1]

    @property
    def equipment(self) -> dict[str, Optional[item]]:
        return {name: it for name, it in self.slot.EquipmentSlot}

    @property
    def dmg(self) -> float:
        return (self.weapon.value if self.weapon is not None else 1) + self.dmgpoints

    @property
    def magic(self) -> float:
        return (self.staff.value if self.staff is not None else 0) + self.magicpoints

    @property
    def luck(self) -> float:
        return (self.gloves.value if self.gloves is not None else 0) + self.luckpoints

    @property
    def allocated_points(self) -> int:
        return self.dmgpoints + self.defpoints + self.magicpoints + self.luckpoints

    @property
    def points(self) -> int:
        """Unspent attribute points (original: floor(lvl/3) - allocated)."""
        return max(0, self.level // 3 - self.allocated_points)

    @property
    def total_points(self) -> int:
        return self.level // 3

    @property
    def dps(self) -> int:
        return sum(count * dps for count, dps in zip(self.mercs, MERC_DPS))

    def refresh_unlocks(self) -> None:
        """Latch the original craftingEnabled / talismansEnabled flags."""
        if self.luck > CRAFT_LUCK_REQ:
            self._crafting_unlocked = True
        if self.all_demonic_equipped():
            self._talismans_unlocked = True
        if self.crafting_enabled and not self.UnlockedRecipies:
            self.UnlockedRecipies = list(self.ALLRecipies)

    @property
    def crafting_enabled(self) -> bool:
        return self._crafting_unlocked or self.luck > CRAFT_LUCK_REQ

    @property
    def talismans_enabled(self) -> bool:
        return self._talismans_unlocked or self.all_demonic_equipped()

    def all_demonic_equipped(self) -> bool:
        for _, equipped in self.slot.EquipmentSlot:
            if equipped is None or equipped.tier != "tier-demonic":
                return False
        return True

    # ------------------------------------------------------------- talismans
    @property
    def talisman_items(self) -> list[Optional[item]]:
        return list(self.slot.UpgradeSlot)

    @property
    def talismans(self) -> list[str]:
        """Occupied talisman ids, in order (original JS ``talismans`` array)."""
        return [it.id for it in self.slot.UpgradeSlot if it is not None]

    @property
    def talisman_count(self) -> int:
        return sum(1 for it in self.slot.UpgradeSlot if it is not None)

    def has_talisman(self, number: int) -> bool:
        """checkT(number) in the original JS: 1=耐力, 2=敏捷, 3=锻造, 4=附魔, 5=远古."""
        if not 1 <= number <= 5:
            return False
        return self.slot.UpgradeSlot[number - 1] is not None

    def _recompute_prestige(self) -> None:
        computed = 0
        if self.has_talisman(5) or self.has_talisman(4):
            computed = 315 + self.bone_stacks * 634
        elif self.has_talisman(3):
            computed = 104 + self.bone_stacks * 634
        elif self.has_talisman(2):
            computed = 34 + self.bone_stacks * 634
        elif self.has_talisman(1):
            computed = 11 + self.bone_stacks * 634
        self.prestige = max(self._prestige_floor, computed)
        self._prestige_floor = max(self._prestige_floor, self.prestige)

    # -------------------------------------------------------------- experience
    @staticmethod
    def exp_for_level(level: int) -> float:
        return float(level) ** (1.0 / EXP_RATIO)

    def level_for_exp(self, exp: float) -> int:
        if exp <= 0:
            return 1
        return max(1, int(math.floor(float(exp) ** EXP_RATIO + 1e-12)))

    @property
    def exp_progress(self) -> float:
        """Fraction (0..1) of the current level's exp bar."""
        if self.exp <= 0:
            return 0.0
        return max(0.0, min(1.0, float(self.exp) ** EXP_RATIO - self.level))

    @property
    def exp_to_next(self) -> int:
        return int(math.ceil(self.exp_for_level(self.level + 1)))

    def gain_exp(self, amount: float | int) -> None:
        if amount <= 0:
            return
        self.exp += amount
        self.refresh_level()

    def refresh_level(self) -> int:
        """Recompute the level from cumulative EXP (original: inside update()).

        Combat calls this only after a whole click / tick has resolved, so all
        attacks in a T2 click (and all item rolls inside it) use the level from
        before that click, matching the original 20 ms update loop.
        """
        if self.exp > 0:
            self.level = self.level_for_exp(self.exp)
            tier = self.level // 10
            if tier > self.last_tier_log:
                self.last_tier_log = tier
                self.logs.NewLog("老鼠变得更加强大了！")
        return self.level

    def GetExp(self, exp: float | int, rat: Any = None) -> None:  # legacy API
        self.gain_exp(exp)

    # ---------------------------------------------------------- attribute points
    def add_point(self, stat: str) -> bool:
        stat_key = {
            "attack": "dmg",
            "dmg": "dmg",
            "damage": "dmg",
            "defend": "def",
            "defence": "def",
            "defense": "def",
            "def": "def",
            "armor": "def",
            "magic": "magic",
            "luck": "luck",
        }.get(str(stat).lower())
        if stat_key is None:
            return False
        if self.points <= 0:
            self.logs.NewLog("你没有可用的属性点！")
            return False
        if stat_key == "dmg":
            self.dmgpoints += 1
        elif stat_key == "def":
            self.defpoints += 1
        elif stat_key == "magic":
            self.magicpoints += 1
        else:
            self.luckpoints += 1
        self.points_rev += 1
        self.refresh_unlocks()
        return True

    def specialize(self, TargetStats: str) -> bool:  # legacy API
        return self.add_point(TargetStats)

    def reset_points(self) -> bool:
        if self.gold < POINT_RESET_COST:
            self.logs.NewLog("你的金币不足！")
            return False
        old = self.allocated_points
        if old <= 0:
            self.logs.NewLog("你没有已分配的属性点。")
            return False
        self.gold -= POINT_RESET_COST
        self.dmgpoints = 0
        self.defpoints = 0
        self.magicpoints = 0
        self.luckpoints = 0
        self.points_rev += 1
        self.logs.NewLog(f"属性点已重置，返还 {old} 点。")
        self.refresh_unlocks()
        return True

    def respec(self) -> bool:  # legacy API
        return self.reset_points()

    # ------------------------------------------------------------------ inventory
    def _touch_inventory(self) -> None:
        self.inventory_rev += 1

    def _touch_equipment(self) -> None:
        self.equipment_rev += 1

    def _touch_cube(self) -> None:
        self.cube_rev += 1

    def _touch_upgrades(self) -> None:
        self.upgrade_rev += 1

    def _touch_all(self) -> None:
        self.inventory_rev += 1
        self.equipment_rev += 1
        self.cube_rev += 1
        self.upgrade_rev += 1
        self.points_rev += 1

    def inventory_slots_used(self) -> int:
        """Slots used: materials of one type stack into a single slot."""
        materials: set[str] = set()
        used = 0
        for it in self.inventory:
            if it.is_material:
                materials.add(it.id)
            else:
                used += 1
        return used + len(materials)

    def can_add_item(self, it: item) -> bool:
        if it.is_potion or it.is_upgrade:
            return True
        if it.is_material:
            if any(existing.is_material and existing.id == it.id for existing in self.inventory):
                return True
        return self.inventory_slots_used() < self.inventory_size

    def add_item(self, new_item: item, log: bool = False) -> bool:
        """Add an item to the inventory, stacking materials."""
        if new_item is None:
            return False
        if new_item.is_potion:
            if new_item.id.endswith("1"):
                if self.manapotions >= MAX_POTIONS:
                    self.logs.NewLog("药水已到达堆叠上限")
                    return False
                self.manapotions += 1
            else:
                if self.potions >= MAX_POTIONS:
                    self.logs.NewLog("药水已到达堆叠上限")
                    return False
                self.potions += 1
            return True
        if new_item.is_upgrade:
            idx = new_item.talisman_index
            if idx is None or not 0 <= idx < 5:
                return False
            if self.slot.UpgradeSlot[idx] is not None:
                return False
            self.slot.UpgradeSlot[idx] = new_item
            self._touch_upgrades()
            return True
        if not self.can_add_item(new_item):
            self.logs.NewLog("背包已满")
            return False

        if new_item.is_material:
            for existing in self.inventory:
                if existing.is_material and existing.id == new_item.id:
                    existing.value += new_item.value
                    self._touch_inventory()
                    return True
            self.inventory.append(new_item)
        else:
            self.inventory.append(new_item)
        self._touch_inventory()
        if log:
            self.logs.NewLog(f"你拾取了 {new_item.full_name}。")
        return True

    def GetItem(self, GotItem: item) -> bool:  # legacy API
        return self.add_item(GotItem)

    def GetPotion(self, GotPotion: item) -> None:  # legacy API
        self.add_item(GotPotion)

    def remove_item(self, target: item) -> bool:
        try:
            self.inventory.remove(target)
        except ValueError:
            return False
        self._touch_inventory()
        return True

    def sell_item(self, target: item | int) -> int:
        """Sell one item (or one unit of a material stack). Returns gold gained."""
        if isinstance(target, int):
            if not 0 <= target < len(self.inventory):
                return 0
            target = self.inventory[target]
        if target not in self.inventory:
            return 0
        price = target.sell_price
        if target.is_material and target.value > 1:
            target.value -= 1
        else:
            self.inventory.remove(target)
        self.gold += price
        self._touch_inventory()
        return price

    def sell_all(self) -> int:
        """Sell magic + rare equipment only, like the original #sell-all."""
        gained = 0
        kept: list[item] = []
        for it in self.inventory:
            if it.tier in ("tier-legendary", "tier-demonic", "material", "tier-unique"):
                kept.append(it)
                continue
            if it.tier == "tier-rare":
                gained += int(math.floor(it.value * 200))
            elif it.tier == "tier-magic":
                gained += int(math.floor(it.value * 10))
            else:
                gained += 3000
        self.inventory = kept
        if gained:
            self.gold += gained
            self.logs.NewLog(f"批量出售获得 {fmt_num(gained)} 金币。")
        else:
            self.logs.NewLog("没有可以批量出售的装备。")
        self._touch_inventory()
        return gained

    @property
    def inventory_cost(self) -> int:
        return int(self.inventory_size ** 4)

    def buy_space(self) -> bool:
        cost = self.inventory_cost
        if self.gold < cost:
            self.logs.NewLog("你的金币不足！")
            return False
        self.gold -= cost
        self.inventory_size += INVENTORY_STEP
        self.logs.NewLog(f"背包扩容至 {self.inventory_size} 格。")
        return True

    # --------------------------------------------------------------- equipment
    def _equip_slot_index(self, slot_ref: str | int) -> Optional[int]:
        if isinstance(slot_ref, int):
            return slot_ref if 0 <= slot_ref < len(SLOT_ORDER) else None
        key = str(slot_ref).lower()
        if key in SLOT_ORDER:
            return SLOT_ORDER.index(key)
        for idx, equip_type in enumerate(EQUIP_TYPE_BY_SLOT.values()):
            if key == equip_type.lower():
                return idx
        return None

    def equip(self, index_or_item: int | item) -> bool:
        if isinstance(index_or_item, int):
            if not 0 <= index_or_item < len(self.inventory):
                return False
            target = self.inventory[index_or_item]
            pos = index_or_item
        else:
            target = index_or_item
            if target not in self.inventory:
                return False
            pos = self.inventory.index(target)
        if not target.is_equipment:
            self.logs.NewLog("这不是一件装备。")
            return False
        slot_idx = target.slot_index
        if slot_idx is None or not 0 <= slot_idx < len(SLOT_ORDER):
            return False
        current = self.slot.EquipmentSlot[slot_idx][1]
        self.inventory.pop(pos)
        if current is not None:
            self.inventory.append(current)
        self.slot.EquipmentSlot[slot_idx][1] = target
        self._touch_inventory()
        self._touch_equipment()
        self.refresh_unlocks()
        return True

    def unequip(self, slot_ref: str | int) -> bool:
        idx = self._equip_slot_index(slot_ref)
        if idx is None:
            return False
        current = self.slot.EquipmentSlot[idx][1]
        if current is None:
            return False
        if not self.can_add_item(current):
            self.logs.NewLog("背包已满")
            return False
        self.slot.EquipmentSlot[idx][1] = None
        self.add_item(current, log=False)
        self._touch_equipment()
        self.refresh_unlocks()
        return True

    def move_equipment_to_cube(self, slot_ref: str | int) -> bool:
        """Move an equipped item directly into the crafting cube."""
        idx = self._equip_slot_index(slot_ref)
        if idx is None:
            return False
        current = self.slot.EquipmentSlot[idx][1]
        if current is None:
            return False
        cube = self._cube_compact()
        if len(cube) >= MAX_CUBE:
            oldest = cube.pop(0)
            if not self.add_item(oldest, log=False):
                return False
            self._touch_cube()
        self.slot.EquipmentSlot[idx][1] = None
        cube.append(current)
        self._write_cube(cube)
        self._touch_equipment()
        self._touch_cube()
        self.refresh_unlocks()
        return True

    # -------------------------------------------------------------------- cube
    def _cube_compact(self) -> list[item]:
        return [it for it in self.slot.CrafterSlot if it is not None]

    def _write_cube(self, items: Iterable[item]) -> None:
        items = list(items)
        self.slot.CrafterSlot = items[:MAX_CUBE] + [None] * max(0, MAX_CUBE - len(items))

    @property
    def cube(self) -> list[item]:
        return self._cube_compact()

    def to_cube(self, index_or_item: int | item) -> bool:
        """Move one unit/item from the inventory into the crafting cube."""
        if isinstance(index_or_item, int):
            if not 0 <= index_or_item < len(self.inventory):
                return False
            target = self.inventory[index_or_item]
            pos = index_or_item
        else:
            target = index_or_item
            if target not in self.inventory:
                return False
            pos = self.inventory.index(target)

        # Extract the unit first.  For a material stack this decrements the stack.
        if target.is_material and target.value > 1:
            target.value -= 1
            moved = item("materials", target.id, 1, tier="material", name=target.name)
        else:
            moved = self.inventory.pop(pos)

        cube = self._cube_compact()
        if len(cube) >= MAX_CUBE:
            oldest = cube.pop(0)
            if not self.add_item(oldest, log=False):
                # Roll the extracted item back and abort.
                if moved.is_material:
                    self._merge_material_back(moved)
                else:
                    self.inventory.append(moved)
                self._touch_inventory()
                self.logs.NewLog("背包已满，无法将合成区物品取出。")
                return False
        cube.append(moved)
        self._write_cube(cube)
        self._touch_inventory()
        self._touch_cube()
        return True

    def _merge_material_back(self, moved: item) -> None:
        for existing in self.inventory:
            if existing.is_material and existing.id == moved.id:
                existing.value += moved.value
                return
        self.inventory.append(moved)

    def ToCrafterSlot(self, index: int) -> bool:  # legacy API
        return self.to_cube(index)

    def take_from_cube(self, index: int) -> bool:
        cube = self._cube_compact()
        if not 0 <= index < len(cube):
            return False
        target = cube[index]
        if not self.can_add_item(target):
            self.logs.NewLog("背包已满")
            return False
        cube.pop(index)
        self._write_cube(cube)
        self.add_item(target, log=False)
        self._touch_cube()
        return True

    def clear_cube(self) -> bool:
        cube = self._cube_compact()
        if not cube:
            return True
        # Check capacity for the whole batch first, then apply, so a failed
        # multi-item move cannot leave partially merged material stacks.
        existing_material_ids = {it.id for it in self.inventory if it.is_material}
        new_material_ids: set[str] = set()
        non_material_count = 0
        for it in cube:
            if it.is_material:
                if it.id not in existing_material_ids:
                    new_material_ids.add(it.id)
            else:
                non_material_count += 1
        used = sum(1 for x in self.inventory if not x.is_material) + len(existing_material_ids)
        if used + len(new_material_ids) + non_material_count > self.inventory_size:
            self.logs.NewLog("背包已满")
            return False

        for it in cube:
            if it.is_material:
                existing = next(
                    (x for x in self.inventory if x.is_material and x.id == it.id),
                    None,
                )
                if existing is not None:
                    existing.value += it.value
                else:
                    self.inventory.append(it)
            else:
                self.inventory.append(it)
        self._write_cube([])
        self._touch_inventory()
        self._touch_cube()
        return True

    def ClearCrafterSlot(self) -> bool:  # legacy API
        return self.clear_cube()

    # ---------------------------------------------------------------- crafting
    def _rnd(self, min_value: float, max_value: float) -> int:
        return rnd(min_value, max_value, self.rng)

    def _cube_equipment(self, equip_type: str) -> list[item]:
        return [
            it
            for it in self._cube_compact()
            if it.is_equipment and it.name == equip_type
        ]

    def unique_check(self, name: str) -> bool:
        """Original uniqueCheck: no item of that game-name in inventory or cube."""
        return not any(it.name == name for it in self.inventory) and not any(
            it.name == name for it in self._cube_compact()
        )

    def craft(self) -> bool:
        """Consume the cube according to the original recipe order.

        Order (main.js / crafting.js):
          1. demonic equipment (magic gear, or rare gear with T4; + Coal + material)
          2. magna potion (2 magic gloves + magic staff + 20 health potions)
          3. dragon sacrifice (3 identical non-coal materials + 1 dragon -> Coal)
          4. crystal conversion (Crystal + non-crystal materials -> random material)
          5. legendary equipment (magic + rare same type + Crystal)
          6. talismans (necklace + 2 Crystals, in strict order)
        """
        self.refresh_unlocks()
        cube = self._cube_compact()
        if not cube:
            self.logs.NewLog("请先将材料放入合成区。")
            return False
        if not self.crafting_enabled:
            self.logs.NewLog(f"幸运值达到 {CRAFT_LUCK_REQ + 1} 后才能解锁合成。")
            return False

        # 1. Demonic equipment -------------------------------------------------
        for equip_type in ("Armor", "Weapon", "Helmet", "Staff", "Gloves"):
            allowed = {"tier-magic"}
            if self.has_talisman(4):
                allowed.add("tier-rare")
            candidates = [it for it in self._cube_equipment(equip_type) if it.tier in allowed]
            if not candidates:
                continue
            if not any(it.is_material and it.name == "Coal" for it in cube):
                continue
            material_name = EQUIP_TO_MATERIAL[equip_type]
            if not any(it.is_material and it.name == material_name for it in cube):
                continue
            equip = candidates[0]
            base = 4 + (1 if self.has_talisman(3) else 0)
            value = int(equip.value * base + self._rnd(1, self.level))
            value = max(balance.MIN_EQUIPMENT_VALUE, value)
            out = item(
                "equipment",
                f"41{SLOT_INDEX_BY_EQUIP_TYPE[equip_type]}",
                value,
                tier="tier-demonic",
            )
            if not self.can_add_item(out):
                self.logs.NewLog("背包已满")
                return False
            self._write_cube([])
            self.add_item(out, log=False)
            self._touch_cube()
            self.logs.NewLog("你合成了一个恶魔物品！")
            return True

        # 2. Magna potion ------------------------------------------------------
        magic_gloves = [
            it for it in cube if it.is_equipment and it.name == "Gloves" and it.tier == "tier-magic"
        ]
        magic_staff = [
            it for it in cube if it.is_equipment and it.name == "Staff" and it.tier == "tier-magic"
        ]
        if len(magic_gloves) >= 2 and len(magic_staff) >= 1 and self.potions >= 20:
            self.potions -= 20
            self.manapotions = min(MAX_POTIONS, self.manapotions + 20)
            self._write_cube([])
            self._touch_cube()
            self.logs.NewLog("你制造出了魔法药水！")
            return True

        # 3. Sacrifice a dragon for Coal --------------------------------------
        for material_name in ("Feather", "Eye", "Wing", "Leg", "Crystal", "Claw"):
            same = [it for it in cube if it.is_material and it.name == material_name]
            if len(same) >= 3 and self.mercs[3] >= 1:
                coal = item("materials", MATERIAL_ID["Coal"], 1, name="Coal")
                if not self.can_add_item(coal):
                    self.logs.NewLog("背包已满")
                    return False
                self.mercs[3] -= 1
                if self.mercs[3] == 0:
                    self._merc_started[3] = -1.0
                self._write_cube([])
                self.add_item(coal, log=False)
                self._touch_cube()
                self.logs.NewLog("你牺牲了一条龙换取了煤！")
                return True

        # 4. Crystal conversion ------------------------------------------------
        crystals = [it for it in cube if it.is_material and it.name == "Crystal"]
        # In the original, necklaces are tier "material" too, so they count as
        # the non-Crystal ingredient.  The whole cube is consumed, including
        # any equipment that was mixed in; the guide/help warns about this.
        other_materials = [
            it
            for it in cube
            if (it.is_material and it.name != "Crystal") or it.is_accessory
        ]
        if len(crystals) == 1 and len(other_materials) >= 1:
            last_type = other_materials[0].name
            choices = ["Coal", "Wing", "Eye", "Feather", "Claw", "Leg"]
            itype = last_type
            guard = 0
            while itype == last_type and guard < 100:
                itype = choices[self._rnd(1, 6) - 1]
                guard += 1
            out = item("materials", MATERIAL_ID[itype], 1, name=itype)
            if not self.can_add_item(out):
                self.logs.NewLog("背包已满")
                return False
            self._write_cube([])
            self.add_item(out, log=False)
            self._touch_cube()
            self.logs.NewLog("你转化出了一种材料！")
            return True

        # 5. Legendary equipment ----------------------------------------------
        for equip_type in ("Weapon", "Armor", "Helmet", "Gloves", "Staff"):
            magic_eq = [it for it in self._cube_equipment(equip_type) if it.tier == "tier-magic"]
            rare_eq = [it for it in self._cube_equipment(equip_type) if it.tier == "tier-rare"]
            if not (
                magic_eq
                and rare_eq
                and any(it.is_material and it.name == "Crystal" for it in cube)
            ):
                continue
            value = int(self._rnd(self.level * 1.5, self.level * 3))
            if equip_type == "Helmet":
                value = int(math.floor(value / 2))
            value = max(balance.MIN_EQUIPMENT_VALUE, value)
            out = item(
                "equipment",
                f"31{SLOT_INDEX_BY_EQUIP_TYPE[equip_type]}",
                value,
                tier="tier-legendary",
            )
            if not self.can_add_item(out):
                self.logs.NewLog("背包已满")
                return False
            self._write_cube([])
            self.add_item(out, log=False)
            self._touch_cube()
            self.logs.NewLog("你变换出了一件物品！")
            return True

        # 6. Talismans ---------------------------------------------------------
        if self.talisman_count < 5:
            idx = self.talisman_count
            wanted_necklace = NECKLACE_NAMES[idx]
            necklace = next(
                (it for it in cube if it.is_accessory and it.name == wanted_necklace and it.value == 140),
                None,
            )
            if necklace is not None and len(crystals) == 2:
                talisman = item(
                    "upgrade",
                    TALISMAN_IDS[idx],
                    0,
                    name=TALISMAN_NAMES[idx],
                )
                self.slot.UpgradeSlot[idx] = talisman
                self._write_cube([])
                self._touch_cube()
                if idx == 4:
                    self.bone_stacks += 1
                self._recompute_prestige()
                self._touch_upgrades()
                self.refresh_unlocks()
                self.logs.NewLog(f"你制造出了古老护身符「{TALISMAN_CN[idx]}」！")
                return True

        self.logs.NewLog("制作失败：没有匹配的配方。")
        return False

    def CraftByRecipe(self) -> bool:  # legacy API
        return self.craft()

    # -------------------------------------------------------------- equipment cost
    def merc_price(self, index: int) -> int:
        count = self.mercs[index]
        return int(MERC_BASE_PRICE[index] + js_round(count ** MERC_PRICE_POWER[index]))

    def merc_dps(self, index: int) -> int:
        return self.mercs[index] * MERC_DPS[index]

    # ------------------------------------------------------------------ spells
    def spell_cost(self, name: str) -> int:
        info = SPELL_INFO[name]
        reduced = math.floor(self.magic / 10)
        return int(math.floor(info["cost_base"] * (1 - reduced / (900 + reduced))))

    def spell_remaining(self, name: str, now: Optional[float] = None) -> float:
        now = _now(now)
        until = getattr(self, f"{name}_until", 0.0)
        return max(0.0, until - now)

    def is_frozen(self, now: Optional[float] = None) -> bool:
        return _now(now) < self.freeze_until

    def is_enchant_active(self, now: Optional[float] = None) -> bool:
        return _now(now) < self.enchant_until

    def is_poison_active(self, now: Optional[float] = None) -> bool:
        return _now(now) < self.poison_until

    def is_wealth_active(self, now: Optional[float] = None) -> bool:
        return _now(now) < self.wealth_until

    def effective_luck(self, now: Optional[float] = None) -> float:
        return self.luck * 2 if self.is_wealth_active(now) else self.luck

    def spell_available(self, name: str, now: Optional[float] = None) -> bool:
        info = SPELL_INFO[name]
        if self.magic < info["req"]:
            return False
        if not (self.mana > self.spell_cost(name)):
            return False
        if info["duration"] > 0 and self.spell_remaining(name, now) > 0:
            return False
        return True

    def current_dmg(self, now: Optional[float] = None) -> float:
        return self.dmg * 3 if self.is_enchant_active(now) else self.dmg

    def drink_potion(self) -> bool:
        """Drink one health potion: +10 HP, only when below 100."""
        if self.hp < MAX_HP and self.potions > 0:
            self.hp = min(MAX_HP, self.hp + 10.0)
            self.potions -= 1
            return True
        return False

    def drink_mana_potion(self) -> bool:
        """Drink one mana potion: +10 MP, only when below 100."""
        if self.mana < MAX_MANA and self.manapotions > 0:
            self.mana = min(MAX_MANA, self.mana + 10.0)
            self.manapotions -= 1
            return True
        return False

    # ----------------------------------------------------------- reset / save
    def reset_progress(self) -> None:
        """Reset game progress like the original cookie reset; keep prestige."""
        floor = self._prestige_floor
        bones = self.bone_stacks
        rng = self.rng
        self.__init__(prestige=floor, rng=rng)
        self.bone_stacks = bones
        self._recompute_prestige()
        self.last_tier_log = 0
        self.logs.NewLog("游戏已重置，声望已保留。")
        self._touch_all()

    def update(self) -> None:
        """Clamp values and refresh unlock flags (called by :meth:`rat.tick`)."""
        self.refresh_level()
        self.hp = max(0.0, min(MAX_HP, float(self.hp)))
        self.mana = max(0.0, min(MAX_MANA, float(self.mana)))
        self.potions = max(0, min(MAX_POTIONS, int(self.potions)))
        self.manapotions = max(0, min(MAX_POTIONS, int(self.manapotions)))
        for idx in range(4):
            self.mercs[idx] = max(0, int(self.mercs[idx]))
        if self.gold < 0:
            self.gold = 0
        self.refresh_unlocks()

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": SAVE_VERSION,
            "saved_at": time.time(),
            "level": self.level,
            "exp": self.exp,
            "gold": self.gold,
            "hp": self.hp,
            "mana": self.mana,
            "potions": self.potions,
            "manapotions": self.manapotions,
            "inventory": [it.to_dict() for it in self.inventory],
            "cube": [it.to_dict() for it in self._cube_compact()],
            "equipment": {
                name: (it.to_dict() if it is not None else None)
                for name, it in self.slot.EquipmentSlot
            },
            "upgrades": [
                (it.to_dict() if it is not None else None) for it in self.slot.UpgradeSlot
            ],
            "allocations": {
                "dmg": self.dmgpoints,
                "def": self.defpoints,
                "magic": self.magicpoints,
                "luck": self.luckpoints,
            },
            "inventory_size": self.inventory_size,
            "mercs": list(self.mercs),
            "prestige_floor": self._prestige_floor,
            "prestige": self.prestige,
            "bone_stacks": self.bone_stacks,
            "crafting_unlocked": self._crafting_unlocked,
            "talismans_unlocked": self._talismans_unlocked,
            "loot_filters": dict(self.loot_filters),
            "logs": self.logs.to_list()[-60:],
        }

    def _apply_dict(self, data: dict[str, Any]) -> None:
        self.exp = data.get("exp", 0)
        # The original recomputes the level from exp whenever exp > 0.
        if self.exp and float(self.exp) > 0:
            self.level = self.level_for_exp(float(self.exp))
        else:
            self.level = max(1, int(data.get("level", 1)))
        self.gold = int(data.get("gold", 0))
        self.hp = float(data.get("hp", MAX_HP))
        self.mana = float(data.get("mana", MAX_MANA))
        self.potions = int(data.get("potions", 0))
        self.manapotions = int(data.get("manapotions", 0))
        self.inventory_size = max(INVENTORY_BASE, int(data.get("inventory_size", INVENTORY_BASE)))

        self.inventory = [item.from_dict(x) for x in data.get("inventory", [])]

        cube_dicts = data.get("cube", [])
        cube_items = [item.from_dict(x) for x in cube_dicts][:MAX_CUBE]
        self._write_cube(cube_items)

        equipment = data.get("equipment", {})
        for idx, (name, _) in enumerate(self.slot.EquipmentSlot):
            entry = equipment.get(name) if isinstance(equipment, dict) else None
            if entry:
                self.slot.EquipmentSlot[idx][1] = item.from_dict(entry)

        upgrades = data.get("upgrades", [])
        for idx in range(5):
            entry = upgrades[idx] if idx < len(upgrades) else None
            self.slot.UpgradeSlot[idx] = item.from_dict(entry) if entry else None

        allocations = data.get("allocations", {})
        self.dmgpoints = int(allocations.get("dmg", 0))
        self.defpoints = int(allocations.get("def", 0))
        self.magicpoints = int(allocations.get("magic", 0))
        self.luckpoints = int(allocations.get("luck", 0))

        mercs = data.get("mercs", [0, 0, 0, 0])
        self.mercs = [max(0, int(mercs[i])) if i < len(mercs) else 0 for i in range(4)]

        self._prestige_floor = max(0, int(data.get("prestige_floor", data.get("prestige", 0))))
        self.prestige = max(self._prestige_floor, int(data.get("prestige", 0)))
        self.bone_stacks = max(0, int(data.get("bone_stacks", 0)))
        self._crafting_unlocked = bool(data.get("crafting_unlocked", False))
        self._talismans_unlocked = bool(data.get("talismans_unlocked", False))

        filters = data.get("loot_filters", {})
        if isinstance(filters, dict):
            for key in ("magic", "rare", "legendary", "material"):
                if key in filters:
                    self.loot_filters[key] = bool(filters[key])

        saved_logs = data.get("logs", [])
        if saved_logs:
            self.logs.from_list(saved_logs)

        self.last_tier_log = self.level // 10
        self._recompute_prestige()
        self._sync_timers()
        self.update()

    def save(self, path: str | Path | None = None) -> bool:
        target = Path(path) if path is not None else DEFAULT_SAVE_PATH
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            tmp = target.with_name(target.name + ".tmp")
            tmp.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(target)
            self.last_saved_at = time.time()
            return True
        except OSError as exc:  # pragma: no cover - depends on filesystem
            self.logs.NewLog(f"保存失败：{exc}")
            return False

    def load(self, path: str | Path | None = None) -> bool:
        loaded = load_game(path, rng=self.rng)
        if loaded is None:
            return False
        self.__dict__.update(loaded.__dict__)
        self._touch_all()
        return True


# ---------------------------------------------------------------------------
# Combat / mercenaries / spells / drop engine
# ---------------------------------------------------------------------------

class rat:
    """Game engine for attacks, drops, mercenaries and spells.

    The original page used global functions (``clk``, ``buyMerc``, spells...).
    Keeping them on a small controller object makes the backend easy to test
    and keeps timers out of the Qt widgets.
    """

    def __init__(self, rng: Any = None) -> None:
        self.rng = rng if rng is not None else random.Random()
        self.difficulty = 1

    # ----------------------------------------------------------------- helpers
    def _rnd(self, min_value: float, max_value: float) -> int:
        return rnd(min_value, max_value, self.rng)

    def _roll(self, n: int) -> bool:
        """roll rnd(1, n) == n."""
        return self._rnd(1, n) == n

    def _js_round(self, value: float) -> int:
        return js_round(value)

    # --------------------------------------------------------------- main click
    def click(
        self,
        player: player,
        parameter: str = "char",
        value: Optional[float] = None,
        now: Optional[float] = None,
        finalize: bool = True,
    ) -> None:
        """Port of the original ``clk(parameter, value)``.

        ``parameter == 'char'`` is a player click (10 iterations with the
        Agility talisman); ``'merc'`` is a mercenary/poison attack tick;
        ``'lightning'`` and ``'meteor'`` are spell bursts.
        """
        now = _now(now)
        self.difficulty = max(1, player.level // 10 + 1)

        if parameter == "char" and player.hp <= 1.0:
            # The original disables the rat button after being knocked out
            # until healing raises HP above 1.
            return

        if value is None or value <= 0:
            value = 1

        repeats = 10 if (parameter == "char" and player.has_talisman(2)) else 1

        for _ in range(repeats):
            mult = 1
            if parameter == "char":
                if not player.is_frozen(now):
                    damage = 1 - player.defence / (player.defence + 100) + player.level / 10 / 200
                    player.hp -= damage
                if player.hp > MAX_HP:
                    player.hp = MAX_HP
                mult = 3 if player.is_enchant_active(now) else 1

            exp_gain = value + player.prestige * PRESTIGE_PER_ATTACK
            gold_gain = 0
            if parameter == "char":
                exp_gain += player.dmg * mult
                gold_gain += self._js_round(self.rng.random() * player.dmg * mult)
                gold_gain += self._js_round(self.rng.random() * value)
            elif parameter == "lightning":
                gold_gain += self._js_round(self.rng.random() * value)
            elif parameter == "meteor":
                pass
            else:  # merc / poison
                gold_gain += self._js_round(self.rng.random() * value)

            player.gold += int(gold_gain)
            # The original only recomputes the level in update(); all attacks
            # of a T2 click (and their item rolls) use the pre-click level.
            player.exp += exp_gain

            if parameter not in ("meteor", "lightning"):
                self._drop_potions(player)
                luck_factor = self._luck_factor(player, now)
                self._drop_items(player, luck_factor, now)

        if parameter == "char" and player.hp < 1.0:
            # Original update(): gold is wiped, HP is clamped to 1, and the
            # player must heal before clicking again.
            player.gold = 0
            player.hp = 1.0
            player.logs.NewLog("你已经被击倒了")
        if finalize:
            player.refresh_level()

    # ------------------------------------------------------------------ drops
    @staticmethod
    def _luck_factor(player: player, now: float) -> float:
        """q = SCALE/(SCALE+luck); 财富 doubles the luck used in the formula."""
        luck = player.luck * 2 if player.is_wealth_active(now) else player.luck
        return balance.LUCK_DROP_SCALE / (balance.LUCK_DROP_SCALE + luck)

    @staticmethod
    def _item_drop_target(luck_factor: float) -> int:
        """Denominator of the equipment frequency roll (1 in N per attack event)."""
        return math.ceil(balance.ITEM_DROP_BASE_DENOM * luck_factor)

    @staticmethod
    def _legendary_drop_target(luck_factor: float) -> int:
        """Denominator of the legendary roll (1 in N per successful item drop)."""
        return math.ceil(balance.LEGENDARY_DROP_DENOM * luck_factor)

    @staticmethod
    def _material_drop_target(luck_factor: float) -> int:
        """Denominator of the material roll (1 in N per successful item drop)."""
        return math.ceil(balance.MATERIAL_DROP_DENOM * luck_factor)

    def _drop_potions(self, player: player) -> None:
        if self._roll(50):
            player.potions = min(MAX_POTIONS, player.potions + 1)
            player.logs.NewLog("你拾取了一个治疗药水。")
        if self._roll(300):
            player.manapotions = min(MAX_POTIONS, player.manapotions + 1)
            player.logs.NewLog("你拾取了一个魔法药水。")

    def _drop_material(self, player: player) -> None:
        material_index = self._rnd(1, 7)  # 1 Coal, 2 Wing, 3 Eye, 4 Feather, 5 Claw, 6 Leg, 7 Crystal
        material_names = ("Coal", "Wing", "Eye", "Feather", "Claw", "Leg", "Crystal")
        name = material_names[material_index - 1]
        new_item = item("materials", MATERIAL_ID[name], 1, name=name)
        if not player.can_add_item(new_item):
            player.logs.NewLog("背包已满")
            return
        player.add_item(new_item, log=False)
        player.logs.NewLog("你拾取了一种材料！")

    def _drop_necklace(self, player: player) -> None:
        # Outer 1/2 roll is consumed even if talismans are not unlocked.
        if self._rnd(1, 2) != 2:
            return
        if not player.talismans_enabled:
            return
        index = player.talisman_count
        if index >= 5:
            return
        chances = (2, 5, 15, 50, 200)
        chosen: Optional[int] = None
        # The original evaluates all five candidates in order; only the one
        # matching talismans.length can ever be selected.
        for candidate in range(5):
            hit = self._rnd(1, chances[candidate]) == chances[candidate]
            if hit and candidate == index and player.unique_check(NECKLACE_NAMES[candidate]):
                chosen = candidate
        if chosen is None:
            return
        new_item = item(
            "accessory",
            f"03{chosen}",
            140,
            tier="tier-unique",
            name=NECKLACE_NAMES[chosen],
        )
        if not player.can_add_item(new_item):
            player.logs.NewLog("背包已满")
            return
        player.add_item(new_item, log=False)
        player.logs.NewLog("你拾取了一条古老的项链！")

    def _roll_equipment(self, player: player, luck_factor: float) -> Optional[item]:
        filters = player.loot_filters
        # Legendary first, then rare; denominators are centrally tuned in balance.py.
        legendary_target = self._legendary_drop_target(luck_factor)
        tier: Optional[str] = None
        if self._roll(legendary_target) and filters.get("legendary", True):
            tier = "tier-legendary"
        else:
            if self._roll(balance.RARE_DROP_DENOM) and filters.get("rare", True):
                tier = "tier-rare"
            else:
                if not filters.get("magic", True):
                    return None
                tier = "tier-magic"

        equipment_index = self._rnd(1, 5)  # 1 Armor, 2 Weapon, 3 Helmet, 4 Staff, 5 Gloves
        equip_names = ("Armor", "Weapon", "Helmet", "Staff", "Gloves")
        equip_type = equip_names[equipment_index - 1]
        level = player.level
        if tier == "tier-magic":
            value = math.floor(self._rnd(level / 2, level))
        elif tier == "tier-rare":
            value = math.floor(self._rnd(level, level * 1.5))
        else:
            value = math.floor(self._rnd(level * 1.5, level * 3))
        if equip_type == "Helmet":
            value = int(math.floor(value / 2))
        value = max(balance.MIN_EQUIPMENT_VALUE, int(value))
        slot_idx = SLOT_INDEX_BY_EQUIP_TYPE[equip_type]
        rarity_digit = TIER_TO_RARITY[tier]
        return item(
            "equipment",
            f"{rarity_digit}1{slot_idx}",
            value,
            tier=tier,
            name=equip_type,
        )

    def _drop_items(self, player: player, luck_factor: float, now: float) -> None:
        # Frequency roll: tuned in balance.py (2% base, more with luck/wealth).
        drop_target = self._item_drop_target(luck_factor)
        if not self._roll(drop_target):
            return
        filters = player.loot_filters

        if player.luck > CRAFT_LUCK_REQ:
            self._drop_necklace(player)
            # Materials need a second frequency roll, and the orange checkbox.
            material_roll = self._roll(self._material_drop_target(luck_factor))
            if material_roll and filters.get("material", True):
                self._drop_material(player)

        new_item = self._roll_equipment(player, luck_factor)
        if new_item is None:
            return
        if not player.can_add_item(new_item):
            player.logs.NewLog("背包已满")
            return
        player.add_item(new_item, log=False)
        player.logs.NewLog("你拾取了一件物品！")

    # ------------------------------------------------------------------ spells
    def spell(self, player: player, name: str, now: Optional[float] = None) -> bool:
        now = _now(now)
        if name not in SPELL_INFO:
            return False
        info = SPELL_INFO[name]
        if player.magic < info["req"]:
            return False
        cost = player.spell_cost(name)
        if not (player.mana > cost):
            return False
        if info["duration"] > 0 and player.spell_remaining(name, now) > 0:
            return False

        player.mana -= cost
        if player.mana < 0:
            player.mana = 0

        if name == "freeze":
            player.freeze_until = now + info["duration"]
            player.logs.NewLog(f"老鼠将被冰冻 {int(info['duration'])} 秒。")
        elif name == "enchant":
            player.enchant_until = now + info["duration"]
            player.logs.NewLog(f"你的攻击力在 {int(info['duration'])} 秒内增加三倍。")
        elif name == "lightning":
            power = int(player.magic * 21)
            self.click(player, "lightning", power, now=now)
            player.logs.NewLog(f"你利用闪电击杀了 {power} 只老鼠。")
        elif name == "meteor":
            power = int(player.magic * 181)
            self.click(player, "meteor", power, now=now)
            player.logs.NewLog(f"你使用流星击杀了 {power} 只老鼠。")
        elif name == "poison":
            player.poison_until = now + info["duration"]
            power = int(player.magic * 7)
            player.logs.NewLog(f"老鼠已中毒，每秒受到 {power} 点伤害，持续 {int(info['duration'])} 秒。")
        elif name == "wealth":
            player.wealth_until = now + info["duration"]
            player.logs.NewLog(f"财富生效：幸运值在 {int(info['duration'])} 秒内翻倍。")
        return True

    # ------------------------------------------------------------- mercenaries
    def buy_merc(self, player: player, index: int, now: Optional[float] = None) -> bool:
        if not 0 <= index < 4:
            return False
        now = _now(now)
        price = player.merc_price(index)
        if player.gold < price:
            return False
        was_zero = player.mercs[index] == 0
        player.gold -= price
        player.mercs[index] += 1
        if was_zero:
            player._merc_started[index] = now
        return True

    def merc_lifetime(self, player: player, index: int) -> Optional[float]:
        """Lifetime in seconds, including the Endurance talisman and goblin DEF quirk."""
        base = MERC_LIFETIME[index]
        if base is None:
            return None
        endurance = player.has_talisman(1)
        if index == 1:
            # Original killgoblin(): n - goblinTimer > 30000 + def*60.
            # With Endurance the check runs every 300 s, so the effective
            # lifetime is 300 s; otherwise armour adds 0.06 s per point.
            if endurance:
                return 300.0
            return 30.0 + player.defence * 0.06
        if index == 0:
            return base * (10.0 if endurance else 1.0)
        if index == 2:
            return base * (10.0 if endurance else 1.0)
        return base

    # ------------------------------------------------------------------- tick
    def tick(self, player: player, now: Optional[float] = None) -> None:
        """Advance timers: healing, merc/poison attacks, merc deaths, spell expiry."""
        now = _now(now)
        player.refresh_unlocks()
        self.difficulty = max(1, player.level // 10 + 1)

        # Health regeneration: +1 HP every 3 seconds, only below 100.
        if player._next_heal <= 0:
            player._next_heal = now + 3.0
        guard = 0
        while now >= player._next_heal and guard < 1000:
            if player.hp < MAX_HP:
                player.hp = min(MAX_HP, player.hp + 1.0)
            player._next_heal += 3.0
            guard += 1
        if now - player._next_heal > 3.0:
            player._next_heal = now + 3.0

        # Mercenary and poison attacks, once per second (each merc type is a
        # separate clk('merc', power) call in the original).
        if player._next_attack <= 0:
            player._next_attack = now + 1.0
        attacks = 0
        while now >= player._next_attack and attacks < 600:
            attack_time = player._next_attack
            for index, count in enumerate(player.mercs):
                if count > 0:
                    power = count * MERC_DPS[index]
                    if power > 0:
                        self.click(
                            player, "merc", power, now=attack_time, finalize=False
                        )
            if player.poison_until and attack_time <= player.poison_until:
                power = int(player.magic * 7)
                if power > 0:
                    self.click(
                        player, "merc", power, now=attack_time, finalize=False
                    )
            player._next_attack += 1.0
            attacks += 1
        if now - player._next_attack > 2.0:
            player._next_attack = now + 1.0

        # Mercenary deaths.
        frozen = player.is_frozen(now)
        for index in range(4):
            if player.mercs[index] <= 0:
                continue
            lifetime = self.merc_lifetime(player, index)
            if lifetime is None:
                continue
            started = player._merc_started[index]
            if started < 0:
                player._merc_started[index] = now
                continue
            if now - started >= lifetime and not frozen:
                player.mercs[index] -= 1
                if index == 2:
                    refund = player.merc_price(index) // 2
                    player.gold += refund
                    player.logs.NewLog("一个石像人死亡。你回收了它 50% 的金钱。")
                elif index == 0:
                    player.logs.NewLog("一个骷髅已散架。")
                elif index == 1:
                    player.logs.NewLog("一个地精死亡。")
                player._merc_started[index] = now if player.mercs[index] > 0 else -1.0

        # Expire spell effects and clamp state.
        if player.freeze_until and now >= player.freeze_until:
            player.freeze_until = 0.0
        if player.enchant_until and now >= player.enchant_until:
            player.enchant_until = 0.0
        if player.poison_until and now >= player.poison_until:
            player.poison_until = 0.0
        if player.wealth_until and now >= player.wealth_until:
            player.wealth_until = 0.0
        player.update()


# ---------------------------------------------------------------------------
# Save/load convenience
# ---------------------------------------------------------------------------

def load_game(path: str | Path | None = None, rng: Any = None) -> Optional[player]:
    """Load a save file and return a fresh player, or None if unavailable."""
    target = Path(path) if path is not None else DEFAULT_SAVE_PATH
    try:
        raw = target.read_text(encoding="utf-8")
        data = json.loads(raw)
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    loaded = player(rng=rng)
    try:
        loaded._apply_dict(data)
    except (TypeError, ValueError, KeyError, AttributeError):
        return None
    return loaded


def save_game(player_obj: player, path: str | Path | None = None) -> bool:
    return player_obj.save(path)
