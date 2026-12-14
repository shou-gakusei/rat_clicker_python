# Original frontend behavior spec — 无尽的灭鼠大战中文版 (17yy "Rat Clicker")

Audit of the saved 17yy wrapper page and the original game JavaScript. This document is the
behavioral reference for the Python/PyQt recreation. It describes **what the original code
actually does**, including its bugs, and recommends in §8 which quirks to reproduce and which
to fix.

**The audit covered only the original frontend. No other repository file was modified.**

> **Implementation note (2026-12-15):** the playable recreation currently uses the
> deliberately tuned drop rates and minimum equipment value documented in
> [`docs/balance-notes.md`](balance-notes.md) (v2 balance). This audit continues to describe the
> original 17yy frontend; §8's "faithful vs fixed" recommendations remain the reference for
> non-balance behavior.

## Sources and line-reference conventions

| Alias | File |
|---|---|
| `main.js` | `无尽的灭鼠大战中文版在线玩 - 17yy小游戏_files/main.js.下载` (1409 lines) |
| `crafting.js` | `.../crafting.js.下载` (154 lines) |
| `magic.js` | `.../magic.js.下载` (312 lines) |
| `init.js` | `.../init.js.下载` (136 lines) |
| `cookie.js` | `.../cookie.js.下载` (126 lines) |
| `embed.html` | `.../embed.html` (175 lines) — the actual game document loaded in the wrapper iframe |
| `style.css` | `.../style.css` (340 lines) |
| `page.html` | `无尽的灭鼠大战中文版在线玩 - 17yy小游戏.html` (GBK; decoded for this audit; guide at lines 190–221) |

The wrapper loads `embed.html` in an iframe (`page.html:120`). `embed.html` loads the scripts in
this order: `cookie.js`, `init.js`, `magic.js`, `main.js`, `crafting.js`
(`embed.html:18–22`). The game page itself is UTF-8; the 17yy wrapper is GBK. The standalone
`_frontend_preview.html` was not present in the workspace at audit time and is not relied on.

Notation used below:

- `U` = uniform random in `[0,1)`; `floor`/`ceil` are mathematical; `round` is JS `Math.round`
  (`floor(x+0.5)` for the non-negative values here).
- `rnd(a,b) = floor(U*(b-a+1)+a)` (`main.js:67–70`). Note `a`/`b` may be non-integers; see §2.5.
- `lvl`, `exp`, `gold`, `hp`, `mana`, `dmg`, `def`, `magic`, `luck`, `prestige` are the game's
  globals defined in `init.js:16–136` and recomputed in `main.js:576–872`.
- **Attack event** = one executed body of `clk()`: one attack inside a click (10 per click with
  T2), one mercenary tick, one poison tick, or one lightning/meteor cast. Drop and EXP rolls are
  per attack event, not per point of damage.
- **Raw luck** = `luck` global; **effective luck** = `2*luck` while Wealth is active.
- `T1..T5` = the five talismans, in craft order (Endurance, Agility, Blacksmithing, Enchantment,
  The Ancients). `checkT(n)` is true iff talisman `n` is owned (`main.js:1347–1353`).
- Tiers: `tier-magic` (blue), `tier-rare` (yellow), `tier-legendary` (orange),
  `tier-demonic` (purple), `material` (orange; includes necklaces). Necklaces also get the CSS
  class `tier-unique` (green) (`main.js:550–557`, `style.css:204–223`).
- `p` below means `prestige`; `m` means `magic`; `D` means the click attack value after
  Enchantment.

---

## 0. Quick reference

### 0.1 Initial state (`init.js:50–77`, `93–105`)

| State | Initial / reset value |
|---|---|
| level / exp / gold | `1` / `0` / `0` |
| HP / mana | `100` / `100` |
| potions / mana potions | `0` / `0` |
| weapon, armor, helmet, staff, gloves | `null` |
| inventory / cube | `[]` / `[]` |
| inventory size | `8` |
| dmgpoints / defpoints / magicpoints / luckpoints / points | `0` / `0` / `0` / `0` / `0` |
| merc counts (skeleton, goblin, golem, dragon) | `0, 0, 0, 0` |
| craftingEnabled / talismansEnabled | `false` / `false` |
| talismans | `[]` |
| prestige / bone_stacks | `0` / `0` |
| derived dmg / def / magic / luck | `1` / `0` / `0` / `0` |
| ratExp / ratGold / ratio | `1` / `1` (unused) / `0.32` |
| craftLuckReq / numTalismans | `99` (so unlock at raw luck ≥100) / `5` |

`inventoryCost` and the four `mercPrice*` globals are uninitialised until the first `update()`
tick 20 ms after load (`init.js:114–117, 132`; `main.js:582, 713–716`). This matters for the
golem-on-reload bug (§4.4, B8) and for any click that arrives before the first tick (B32).

### 0.2 Timers and loops

| Loop | Period | Reference |
|---|---|---|
| `update()` — UI, level, prices, derived stats, death, spell checks | 20 ms | `main.js:1096`, `576–872` |
| `heal()` — `hp += 1` if `hp < 100` | 3,000 ms | `main.js:562–571` |
| cookie save of all persistent globals | 10,000 ms | `cookie.js:1–43` |
| each mercenary type attacks (`clk('merc', count*DPS)`) | 1,000 ms per type | `main.js:1157–1191` |
| poison ticks (`clk('merc', magic*7)`) while active | 1,000 ms | `magic.js:258–266` |
| skeleton death check | recursive `setTimeout`, 15 s / 150 s with T1 | `main.js:1198–1216` |
| goblin death check | recursive `setTimeout`, 30 s / 300 s with T1 | `main.js:1218–1236` |
| golem death check | recursive `setTimeout`, 180 s / 1,800 s with T1 | `main.js:1238–1257` |
| dragon death check | none — immortal | `main.js:1260` |
| spell expiry (`Live` flags, timers) | checked in every `update()` (20 ms) | `magic.js:81–87, 105–111, 146–152, 171–177` |
| version check / possible wipe | once at load | `init.js:2–12` |

### 0.3 Core formulas (all derived in §1–§3)

- `dmg = (weapon ? weapon.val : 1) + dmgpoints`
- `def = (armor ? armor.val : 0) + (helmet ? helmet.val : 0) + defpoints`
- `magic = (staff ? staff.val : 0) + magicpoints`
- `luck = (gloves ? gloves.val : 0) + luckpoints`
- click attacks per click: `10` if T2 else `1`
- HP lost per click attack (unless frozen): `1 - def/(def+100) + lvl/2000`
- click per-attack value: `D = dmg * (enchantLive ? 3 : 1)`
- click per-attack EXP: `D + 1 + 10*p`; expected gold: `D/2 + 0.5`
- merc/poison attack value `P`; EXP: `P + 10*p`; expected gold: `P/2`
- lightning: `P = 21*magic`; EXP `P+10*p`; expected gold `P/2`; no drops
- meteor: `P = 181*magic`; EXP `P+10*p`; no gold, no drops
- `lvl = floor(exp^0.32)` for `exp > 0`; `exp >= lvl^3.125` to be at level `lvl`
- unspent points = `floor(lvl/3) - (dmgpoints+defpoints+magicpoints+luckpoints)`
- spell cost = `floor(base * 900 / (900 + floor(magic/10)))`; cast requires `magic >= req`
  **and** `mana > cost` (strict)
- drop-rate factor `q = 1500/(1500 + L_eff)`; item drop p = `1/ceil(100q)`; legendary
  p = `1/ceil(150q)` per item roll; material p = `1/ceil(100q)^2` per attack event
- prestige from talismans: see §3.7

---

## 1. Combat, HP, mana, EXP, level, gold

### 1.1 Derived stats

Computed once at the end of every `update()` tick (`main.js:818–853`) and used by `clk()` on the
following tick:

| Stat | Formula | Ref |
|---|---|---|
| `def` | `(armor ? armor.val : 0) + (helmet ? helmet.val : 0) + defpoints` | `main.js:818–829` |
| `dmg` | `(weapon ? weapon.val : 1) + dmgpoints` | `main.js:831–837` |
| `magic` | `(staff ? staff.val : 0) + magicpoints` | `main.js:839–845` |
| `luck` | `(gloves ? gloves.val : 0) + luckpoints` | `main.js:847–853` |

Important consequences:

- A `Weapon` with value `0` is possible (see §2.5); equipping it makes `dmg = 0`, which is worse
  than being unarmed (`dmg = 1`).
- An unarmed player still has `dmg = 1 + dmgpoints`; a staff is **not** required for `magic` to be
  non-zero, because `magicpoints` alone counts. This is why hidden hotkeys can cast spells without
  a staff (§5.5, B16).
- Only `weapon.val` affects damage; other equipment does not add attack.
- The UI at `main.js:798–811` prints `dmg`, `def`, `magic`, `luck` **before** these values are
  recomputed at lines 818–853, so the text display is one 20 ms tick behind the value used in
  combat. In practice this is invisible; it is listed for completeness.

### 1.2 The click pipeline (`clk('char')`, `main.js:205–449`)

`#button` calls `clk('char')` (`embed.html:32`; `main.js` click handler). Let:

- `A = 10` if T2 is owned and `parameter == 'char'`, else `A = 1` (`main.js:206–208`).
- `D = dmg * (enchantLive ? 3 : 1)`.
- `value` is initially `undefined`; before the generic EXP/gold block it is forced to `1`
  (`if (!(value > 0)) value = 1`, `main.js:239–242`).

The loop runs `A` times. Each iteration is one **attack event** and executes, in this order:

1. **Rat counter-attack** (`main.js:215–221`), only because `parameter == 'char'`:
   - If `!freezeLive`: `hp -= 1 - def/(def+100) + lvl/10/200` (i.e. `lvl/2000`).
   - If `hp > 100`: `hp = 100` (upper clamp only; `hp` is **not** clamped at 0 here).
2. **Attack EXP/gold** (`main.js:223–232`):
   - `exp += D` (the code writes `dmg*3*ratExp` or `dmg*ratExp`, and `ratExp = 1`).
   - `gold += round(U1 * D)`.
   - (There is no rat HP; the attack always "hits".)
3. The generic block runs for every parameter (`main.js:239–447`):
   - `exp += 1 + 10*prestige` (`ratExp*value + prestige*10` with `ratExp=1`, `value=1`).
   - `gold += round(U2 * 1)` → `0` or `1`, 50/50.
   - Potion roll: `rnd(1,50)==50` → `potions++`, log `你拾取了一个治疗药水.`
   - Mana-potion roll: `rnd(1,300)==300` → `manapotions++`, log `你拾取一个魔法药水.`
   - Drop pipeline (§2) — item drop roll, and if it succeeds, necklace/material rolls and an
     equipment tier roll. **If `#check-blue` is unchecked and the tier falls through to magic,
     the handler executes `return` (line 346) and exits `clk` entirely, aborting any remaining T2
     attacks** (§2.3, B3).
   - Inventory-full checks can log `背包已满` and silently discard the item.

Therefore per click attack (`ratExp=1`):

```
HP loss (if not frozen) = 1 - def/(def+100) + lvl/2000
EXP gain                = D + 1 + 10*prestige
Gold gain               = round(U1*D) + round(U2*1)          E = D/2 + 0.5
```

and with T2, all of the above (HP loss, EXP, gold, potions, drops, early-return bug) happens 10
times per click. T2 is **10 total attacks**, not 1 + 10. T2 does **not** affect mercenary or
poison events.

Notes:

- `lvl` is not recomputed during the click loop; all 10 attacks use the level from the previous
  `update()` tick (including the item value rolls in §2.5) even if the click levels the player up.
  Level recomputation happens only in `update()` (`main.js:718–720`); see B38.
- If `hp` falls below 1 partway through the loop, the remaining attacks still run; death is
  processed on the next `update()` tick (§1.3, B26). EXP and items gained by that click are kept;
  gold earned by the click is then zeroed by death.
- `enchantLive` affects the click branch only (`D` for EXP and the first gold roll). It does not
  triple merc/poison/lightning/meteor power, and it does **not** change HP loss.
- Displayed DPS line (`main.js:798–803`) is `dmg*3 (+ merc + merc1*5 + merc2*10 + merc3*100)/s`
  while enchanted, else `dmg (+ ...)/s`. Poison DPS is not included.

### 1.3 HP, healing, freeze, death

- **Max HP**: 100. There is no max-HP growth.
- **Rat damage per click attack**: `1 - def/(def+100) + lvl/2000`, only while `!freezeLive`
  (`main.js:215–217`). It is independent of `dmg` and of rat tier. The `def` term reduces the
  base 1; the `lvl/2000` term is additive and **not** reduced by defense. Examples:

  | def | lvl | HP lost per attack |
  |---:|---:|---:|
  | 0 | 1 | 1.0005 |
  | 100 | 1 | 0.5005 |
  | 1,000 | 1 | 0.091409 |
  | 100 | 100 | 0.55 |
  | 1,000 | 1,000 | 0.590909 |
  | ∞ | 1,000 | 0.5 (the level term remains) |

- **Upper clamp**: after each click attack, `if (hp > 100) hp = 100`. There is no lower clamp in
  `clk`.
- **Auto-heal**: `heal()` runs every 3,000 ms (`main.js:562–571`): if `hp < 100`, `hp += 1`. It
  does not clamp to 100, so if `hp` is e.g. `99.6`, it becomes `100.6` (displayed as 100%); the
  next click attack clamps it back to 100. It never heals above 100 except by that transient
  overshoot (B28).
- **Potions**: `drinkPotion()` (`main.js:1137–1145`): if `hp < 100 && potions > 0`, `hp += 10`,
  `potions--`, then clamp to 100. `drinkmanaPotion()` (`main.js:1146–1154`) is identical for mana.
  Q = health potion, W = mana potion (`magic.js:303–308`). Clicking the potion button at full HP/MP
  or with 0 potions does nothing.
- **Death** (`main.js:639–650`; B24): checked every 20 ms. `if (hp < 1)` →
  `gold = 0; hp = 1; $('#button').disabled = true; log('你已经被击倒了')`.
  - `hp == 1` is **not** death (`hp < 1` is the test).
  - The button is re-enabled when `hp > 1` (`main.js:639–641`), which happens after one 3 s heal
    (`hp` 1 → 2), or immediately after drinking a health potion (1 → 11).
  - Death does **not** reset level, EXP, inventory, equipment, mercenaries, potions, mana,
    talismans or prestige. It only zeroes gold, sets HP to 1 and disables the rat button.
  - Death is only caused by clicking (rat counter-attacks). Mercs/poison/spells never hurt the
    player.
  - While "dead" (hp = 1, rat button disabled), mercenaries and poison continue to attack and earn
    gold/EXP/drops; spells can still be cast and Q can revive. Since the button is disabled, a
    second death cannot trigger until HP is above 1 and the player clicks again.
  - On reload, HP is loaded from cookie. If HP was saved at 1, the HTML button has no `disabled`
    attribute and `update()` only disables when `hp < 1`, so the button can be enabled at hp = 1
    after a reload. Edge case; see B42.
  - The gold earned by the fatal click is zeroed on the next 20 ms update; EXP/items from it are
    kept. Merc/poison drops in that window are kept.
- **Freeze** (spell, §5): while `freezeLive` is true, click attacks deal no HP loss. It also makes
  the skeleton/goblin/golem kill callbacks skip their kill for that callback (§4.3). It does not
  stop merc/poison attacks, timers, poison, or spells.
- `#hpVal` shows `floor(hp)%`; the bar height uses `50 - floor(hp)/2` (`main.js:729–730`).

### 1.4 Mana and potions

- Start 100; **no mana regeneration**. The mana-regen lines in `heal()` are commented out
  (`main.js:566–568`). The only ways to gain mana: mana potions (`+10`, only if `mana < 100`, clamp
  100) and the crafting recipe that converts 20 health potions into 20 mana potions.
- Mana is clamped to `[0, 100]` essentially: initial 100, `if (mana < 0) mana = 0`
  (`main.js:651–653`), potions clamp at 100. Because all spell checks are strict `mana > cost`
  with integer costs, a cast from integer mana leaves at least 1 mana; mana normally never reaches
  0 via casting. A cost of 0 still requires `mana > 0` and leaves mana unchanged.
- Potion counts are clamped to `0..999` every `update()` (`main.js:704–711`), including after a
  drop pushes a count to 1000 (so the effective cap is 999). Crafting `potions -= 20`; the
  enchantment recipe adds 20 `manapotions` and any excess over 999 is lost on the next tick.
- Display: `#manaVal` = `floor(mana)%`; bar height `50 - round(mana)/2` (`main.js:732–733`).

### 1.5 EXP, level, EXP bar, attribute points

- `ratio = 0.32` (`init.js:113`); `ratExp = 1` (`init.js:112`); neither changes.
- Level formula (`main.js:718–720`): `if (exp > 0) lvl = floor(exp^0.32)`; at exp = 0 the level
  remains the initial 1. Thus the minimum integer EXP for level `L` is
  `ceil(L^(1/0.32)) = ceil(L^3.125)`:

  | Level | 2 | 3 | 4 | 5 | 10 | 15 | 20 | 25 | 50 | 100 |
  |---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
  | EXP needed | 9 | 31 | 77 | 153 | 1,334 | 4,735 | 11,634 | 23,365 | 203,837 | 1,778,280 |

  (For reference: 200 → 15,513,820; 500 → 271,819,910; 1,000 → 2,371,373,706.)
- EXP is never spent; it is cumulative. `lvl` is saved in cookie but always recomputed from `exp`.
- **EXP bar** (`main.js:861`): `#expBar` width in px = `(exp^0.32 - lvl)*100`, i.e. 0–100 px.
  Displayed EXP (`#exp`, line 727) is the raw integer EXP. There is no "EXP to next level" text.
- **Level border/color** (`main.js:723–725`): `colors[floor(lvl/10)]`; the `colors` array has 99
  entries, indices 0–98 (`embed.html:13`), so lvl 1–9 use index 0, 10–19 index 1, etc. At
  lvl ≥ 990 the index is out of range (B25).
- **Rat tier announcement** (`main.js:633–637`): if
  `Math.round(exp^0.32) == lvl && lvl % 10 == 0 && lastRatTier < lvl`, log
  `老鼠变得更加强大了!` and set `lastRatTier = lvl`. Because `exp^0.32` is in `[lvl, lvl+1)`, this
  fires during the first half of each 10-level band. **There is no rat-tier stat multiplier**;
  rats only get stronger through the continuous `lvl/2000` term in the damage formula. The
  message is flavor text. `lastRatTier` starts at 0, is not persisted, and can re-fire after reload
  (B39).
- **Attribute points** (`main.js:631`): every tick,
  `points = floor(lvl/3) - (dmgpoints + defpoints + magicpoints + luckpoints)`. The player earns
  one spendable point per 3 levels (first at level 3). Allocation handlers (`main.js:13–39`) only
  check `points > 0`, increment the chosen pool and decrement `points`; the next tick recomputes it
  from the formula. There is no way to decrease a single pool except `#reset-points`.
- **Reset attributes** (`main.js:40–50`): click handler only if `gold > 100000` (strict!). It
  subtracts `100,000` gold, zeroes all four pools, and sets `points = sum` (all points returned).
  There is no confirmation and no check that any points were allocated — clicking it with 0
  allocated still burns 100,000 gold if `gold > 100000`. See B10.
- Points/allocations are saved in cookies (`cookie.js:17–21`) but `points` is always recomputed;
  allocations are the persistent part. Allocations are lost only by `#reset-points` or a full
  reset/version wipe.

### 1.6 Gold

Gold is an integer in normal play:

- **Char click**: per attack adds `round(U1*D)` (0..D; expected D/2) plus a separate
  `round(U2*1)` (0 or 1; expected 0.5). With T2, ×10. `D = dmg*3` while enchanted.
- **Mercenaries / poison**: per event adds `round(U*P)`; expected `P/2`.
- **Lightning**: adds `round(U*magic*21)`; expected `10.5*magic`. (Despite the tooltip saying it
  destroys carried items, it **does** grant gold; `main.js:258–260`.)
- **Meteor**: adds no gold (`main.js:262` skips gold; `main.js:258–260` only matches lightning).
- **Selling**: see §6.4.
- **Golem death refund**: see §4.5.
- **Death**: `gold = 0` on the tick where `hp < 1`.
- **Clamps**: `if (gold < 0) gold = 0` (`main.js:855–857`); `if (isNaN(gold)) gold = 0`
  (`main.js:867–869`). The latter is reached after the reload-golem NaN bug (§4.4, B8).
- Display uses thousands separators (`main.js:735`), e.g. `1,000,000`.

Expected-income summary (integer `P` and `D`; `p = prestige`, `m = magic`):

| Event | Frequency | EXP | Expected gold | Full drops? |
|---|---|---:|---:|---|
| Click attack | `A` per click | `D + 1 + 10p` | `D/2 + 0.5` | yes |
| Skeleton tick | 1/s per type if `merc>0` | `merc + 10p` | `merc/2` | yes |
| Goblin tick | 1/s if `merc1>0` | `5*merc1 + 10p` | `2.5*merc1` | yes |
| Golem tick | 1/s if `merc2>0` | `10*merc2 + 10p` | `5*merc2` | yes |
| Dragon tick | 1/s if `merc3>0` | `100*merc3 + 10p` | `50*merc3` | yes |
| Poison tick | 1/s while active | `7m + 10p` | `3.5m` | yes |
| Lightning cast | once per cast | `21m + 10p` | `10.5m` | no |
| Meteor cast | once per cast | `181m + 10p` | `0` | no |

`p` is added to EXP for **every attack event**, including each of the 10 attacks of a T2 click and
each merc/poison tick. Gold is not affected by prestige. Drops are based on the number of attack
events, not on `P`/`D`: a huge mercenary army still produces only one drop event per second per
merc type (and one per poison tick), whereas T2 multiplies click events by 10. Mercenary attacks
also happen while a spell is active or the player is "dead".

### 1.7 Other events in detail

- **Mercenary intervals** (`main.js:1157–1191`): four independent `setInterval(..., 1000)` calls,
  each computing `power = merc*1`, `merc1*5`, `merc2*10`, `merc3*100` and calling `clk('merc', power)`
  only if the corresponding count is > 0. All four timers begin at script load, not at purchase.
- **Poison interval** (`magic.js:258–266`): a separate 1 s interval; each tick recomputes
  `power = magic*7` (current magic, not the value at cast) and, if `poisonLive`, calls
  `clk('merc', power)`. Therefore poison benefits from drops, potions, gold and prestige EXP, and
  scales if `magic` changes while active.
- **Lightning** (`magic.js:228–242`): `power = magic*21`; after the strict mana/magic check,
  subtracts cost and calls `clk('lightning', power)`. In `clk`: `exp += power + 10p`;
  `gold += round(U*power)`; generic block skipped → no potions, no item/material/necklace drops,
  no HP loss. Single event (`A=1` even with T2).
- **Meteor** (`magic.js:213–227`): `power = magic*181`; subtracts cost; `clk('meteor', power)` →
  `exp += power + 10p`; no gold, no potions, no drops, no HP loss. Single event.
- Neither lightning nor meteor has a live flag/cooldown; both can be cast repeatedly while mana
  allows.
- **T2 and level-up** are not relevant for merc/poison/spell events; their EXP uses the current
  `lvl` only for item drops.

---

## 2. Drop tables and probability derivation

### 2.1 Event gating and exact order inside `clk`

Drops are rolled inside `clk` for every attack event whose `parameter` is **not** `'meteor'` and
**not** `'lightning'` (`main.js:262–447`). That means: char click attacks, all four mercenary
types, and poison ticks. Lightning and meteor only grant EXP (and lightning gold); they never
drop potions, materials, necklaces or equipment.

For a non-spell event, in order:

1. `gold += round(U*value)` (plus the earlier char-only gold roll for clicks).
2. **Potion roll**: `rnd(1,50)==50` → `potions++` + log. Probability 1/50 = 2%.
3. **Mana-potion roll**: `rnd(1,300)==300` → `manapotions++` + log. Probability 1/300 ≈ 0.3333%.
4. **Equipment-drop gate**: `rnd(1, ceil(100*luckFactor)) == ceil(100*luckFactor)`.
5. If that gate succeeded **and** raw `luck > 99`: `dropNecklace()` (§2.4).
6. If the equipment gate succeeded **and** raw `luck > 99`:
   `rnd(1, ceil(100*luckFactor)) == ceil(100*luckFactor) && #check-orange` → material drop
   (§2.4).
7. If the equipment gate succeeded: equipment tier/type/value generation (§2.3, §2.5).
8. If `#check-blue` is unchecked and the tier falls into the magic branch, `return` (abort `clk`).

Potions are independent of luck, Wealth, and checkboxes. Materials and necklaces can drop on the
same event as an equipment item; potions can also drop on the same event. Each event yields at
most one equipment item, at most one material, at most one necklace, at most one health potion and
at most one mana potion.

### 2.2 `luckFactor` and effective luck

`main.js:249–256`:

```
luckFactor = 1 - luck/(1500 + luck)                 // normal
luckFactor = 1 - (luck*2)/(1500 + luck*2)           // if wealthLive
```

Both are the same expression with effective luck `Le = 2*luck` (Wealth) or `Le = luck` (normal):

```
q = 1500 / (1500 + Le)              // = luckFactor
```

Raw luck is `gloves.val + luckpoints`; it is an integer. Wealth doubles only `Le`; it does not
change the `luck` variable and therefore does **not** double raw luck for the raw-luck gates:

- material/necklace drops require raw `luck > 99` (`>= 100`) — `main.js:283`;
- `craftingEnabled` requires raw `luck > 99` — `main.js:169, 608`;
- Wealth does not unlock crafting or materials for a player whose raw luck is below 100.

`q` decreases as luck rises, so `ceil(100q)` and `ceil(150q)` decrease and drop probabilities
rise. `luckFactor` is recomputed on every `clk` iteration (`main.js:251`), using the current
`luck`; it is not cached across a click. For extreme luck, denominators reach 1:

- `ceil(100q) = 1` ⇔ `q <= 0.01` ⇔ `Le >= 148,500` → item drop gate is 100%.
- `ceil(150q) = 1` ⇔ `q <= 1/150` ⇔ `Le >= 223,500` → legendary tier is 100% per item roll
  (when orange is checked).
- Material per-event probability reaches 100% at `Le >= 148,500` (with raw luck > 99 and orange
  checked).
- With Wealth, substitute `Le = 2*luck`; the raw `luck > 99` gate is unchanged.

Because `rnd(1,N)` is uniform on `1..N`, `rnd(1,N)==N` has probability exactly `1/N`.

### 2.3 Equipment tier roll and checkbox gating (`main.js:333–433`)

Let:

- `A = ceil(100q)` (equipment gate and material gate denominator),
- `B = ceil(150q)` (legendary roll denominator),
- `l = 1/B` if `#check-orange` is checked, else `0` (legendary tier probability),
- `y = 1` if `#check-yellow` is checked, else `0`,
- `b = 1` if `#check-blue` is checked, else `0`.

The tier selection is:

```
if (rnd(1,B)==B && orange)                itier = tier-legendary
else if (rnd(1,15)==15 && yellow)          itier = tier-rare
else {
    itier = tier-magic
    if (!blue) return;                    // exits clk entirely (B3)
}
```

Important details:

- The two RNG draws are evaluated before the checkbox conditions (`rnd(...) == ... && checked`),
  so a random number is consumed even when the relevant checkbox is off. This does not change
  outcome probabilities other than RNG stream alignment.
- If orange is unchecked, the legendary branch is always false (so `l = 0`) and execution falls
  to the rare roll.
- If yellow is unchecked, the rare branch is always false and execution falls to magic.
- If blue is unchecked and neither legendary nor rare succeeded, the code sets `itier=tier-magic`,
  then `return`s. No item is added, **and the rest of the current `clk` invocation is aborted**:
  for a T2 click this cancels all remaining attacks; for merc/poison it simply ends that event.
  Potions, gold, EXP, necklace and material rolls that already happened in that event are kept.
- Checkboxes default to checked (`embed.html:166–168`), are **not saved**, and are read live from
  the DOM. `#check-orange` gates **both** legendary equipment and the material roll; yellow gates
  rare; blue gates the magic fallback (and whether a failed upper-tier roll aborts the event).
  See B30 and B40.
- Necklace drops in step 5 are **not** gated by any checkbox.

Tier probabilities per equipment gate success (conditional on the gate succeeding, and with
draw ordering as above):

| Outcome | Probability | Condition |
|---|---:|---|
| legendary | `l = 1/B` | orange checked |
| rare | `(1 - l) * 1/15` | yellow checked |
| magic | `(1 - l) * (1 - 1/15)` | yellow checked, blue checked |
| magic | `1 - l` | yellow unchecked, blue checked |
| none (and abort) | `(1 - l)` | yellow unchecked, blue unchecked |
| none (and abort) | `(1 - l) * (14/15)` | yellow checked, blue unchecked |

Unconditional per attack event, with `A = ceil(100q)`:

- `P(legendary item) = (1/A) * l`
- `P(rare item) = (1/A) * (1 - l) * (y/15)`
- `P(magic item) = (1/A) * (1 - l) * (1 - y/15) * b`
- With all boxes checked, `P(any equipment item per event) = 1/A`.
- `P(material) = (1/A) * (1/A) = 1/A^2`, if raw luck > 99 and orange checked (independent of
  blue/yellow).
- The equipment gate roll itself occurs even if all boxes are unchecked; it just may produce
  nothing (fallback/return).

### 2.4 Materials and necklaces

#### Materials (`main.js:283–328`)

- Only reachable when raw `luck > 99` and the equipment gate succeeded.
- Second roll: `rnd(1, ceil(100q))==ceil(100q)` **and** `#check-orange` checked → probability
  `1/A` conditional on the equipment gate, i.e. `1/A^2` per attack event. The same `A` is used
  because `ceil(100q)` is recomputed identically.
- Material type via `rnd(1,7)` (`main.js:291–313`), uniform:
  1. Coal, 2. Wing, 3. Eye, 4. Feather, 5. Claw, 6. Leg, 7. Crystal.
- `tier = 'material'`, `val = 0`.
- Capacity rule: if `inv.length - numMaterialStacks >= inventorySize` **and** there is no existing
  item of that material type in `inv`, log `背包已满` and drop nothing. If the inventory is full
  but the same material type is already present, the new item is appended (it stacks; effective
  slots do not increase). Otherwise append.
- On success: log `你拾取了一种材料!`, `updateEq()`.
- Materials can be consumed by the crystal conversion, dragon sacrifice, demonic/legendary
  recipes and talisman recipes (§3).

#### Necklaces (`main.js:1359–1407`, called at `main.js:283–285`)

`dropNecklace()` is called for every item-drop gate success when raw `luck > 99`, **before** the
material roll and regardless of checkbox states. Internals:

1. `if (rnd(1,2)==2 && talismansEnabled)` — 50% gate; requires `talismansEnabled` (all five
   equipment slots non-null and `tier == "tier-demonic"` at the time `updateArmor()` last ran).
   `talismansEnabled` is latched true and never reset by unequipping (§2.4, B18).
2. `itype` starts as `""`; `ival = "140"` (a **string**), `itier = "material"`.
3. Five independent `if` statements (not `else if`), one per stage:
   - `if (rnd(1,2)==2 && talismans.length==0 && uniqueCheck('Ruby necklace')) itype='Ruby necklace';`
   - `if (rnd(1,5)==5 && talismans.length==1 && uniqueCheck('Silver necklace')) itype='Silver necklace';`
   - `if (rnd(1,15)==15 && talismans.length==2 && uniqueCheck('Diamond necklace')) itype='Diamond necklace';`
   - `if (rnd(1,50)==50 && talismans.length==3 && uniqueCheck('Sapphire necklace')) itype='Sapphire necklace';`
   - `if (rnd(1,200)==200 && talismans.length==4 && uniqueCheck('Bone necklace')) itype='Bone necklace';`
   Only one stage can match because `talismans.length` has one value. `uniqueCheck(name)` is true
   iff no item of that type is in `inv` or `cube` (`main.js:1354–1358`).
4. `if (itype != 0)` — see the empty-string analysis below.
5. Capacity check `inv.length - numMaterialStacks >= inventorySize` → log `背包已满`; else create
   `Item(itype, "140", "material")`, push, log `你拾取了一条古老的项链!`, `updateEq()`.

So conditional on `luck > 99`, `talismansEnabled`, the current necklace not already in
inventory/cube, and inventory having a free effective slot, the probability that a given
**equipment-gate success** produces the next necklace is:

| `talismans.length` | Necklace | Outer gate | Stage roll | P(necklace \| equipment gate success) |
|---:|---|---:|---:|---:|
| 0 | Ruby | 1/2 | 1/2 | 1/4 |
| 1 | Silver | 1/2 | 1/5 | 1/10 |
| 2 | Diamond | 1/2 | 1/15 | 1/30 |
| 3 | Sapphire | 1/2 | 1/50 | 1/100 |
| 4 | Bone | 1/2 | 1/200 | 1/400 |
| 5 | — | — | — | 0 |

Per attack event, multiply by the equipment gate probability `1/A`. Example at raw luck 100
(`A=94`): Ruby chance per attack event = `1/94 * 1/4 = 1/376 ≈ 0.266%`. `uniqueCheck` can hold the
chance at 0 indefinitely if the current necklace is sitting in inventory/cube.

**Empty-string analysis (the "dropNecklace empty item bug"):** `itype` is initialised to `""` and
the guard is `if (itype != 0)` with loose inequality. In JavaScript `"" == 0` is true (empty
string converts to 0), so `"" != 0` is **false**; when no stage matched, no item is created. When
a stage matched, `itype` is a non-numeric string ("Ruby necklace" etc.), `itype != 0` is true.
Therefore the original code does **not** actually insert an empty item. The construct is
dangerous/ambiguous: changing `!=` to `!==` or testing truthiness differently would insert an
empty "material" item. Recommended treatment: no item when no necklace was selected, implemented
explicitly with a non-empty check (B1). Note also that the five stage rolls are all evaluated and
consume RNG draws even when their stage cannot match (only outcome probabilities matter, because
the RNG is not seeded/replayed). See B40.

`uniqueCheck` checks only `inv` and `cube`, not equipped slots (necklaces cannot be equipped, so
this is fine) and not whether a talisman already exists (`talismans.length` handles the order).
`talismansEnabled` is set in `updateArmor()` only and is sticky; if it becomes true, necklaces
keep dropping even after the demonic set is broken up. `#upgrades` visibility is driven by
`talismansEnabled` (`main.js:624–629`), and talisman crafting itself does **not** re-check
`talismansEnabled` (§3).

### 2.5 Equipment type and value generation

When the equipment tier is chosen (`main.js:333–421`):

- Type: `rnd(1,5)` uniform → 1 Armor, 2 Weapon, 3 Helmet, 4 Staff, 5 Gloves.
- Value (`ival`) by tier, with **current `lvl`** (integer), and all divisions/floors exactly as
  written:

| Tier | Non-helmet value | Helmet value |
|---|---|---|
| magic | `floor(rnd(lvl/2, lvl))` | `floor(rnd(lvl/2, lvl) / 2)` |
| rare | `floor(rnd(lvl, lvl*1.5))` | `floor(rnd(lvl, lvl*1.5) / 2)` |
| legendary | `floor(rnd(lvl*1.5, lvl*3))` | `floor(rnd(lvl*1.5, lvl*3) / 2)` |

(`rnd` already returns an integer, so the outer `floor` is redundant for non-helmets.)

**Non-integer `rnd` bounds — important.** `rnd(a,b) = floor(U*(b-a+1)+a)`, so with fractional
bounds it is *not* uniform over `floor(a)..ceil(b)` and can produce values above the nominal
maximum:

- If `a` is fractional and `b` integer (e.g. magic at odd level `lvl=2k+1`: `a=k+0.5`, `b=2k+1`,
  `W=k+1.5`): outputs `k .. b`. Output `k` has probability `0.5/W`; each of `k+1 .. b` has
  probability `1/W`.
  - lvl 1 magic: `rnd(0.5,1)` → 0 with 1/3, 1 with 2/3.
  - lvl 3 magic: `rnd(1.5,3)` → 1 with 1/5, 2 with 2/5, 3 with 2/5.
  - lvl 5 magic: 2 with 1/7, 3,4,5 each 2/7.
- If `a` is integer and `b` fractional (rare/legendary at odd level): outputs `a .. ceil(b)`.
  The highest value `ceil(b)` has probability `(b+1-ceil(b))/W`; each of `a..floor(b)` has
  probability `1/W` (with `W=b-a+1`).
  - lvl 1 rare: `rnd(1,1.5)` → 1 with 2/3, **2** with 1/3.
  - lvl 3 rare: `rnd(3,4.5)` → 3 with 0.4, 4 with 0.4, **5** with 0.2.
  - lvl 1 legendary: `rnd(1.5,3)` → 1 with 1/5, 2 with 2/5, 3 with 2/5.
  - lvl 3 legendary: `rnd(4.5,9)` → 4 with 1/11; 5,6,7,8,9 each 2/11.
- When both bounds are integers (even level; or `rnd(1,lvl)`), the result is uniform on
  `a..b` inclusive. Helmet values are then `floor(value/2)`; e.g. lvl 1 legendary helmet:
  non-helmet roll 1/5,2/5,3/5 → helmet 0 (1/5), 1 (4/5).
- Consequences: rare values can exceed `lvl*1.5` (lvl 1 rare can be 2; lvl 3 rare can be 5),
  while magic and legendary can land below the nominal lower bound's ceiling (lvl 1 magic can be
  0; lvl 1 legendary can be 1), because `rnd` uses the `(max-min+1)` integer-range formula with
  fractional bounds. Legendary `lvl*3` is always an integer, so its maximum is not exceeded.
  Recommended: reproduce this exact `rnd` behavior (B4).
- **T3 does not affect dropped items at all.** `checkT(3)` appears only in the demonic crafting
  formula (`crafting.js:18`). The tooltip "Increases items' potential stat roll" is implemented
  only as the demonic base multiplier 4→5 (B5).
- Item `hash` = `type + "." + val + "." + new Date().getTime()` (`main.js:119–125`); two items
  created in the same millisecond can collide (B31).

### 2.6 Inventory capacity and stacking (drop side)

Let `effective_used = inv.length - numMaterialStacks`, where `numMaterialStacks` is recomputed in
`updateEq()` (`main.js:455–516`) as the count of material entries beyond the first of each type.
Equivalently:

```
effective_used = (# non-material items) + (# distinct material types in inventory)
```

Necklaces are `tier='material'`, so each distinct necklace type also counts as one slot.
Materials of the same type stack: 99 Coals occupy one effective slot. Equipment items never
stack. The cube (up to 3 items) and equipped items do not count. Initial capacity is 8; each
purchase adds 4 (`inventorySize += 4`, `main.js:109–116`); there is no maximum.

Drop-time behavior:

- **Equipment**: if `effective_used >= inventorySize` → log `背包已满`, item lost.
- **Materials**: full + no stack of that type → log `背包已满`, item lost; full + existing stack
  → appended (allowed); not full → appended.
- **Necklaces**: full → log `背包已满`, lost (because a necklace is always a new distinct type).
- Multiple full messages can appear in one event (material + equipment).
- `numMaterialStacks` is kept current because every successful drop calls `updateEq()`; if the
  inventory was full and a drop was rejected, `updateEq()` is not called, but no state changed.
- Selling/crafting/equip handlers call `updateEq()`; see §6.

### 2.7 Rates table

With raw luck `L`, `q = 1500/(1500+L)` (no Wealth), `A = ceil(100q)`, `B = ceil(150q)`,
assuming all checkboxes checked, raw luck > 99 for material, and a free inventory slot:

| raw luck L | q | A | B | item gate / event | legendary \| item gate | material / event (\| orange) | necklace stage-0 / event |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 0 | 1.000000 | 100 | 150 | 1.0000% | 0.6667% | — (luck ≤ 99) | — |
| 100 | 0.937500 | 94 | 141 | 1.0638% | 0.7092% | 0.01132% | 0.2660% (1/376) |
| 200 | 0.882353 | 89 | 133 | 1.1236% | 0.7519% | 0.01262% | 0.2809% (1/356) |
| 500 | 0.750000 | 75 | 113 | 1.3333% | 0.8850% | 0.01778% | 0.3333% (1/300) |
| 1,000 | 0.600000 | 60 | 90 | 1.6667% | 1.1111% | 0.02778% | 0.4167% (1/240) |
| 1,500 | 0.500000 | 50 | 75 | 2.0000% | 1.3333% | 0.04000% | 0.5000% (1/200) |
| 3,000 | 0.333333 | 34 | 50 | 2.9412% | 2.0000% | 0.08651% | 0.7353% (1/136) |
| 5,000 | 0.230769 | 24 | 35 | 4.1667% | 2.8571% | 0.17361% | 1.0417% (1/96) |
| 10,000 | 0.130435 | 14 | 20 | 7.1429% | 5.0000% | 0.5102% | 1.7857% (1/56) |
| 50,000 | 0.029126 | 3 | 5 | 33.3333% | 20.0000% | 11.1111% | 8.3333% (1/12) |
| 148,500 | 0.010000 | 1 | 2 | 100% | 50.0000% | 100% | 25.0000% |
| 223,500 | 0.006667 | 1 | 1 | 100% | 100% | 100% | 25.0000% |

- "material / event" = `1/A^2`; it requires raw luck > 99 and orange; it is independent of the
  tier roll, so the two can occur together.
- "necklace stage-0 / event" = `(1/A) * 1/4` for Ruby; for later stages replace 1/4 with
  `1/10, 1/30, 1/100, 1/400`. It requires raw luck > 99, `talismansEnabled`, unique, and space,
  and is independent of checkboxes/tier.
- With Wealth, use `Le = 2L` in `q` for all rows (equivalent to evaluating the table at raw luck
  `2L`), except the raw `luck > 99` gates stay based on `L`.
- Rare conditional per item gate = `(1 - 1/B) * 1/15` (all boxes checked); e.g. 6.62% at luck 0,
  6.33% at luck 10,000, 3.33% at luck 148,500, 0% once `B=1`. Magic is the remainder.
- Verification example at luck 100, all boxes checked: item gate = 1/94; legendary per gate =
  1/141; rare per gate = (140/141)*(1/15) ≈ 6.619%; material per event = 1/94²; Ruby per event =
  (1/94)*(1/2)*(1/2) = 1/376. T2 makes 10 independent attack events per click, so multiply these
  per-event odds by 10 per click (subject to B3 if blue is unchecked).

### 2.8 Potion drops

- Health potion: 1/50 per attack event (2%). Mana potion: 1/300 per attack event (≈0.3333%).
  Independent of all other rolls, checkboxes, luck, Wealth, and (for the roll itself) inventory.
- Only for non-meteor/non-lightning events. So: each click attack (10 with T2), each merc type's
  tick, each poison tick. Not from lightning/meteor.
- Drops are logged immediately even if the count is already 999; the 20 ms `update()` clamp then
  truncates to 999, so excess drops are lost.
- Drops do not require inventory space.

### 2.9 Drops while frozen/dead

- Freeze does not affect drop rolls or attack events; mercs/poison and clicks all still roll drops.
- While "dead" (hp = 1, button disabled) mercs and poison still generate events and drops; the
  player cannot click until HP > 1.

---

## 3. Crafting, talismans and prestige

### 3.1 `craft()` wrapper, gating and capacity

- The only UI entry point is the crafting icon in `#crafting` (`embed.html:110–114`,
  `onclick="craft()"`); `#crafting` and the `.craft` icons are shown only when
  `craftingEnabled` (`main.js:169–183, 608–622`).
- `craft()` itself (`crafting.js:1–154`) **does not check** `craftingEnabled`, raw luck,
  `talismansEnabled`, or whether the player is alive. Hiding the UI is the gate. Calling it with
  an empty cube does nothing and logs nothing (all recipe predicates are false).
- First statement: if `inv.length - numMaterialStacks >= inventorySize` (effective inventory
  used ≥ capacity) → `log('Inventory full')` (English, unlike every other log) and abort the
  entire call. This applies to *all* recipes, including ones that add nothing to inventory
  (enchantment, talisman). See B14.
- Recipes are then evaluated in a fixed order; the first matching recipe consumes **the entire
  cube** (`cube=[]`) and calls `updateEq()`. Because the cube is cleared, at most one recipe
  resolves per click. The loops for demonic equipment and talismans do not `break`, but
  subsequent iterations see an empty cube.
- The cube normally holds at most 3 items (see §6.3). Normally that means the recipes see
  exactly 3 items; all `.filter(...).length` checks are truthy checks unless stated `==`.
- `craft()` never equips anything and does not call `updateArmor()`. Only the talisman branch
  calls `updateTalismans()` (`crafting.js:145`).
- There is no "recipe discovered" state; all recipes are available whenever the UI is unlocked.
  Because `craft()` itself does not re-check the unlock flags, a backend/UI should gate the call
  (B34).

### 3.2 Recipe order and exact predicates

The order below is the actual evaluation order in `crafting.js`, with line references. The
"normal cube" column is what a 3-slot cube contains in normal play.

#### R1 — Demonic equipment (`crafting.js:8–28`)

- `recipes` order: `[Armor, Wing]`, `[Weapon, Claw]`, `[Helmet, Eye]`, `[Staff, Leg]`,
  `[Gloves, Feather]`.
- For each entry in that order, match if the cube contains:
  - at least one equipment item of that type whose tier is `tier-magic`, **or** (only if
    `checkT(4)`) whose tier is `tier-rare`; and
  - at least one `Coal`; and
  - at least one material of the mapped type.
- Normal cube: `[base equipment, Coal, mapped material]`. With T4 the base may be magic or rare.
  Extras are not checked; any extra cube items would be consumed.
- Output value calculation (`crafting.js:14–20`): the code loops through the cube **in order**;
  for every item whose `type` equals the recipe's equipment type (regardless of its tier), it
  sets

  ```
  ival = cube[i].val * (4 + 1*checkT(3)) + rnd(1, lvl)
  ```

  so the **last** matching equipment item in cube order determines the base value. With a normal
  3-slot cube there is only one matching base. `rnd(1,lvl)` is uniform integer 1..lvl.
  - No T3: multiplier 4. With T3: multiplier 5. (T4 implies T3 in normal progression, so a
    rare→demonic craft always uses ×5.)
  - T4 only adds rare eligibility; it does not change the formula.
- Output: `Item(equipType, ival, "tier-demonic")`, pushed to inventory; log
  `你合成了一个恶魔物品!`; `cube=[]`; `updateEq()`.
- The base equipment, Coal and material are all consumed (the whole cube). This is intended
  ("demonic craft consuming equipment"); see B12.

#### R2 — Enchantment / mana-potion recipe (`crafting.js:30–42`)

- Match if cube contains **exactly two** magic-tier `Gloves` (`filter(Gloves && tier-magic).length == 2`),
  **at least one** magic-tier `Staff` (truthy), and `potions >= 20`.
- Normal cube: 2 blue Gloves + 1 blue Staff. Rare gloves/staff do not count.
- Effect: `potions -= 20`, `manapotions += 20`, log `你制造出了魔法药水!`, `cube=[]`,
  `updateEq()`. No inventory item is created. (`manapotions` is clamped to 999 on the next
  `update()`; excess is lost.)
- This does not consume or require talismans, and does not add anything to inventory, but the
  craft-start full check still applies.

#### R3 — Dragon sacrifice (`crafting.js:45–62`)

- Match if **any one** of `Feather`, `Eye`, `Wing`, `Leg`, `Crystal`, `Claw` occurs **exactly 3
  times** in the cube **and** `merc3 >= 1` (at least one dragon).
  - `Coal` is **not** in the list (3 Coal + dragon does nothing).
  - Necklaces are not in the list.
  - `Crystal` **is** in the list: 3 Crystals + a dragon produces Coal.
- Effect: `merc3 -= 1` (one dragon sacrificed); create `Item('Coal', 0, 'material')` and push
  it to inventory; log `你牺牲了一条龙换取了煤!`; `cube=[]`; `updateEq()`.
- Consumes the entire cube, gives exactly one Coal, regardless of dragon count beyond 1. No
  post-push capacity check; the craft-start check is the only guard.
- Normal cube: 3 identical eligible materials. It is checked **before** crystal conversion and
  legendary/talisman crafting.

#### R4 — Crystal conversion (`crafting.js:63–103`)

- Match if the cube contains **exactly one** `Crystal` (`filter(Crystal).length == 1`) **and**
  at least one other item with `tier == 'material'` and `type != 'Crystal'`.
  - The "other" can be any base material **or a necklace** (necklaces are `tier='material'`).
  - The code picks the **first** such other item in cube order as `lastType`. If there are
    several, only the first is excluded from the output; the others are consumed and do not
    affect the roll.
- Output roll (`crafting.js:73–95`): repeatedly `rnd(1,6)` mapping
  1 Coal, 2 Wing, 3 Eye, 4 Feather, 5 Claw, 6 Leg, until the new type differs from `lastType`.
  - If `lastType` is one of those six: output is uniform over the other **five** base materials.
  - If `lastType` is a necklace (or any non-six material): the first roll always differs, so
    output is uniform over all **six** base materials.
  - `Crystal` can never be produced.
- Push `Item(itype, 0, 'material')`; log `你转化出了一种材料!`; `cube=[]`; `updateEq()`.
- Consumes the whole cube, including any necklace used as the "other" material. Putting
  `[Crystal, necklace]` in the cube converts the necklace into a random base material (B21).
- Cases that do **not** match R4: `[Crystal, equipment]` (no other material — may match R5);
  `[Crystal, Crystal, X]` (2 Crystals — may match talisman if X is a necklace, or nothing);
  `[Crystal + only Crystals]`.

#### R5 — Legendary equipment (`crafting.js:106–130`)

- `eqTypes` order: `Weapon`, `Armor`, `Helmet`, `Gloves`, `Staff` (different order from R1).
- For each type, match if cube contains:
  - at least one magic-tier equipment of that type; and
  - at least one rare-tier equipment of that type; and
  - at least one `Crystal` (truthy; not an exact count).
- Normal cube: `[magic item, rare item, Crystal]` all of the same slot type. (Because R4 needs a
  non-crystal material, it does not fire for this cube; R1 needs Coal; R3 needs 3 identical.)
- Output value: `floor(rnd(lvl*1.5, lvl*3))`, or `floor(rnd(lvl*1.5, lvl*3)/2)` for Helmet.
  It ignores the input equipment values, T3 and T4. The non-integer `rnd` caveats of §2.5
  apply (for odd `lvl`, `lvl*1.5` is fractional; the maximum is not exceeded because `lvl*3` is
  an integer).
- Output: `Item(eqType, ival, "tier-legendary")`, pushed; log `你变换出了一件物品!`;
  `cube=[]`; `updateEq()`. Consumes the whole cube.
- The input magic + rare items are consumed (intended; guide explicitly says
  magic+rare+Crystal = legendary).

#### R6 — Talismans (`crafting.js:132–147`; duplicate obfuscated copy at line 149)

- Loop `i = 0..4` (`numTalismans = 5`). Match if the cube contains:
  - exactly two `Crystal` items (`filter(Crystal).length == 2`), and
  - at least one item whose `type == necklaceNames[i]` **and** `val == "140"` (loose equality;
    the necklace's `val` is the string `"140"`), and
  - `talismans.length == i` (strict; talismans must be crafted in exact order 0→1→2→3→4).
- Normal cube: `[necklace_i, Crystal, Crystal]`. Subsequent necklaces are not accepted out of
  order: e.g. `[Sapphire necklace, Crystal, Crystal]` with `talismans.length == 0` does nothing.
- On success: `talismans[i] = "14" + (i+1)` (`"141"`..`"145"`); log
  `你制造出了马尔文亨宁的一个古老护身符!`; `cube=[]`; `updateEq()`; `updateTalismans()`.
  For i=4, `updateTalismans()` increments `bone_stacks` (§3.7).
- No check of `talismansEnabled`; the only way to obtain necklaces through normal play is via
  `talismansEnabled` (full demonic set) in `dropNecklace()`, but the craft itself does not
  require the set to still be equipped.
- The block at `crafting.js:149` is an obfuscated duplicate of the same loop; after the first
  success `cube=[]`, so it is harmless dead code (B29).

### 3.3 Precedence rules and worked examples

Because the recipes run R1→R6 and the first match clears the cube:

| Cube (normal max 3) | Result |
|---|---|
| `[blue Armor, Coal, Wing]` | R1 demonic Armor |
| `[yellow Armor, Coal, Wing]`, no T4 | no recipe |
| `[yellow Armor, Coal, Wing]`, with T4 | R1 demonic Armor using rare base (×5 with T3) |
| `[blue Gloves, blue Gloves, blue Staff]`, potions ≥20 | R2 → 20 mana potions; potions −20 |
| `[blue Gloves, blue Gloves, blue Staff]`, potions <20 | no recipe |
| `[Wing, Wing, Wing]` + dragon | R3 → 1 Coal, 1 dragon consumed |
| `[Crystal, Crystal, Crystal]` + dragon | R3 → 1 Coal (not conversion) |
| `[Crystal, Crystal, Crystal]`, no dragon | no recipe (R4 needs exactly 1 Crystal; R6 needs 2 + necklace) |
| `[Coal, Coal, Coal]` + dragon | no recipe (Coal excluded from R3) |
| `[Crystal, Wing]` (2 items) | R4 → random material excluding Wing (uniform over Coal/Eye/Feather/Claw/Leg) |
| `[Crystal, Ruby necklace]` | R4 → random base material (uniform over 6); necklace consumed |
| `[Crystal, Crystal, Ruby necklace]` | R6 → T1 (if `talismans.length==0`); otherwise no recipe |
| `[Crystal, Crystal, Wing]` | no recipe (R4 needs 1 Crystal; R6 needs necklace) |
| `[blue Weapon, yellow Weapon, Crystal]` | R5 → legendary Weapon (level-scaled roll) |
| `[blue Armor, yellow Armor, Crystal]` | R5 → legendary Armor |
| `[blue Armor, yellow Helmet, Crystal]` | no recipe (types differ) |
| `[yellow Weapon, blue Weapon, Crystal]` (order in cube reversed) | R5 still matches; output value ignores inputs |
| `[blue Armor, Coal, Wing, Crystal]` (4 items, abnormal) | R1 wins (Armor first); all 4 consumed |
| `[blue Weapon, yellow Weapon, Crystal, Wing]` (4 items, abnormal) | R4 wins (non-crystal material present); all 4 consumed |
| empty cube | no-op, no log |

Inventory-full at the start of `craft()` blocks all of the above, including R2/R3/R4/R6.

### 3.4 Talismans T1–T5: exact effects

Tooltip strings are in English in `updateTalismans()` (`main.js:1316–1345`); names and
descriptions:

| # | `talismans[i]` | Necklace | Tooltip title / effect text | Actual implementation |
|---:|---|---|---|---|
| T1 | `"141"` | Ruby necklace | **Talisman of Endurance** — "Minions live 10 times longer"; "Adds 11 prestige" | `checkT(1)` in the three merc death timers: skeleton threshold **and** check interval 15 s→150 s; goblin/golem **check interval** ×10 (30→300 s, 180→1,800 s) but their death deadlines are unchanged; dragon unaffected; freeze unchanged. See §4.3 and B9. |
| T2 | `"142"` | Silver necklace | **Talisman of Agility** — "Every click does 10 attacks"; "Adds 23 prestige" | `checkT(2)` in `clk`: for `parameter=='char'`, loop count `i = 10` instead of 1. All 10 attacks run the full pipeline (HP loss, gold, EXP, potions, drops, early-return bug); merc/poison/spell events unaffected. |
| T3 | `"143"` | Diamond necklace | **Talisman of Blacksmithing** — "Increases items' potential stat roll"; "Adds 70 prestige" | Appears **only** in R1: demonic base multiplier `4 + 1*checkT(3)` → 4 becomes 5. It does **not** affect dropped equipment, legendary recipes, or any other value roll (B5). |
| T4 | `"144"` | Sapphire necklace | **Talisman of Enchantment** — "Enables crafting demonic items from rare"; "Adds 211 prestige" | `checkT(4)` in R1 allows a `tier-rare` base item in place of the magic base. In normal progression T3 is already owned, so such crafts use ×5. No other effect. |
| T5 | `"145"` | Bone necklace | **Talisman of The Ancients** — "Unlocks prestige stacking"; "Adds 634 prestige" | `updateTalismans()` increments `bone_stacks += 1` whenever it runs and T5 is owned (`main.js:1336–1340`). `updateTalismans()` runs at page ready and after a successful talisman craft. `updatePrestige()` then computes `315 + bone_stacks*634`; the first increment on T5 craft gives `315+634 = 949`. On every later page load it increments again (subject to the 10 s cookie save). See §3.7 and B6. |

`checkT(num)` is `talismans[num-1] == "14" + num` (`main.js:1347–1353`). `talismans` is an
array of strings in craft order; `talismans.length` is the number crafted (0–5).

**Obfuscated truthy expressions:** T1 and T2 tooltip/prestige conditions contain
`&& [1][["0"][0]]` (`main.js:1288, 1291, 1320, 1324`). Evaluate: `["0"][0]` is the string
`"0"`; `[1]["0"]` is array element 0, i.e. `1`, which is truthy. These conditions are therefore
always true (the author's joke); T1/T2 are **not** disabled. Treat as unconditional (B2).

### 3.5 `talismansEnabled` and `craftingEnabled`

These are separate latches:

- **`craftingEnabled`** (`init.js:46, 75`; `main.js:169–183, 608–622`): set `true` when raw
  `luck > 99` in `updateArmor()` or `update()`. Never set back to `false`; persisted in cookie.
  `#crafting` and `.craft` icons are shown iff true. `craft()` does not check it. Material and
  necklace drops still require the **current** raw `luck > 99` inside `clk()`, so resetting
  luck points below 100 can leave the crafting UI visible while materials/necklaces stop
  dropping (B18).
- **`talismansEnabled`** (`init.js:82, 87`; `main.js:185–199, 624–629`; cookie): set `true` in
  `updateArmor()` when all five slots are non-null and each has `tier == "tier-demonic"`. Never
  set back to `false`. Persisted. It (a) permits `dropNecklace()` and (b) shows `#upgrades`
  (five talisman slots). It does **not** gate `craft()` and is not required to craft a talisman
  once a necklace exists. If `talismansEnabled` is true, necklaces keep dropping even after
  unequipping/selling the demonic set; and `#upgrades` stays visible (B18).
- `#upgrades` has **five** slots (`embed.html:115–121`), despite the guide saying "four"
  (`page.html:216`) and the stale `//MAX 4` comment (`crafting.js:135`).

Necklace acquisition is entirely in `dropNecklace()` (§2.4): requires raw luck > 99,
`talismansEnabled`, the stage's RNG, `uniqueCheck`, and inventory space. It is not gated by the
three drop checkboxes.

### 3.6 Talisman craft sequence summary

1. Reach raw luck ≥ 100 → `craftingEnabled`; build a full demonic set → `talismansEnabled`.
2. Farm item-drop events until the next necklace drops (Ruby→Silver→Diamond→Sapphire→Bone; one
   at a time, in order; each must be absent from inventory/cube to drop). Necklace items are
   `tier='material'`, `val="140"`, unique by type.
3. Put `[next necklace, Crystal, Crystal]` in the cube and click craft → talisman; the whole
   cube is consumed; `talismans.length` advances.
4. T5 increments `bone_stacks` and enables reload stacking under the original code.

The guide's formula "项链+2个水晶=护身符" is simplified: the necklace must be the specific next
one in the sequence, and exactly 2 Crystals are required.

### 3.7 Prestige and `bone_stacks` — exact semantics

Persistent fields: `sprestige` and `sbone_stacks` cookies (`init.js:93–105`; `cookie.js:40–41`).
They are **not** removed by `removeCookies()` (`cookie.js:48–117`), so they survive both
`resetGame()` and the version-mismatch wipe; the reset confirmation says "except prestige", and
`bone_stacks` is also retained (B22).

`updatePrestige()` runs in every 20 ms `update()` (`main.js:579, 1274–1314`):

1. If cookie `sprestige` exists: `prestige = cookie sprestige`.
2. If cookie `sbone_stacks` exists and `bone_stacks < cookie`: `bone_stacks = cookie`.
3. Apply the first matching talisman branch (all independent `if`s; later ones override):

   ```
   if talismans[0] == "141": prestige = 11  + bone_stacks*634
   if talismans[1] == "142": prestige = 34  + bone_stacks*634
   if talismans[2] == "143": prestige = 104 + bone_stacks*634
   if talismans[3] == "144": prestige = 315 + bone_stacks*634
   if talismans[4] == "145": prestige = 315 + bone_stacks*634
   ```

   (`11`, `11+23=34`, `11+23+70=104`, `11+23+70+211=315`, then T5 uses the same 315 base plus
   the bone stacks.)
4. If cookie `sprestige` exists and computed `prestige < cookie`: `prestige = cookie`.
5. Write `prestige` to `#prestige`.

`updateTalismans()` is called at page ready (`main.js:10`) and after a successful talisman craft
(`crafting.js:145`). If `talismans[4] == "145"`, it does `bone_stacks += 1`
(`main.js:1336–1340`). It does not check `talismansEnabled` or anything else.

Consequences (normal progression, fresh cookies):

| State | `bone_stacks` | Prestige |
|---|---:|---:|
| T1 only | 0 | 11 |
| T1–T2 | 0 | 34 |
| T1–T3 | 0 | 104 |
| T1–T4 | 0 | 315 |
| T1–T5 just crafted | 1 (incremented by the craft's `updateTalismans`) | 315 + 634 = **949** |
| Reload with T5 | +1 again (e.g. 2) | 315 + 1,268 = **1,583** |
| Reset, then re-craft T1 (T5 gone, bone retained) | e.g. 2 | **11 + 1,268 = 1,279** |

So T5's tooltip "Adds 634 prestige" is true at the moment of crafting (because the increment
makes `bone_stacks = 1`), and each subsequent page load with T5 adds another 634 — if the
incremented value gets saved. The cookie is written every 10 s (`cookie.js:1–43`); reloading
faster than that can lose the increment, because `init.js` reads the old cookie and
`updateTalismans()` increments the old value. `updatePrestige()`'s max-with-cookie step also
means prestige never decreases below the last saved value. The 315-plus-bone formula and the
T1–T4 bone term are original behavior (B7).

Because the T1–T4 formulas also include `bone_stacks*634`, after a T5 run and reset (talismans
wiped, `bone_stacks` retained) re-crafting an early talisman grants the accumulated stacks.
`bone_stacks` is also synced from the cookie every 20 ms, and T5 increments even if
`talismansEnabled` is false (e.g. a weird save).

Prestige has exactly one gameplay effect: `+10*prestige` EXP on **every attack event**
(`main.js:246`). It does not add gold or drop chances and is not spent. With T2 a click gives
`10 * (D + 1 + 10p)` EXP; each merc type tick gives `P + 10p`; each poison tick gives
`7*magic + 10p`; lightning/meteor give `P + 10p`. This is why prestige quickly dominates
leveling. See B6 for the recommended recreation behavior.

### 3.8 Guide vs. code for crafting/talismans

- Guide: "合成必须要有：（1）碳coal+（2）材料+（3）蓝装" — true only for R1; with T4, rare
  equipment can substitute for blue; the other recipes use no Coal.
- Guide: "三个一样的素材(不是武器装备)+牺牲1条龙=煤" — code excludes **Coal** itself and
  necklaces, includes Crystal, and requires exactly 3 of one eligible type.
- Guide: "任意合成材料+水晶=随机材料" — code requires **exactly one** Crystal plus at least one
  other material; the result is one of the **six base materials** (never Crystal); the input
  type is excluded only if it is a base material (necklace inputs yield uniform six); a
  necklace can be consumed.
- Guide: "全身紫装后再次出现四个格子" — code has **five** talisman slots; `#upgrades` appears
  when `talismansEnabled`, which is latched.
- Guide: "项链+2个水晶=护身符" — code requires the specific next necklace in order, exactly 2
  Crystals, and strict talisman order; necklace drops require full demonic set (`talismansEnabled`),
  raw luck > 99, and are not checkbox-gated.
- Guide does not describe talisman effects (tooltips are English in the JS/HTML) or the
  prestige stacking behavior.

---

## 4. Mercenaries

### 4.1 Types, prices, DPS and tooltips

Four `setInterval` attack timers run at 1,000 ms each (`main.js:1157–1191`). Prices are
recomputed every 20 ms in `update()` (`main.js:713–716`) from the **current** count `n`:

| Type | Button / count | DPS | Price to buy next (count `n`) | Attack event (`P`) | HTML initial price | Tooltip |
|---|---|---:|---|---|---:|---|
| Skeleton | `#button2` / `#merc` | 1 | `10 + round(n^1.6)` | `P = merc*1` | 10 | 雇佣骷髅 (1点伤害/秒) 每隔 15 秒就会死亡一个 |
| Goblin | `#button11` / `#merc1` | 5 | `1000 + round(n^1.9)` | `P = merc1*5` | 1,000 | 雇佣地精 (5点伤害/秒) 每隔 30 秒就会死亡一个 |
| Golem | `#button22` / `#merc2` | 10 | `10000 + round(n^2.5)` | `P = merc2*10` | 10,000 | 雇佣石像人 (10点伤害/秒) 每隔 3 分钟就会死亡一个 |
| Dragon | `#button33` / `#merc3` | 100 | `1000000 + round(n^3.33)` | `P = merc3*100` | 1,000,000 | 雇佣神龙 (100点伤害/秒) 不朽的 |

Tooltip texts are set in `main.js:52–55` (overwriting the HTML ones) and `embed.html:125–150`.
The goblin `def*60` lifetime extension and the golem 50% refund are **not** mentioned in the
merc tooltips (only in the death logs).

Price examples (cost to buy the next unit; `n` is the count before purchase):

| n | Skeleton | Goblin | Golem | Dragon |
|---:|---:|---:|---:|---:|
| 0 | 10 | 1,000 | 10,000 | 1,000,000 |
| 1 | 11 | 1,001 | 10,001 | 1,000,001 |
| 2 | 13 | 1,004 | 10,006 | 1,000,010 |
| 3 | 16 | 1,008 | 10,016 | 1,000,039 |
| 5 | 23 | 1,021 | 10,056 | 1,000,213 |
| 10 | 50 | 1,079 | 10,316 | 1,002,138 |
| 50 | 533 | 2,691 | 27,678 | 1,454,538 |
| 100 | 1,595 | 7,310 | 110,000 | 5,570,882 |

- To own `k` units of a type you pay `sum_{n=0}^{k-1} price(n)`; marginal cost increases with
  count. Prices fall again when a unit dies (count decreases).
- `buyMerc*()` (`main.js:1098–1135`): sets the type's timer anchor to `Date.now()` **only if the
  count was 0 before purchase**, then `gold -= price; count += 1`. There is no gold validation
  inside the buy function; the buttons are disabled in `update()` when `gold < last-tick price`.
  A 20 ms window can allow a purchase with a stale price and drive gold negative (then clamped
  to 0) (B19).
- Buttons are disabled/faded when `gold < price`; the price is the last computed value, one tick
  behind the count. The button always shows the next price with commas.
- Buying does not reset/attack timers for additional units when count > 0; the anchor stays at
  the first purchase/page load. See §4.3.

### 4.2 Attack cadence and yields

- Each of the four types has its own `setInterval(..., 1000)` created at script load, in order
  skeleton, goblin, golem, dragon. On each tick, if its count > 0, it calls
  `clk('merc', count*DPS)` as a **single attack event** (`main.js:1157–1191`).
- A merc event: `exp += P + 10*prestige`; `gold += round(U*P)`; then the full potion/drop
  pipeline of §2 (including materials, necklaces, equipment, potions). No HP loss to the player.
- A large army does not multiply the number of drop events: one event per second per merc type,
  regardless of count. Merc events also occur while the player is dead (hp=1), while frozen, and
  during spells. T2 does not affect them.
- Merc attacks begin at the next 1 s boundary after page load, even if the merc was bought a
  moment earlier; they can interleave with the poison tick and each other. Order between the
  independent intervals is not deterministic; only outcome distributions matter.
- Mercenaries persist in cookies (counts), but their timer anchors do **not**.

### 4.3 Death timers and lifetimes — exact algorithm

There is **one** timer chain per type, not one per unit. Anchors are set when the first unit of
that type is bought (`count` was 0), or left at 0 after a page load. Each chain is a recursive
`setTimeout`; at each callback one unit can die, then the next callback is scheduled.

Initial values: `skeletonTimer = goblinTimer = golemTimer = 0` (`init.js:121–123`);
`skeletonCounter = 15000`, `goblinCounter = 30000`, `golemCounter = 180000`
(`main.js:1198, 1218, 1238`). The `kill*()` functions are invoked once synchronously at script
load (`main.js:1216, 1236, 1257`), which starts the chain, and `dragon` has no kill function
(`main.js:1260`).

**Skeleton** (`main.js:1198–1216`):

```
killSkeleton callback:
  if (merc > 0 && now - skeletonTimer > skeletonCounter && !freezeLive):
      merc -= 1; log('一个骷髅已散架.')
  skeletonCounter = checkT(1) ? 15000*10 : 15000
  setTimeout(killSkeleton, skeletonCounter)
```

So `skeletonCounter` is both the deadline and the scheduling interval. T1 makes both 150 s.
`skeletonTimer` is the anchor; it is not reset on death. If `merc` is still > 0, later callbacks
continue to kill one at each interval.

**Goblin** (`main.js:1218–1236`):

```
killgoblin callback:
  if (merc1 > 0 && now - goblinTimer > 30000 + def*60 && !freezeLive):
      merc1 -= 1; log('一个地精死亡.')
  goblinCounter = checkT(1) ? 30000*10 : 30000
  setTimeout(killgoblin, goblinCounter)
```

- Deadline: `30,000 + def*60` ms = **30 s + 60 s per point of `def`**; `def` is evaluated at
  callback time; no cap.
- T1 changes only the **check interval** (30 s → 300 s), not the deadline. With one goblin, the
  actual death comes at the first callback whose elapsed time exceeds the deadline; with T1
  that can be anywhere from just over the deadline to the deadline + 300 s, and the average life
  is about `deadline + 150 s` vs `deadline + 15 s` without T1 (~4× for small `def`, not 10×).
  With several goblins, only one dies per callback, so the aggregate time to lose a group is
  about 10× longer (one per 300 s vs one per 30 s). See B9.
- Like the skeleton, `goblinTimer` is the first-purchase/load anchor, not reset on death.

**Golem** (`main.js:1238–1257`):

```
killgolem callback:
  if (merc2 > 0 && now - golemTimer > 180000 && !freezeLive):
      merc2 -= 1
      gold += floor(mercPrice2 / 2)
      log('一个石像人死亡. 你回收到它 50%的金钱')
  golemCounter = checkT(1) ? 180000*10 : 180000
  setTimeout(killgolem, golemCounter)
```

- Deadline is fixed at 180,000 ms; T1 changes only the check interval (180 s → 1,800 s). Same
  single-unit/group behavior as goblin: for a group the aggregate is ~10×; for one unit the
  lifetime is 180 s .. 1,980 s, average ~1,080 s vs ~270 s without T1 (~4×).
- Refund: `floor(mercPrice2/2)` where `mercPrice2` is the price computed in the last `update()`
  for the current count **before** the decrement, i.e. the next-golem price for `n` golems,
  `10000 + round(n^2.5)`. Examples of refund at death when `n` golems existed: `n=1 →
  floor(10001/2)=5,000`; `n=2 → floor(10006/2)=5,003`; `n=10 → floor(10316/2)=5,158`; `n=100 →
  floor(110000/2)=55,000`. It is not half of cumulative spend and not half of the last purchase
  price (for `n=1`, the player paid 10,000 and gets 5,000). See B20.

**Dragon**: no death timer; immortal (`main.js:1260`). It can be removed only by R3 dragon
sacrifice (`merc3--`). `dragonTimer` is set in `buyMerc3` but never read.

**Freeze interaction**: all three kill checks include `&& !freezeLive`. A callback that fires
during Freeze does not kill and reschedules; the elapsed time keeps running. Once Freeze ends,
the next callback can kill one unit (no catch-up for skipped callbacks). With long T1 intervals,
a 10 s Freeze can postpone a death by almost a whole interval. See B36.

**T1 acquired mid-chain**: the pending timeout was scheduled with the old counter, so the next
callback still uses the old deadline/interval; at its end T1 sets the new counter and schedules
the longer timeout. T1 is never removed except by a full reset/version wipe (which also removes
talismans).

**Timer anchor lifecycle**:

- First purchase of a type (count 0→1) sets that type's anchor to the purchase time.
- Further purchases while count > 0 do not change the anchor.
- Deaths do not change the anchor. If count reaches 0 and is later bought again, the anchor is
  reset to the new purchase time.
- The recursive chain itself is started at page load and is not restarted on purchase; purchase
  only sets the anchor. Thus first deaths depend on page-load phase and anchor.

### 4.4 Reload behavior and the golem/gold bug

`skeletonTimer`/`goblinTimer`/`golemTimer` are not saved (only counts are; `cookie.js:11–14`).
On reload they are 0, and the kill chains start at script load. Therefore, if a saved count is
> 0:

1. The initial synchronous `killSkeleton()` / `killgoblin()` / `killgolem()` call runs with
   `now - 0 > deadline` and `!freezeLive` (freeze flags are not saved) → **one unit of each
   saved type dies immediately** (before the first `update()` tick).
2. The count remains at the anchor 0, so each later callback kills one more unit per interval
   until the count is 0. (The initial callback also sets the counter for the next interval; for
   skeleton/golem, T1 is applied after the kill check.)
3. For golem, the refund expression uses `mercPrice2`, which is `undefined` before the first
   `update()` tick: `gold += floor(undefined/2)` → `NaN`. `update()` later does
   `if (isNaN(gold)) gold = 0`, so reloading with at least one saved golem can **wipe the
   player's gold** as well as kill a golem. (For skeleton/goblin no refund, so no gold loss.)

The initial `log()` calls from these pre-DOM callbacks may also be lost because `#log` does not
exist yet during `<head>` script execution. This is a high-severity reload bug (B8).

If the count is 0 on load, nothing happens until the first purchase; then the anchor is the
purchase time and the chains are already running from load. Note that the chain phase is always
anchored to page load, not to purchase.

### 4.5 UI behavior for mercenaries

- Buttons `#button2`, `#button11`, `#button22`, `#button33` are `<button>` elements, initially
  `disabled` (`embed.html:125, 132, 139, 146`). `update()` sets `disabled` based on
  `gold < mercPrice*` and adds `.fade` to the wrapper when unaffordable (`main.js:655–679,
  742–769`).
- Each button shows count and next price; `#mercPrice*` are updated each tick with comma
  formatting (`main.js:771–774`).
- Click handlers call `buyMerc()`..`buyMerc3()`; buying does not log anything.
- Counts are clamped ≥ 0 in `update()` (`main.js:694–701`).
- Death logs:
  - `一个骷髅已散架.` (`main.js:1205`)
  - `一个地精死亡.` (`main.js:1225`)
  - `一个石像人死亡. 你回收到它 50%的金钱` (`main.js:1246`)
- Merc DPS shown in the `#dmg` line: `+ (merc + merc1*5 + merc2*10 + merc3*100)/s`
  (`main.js:798–803`). Poison is not shown.

### 4.6 Recommended recreation semantics for timers

The exact original model is easy to reproduce with one timer per type and an anchor per type.
For a playable recreation, the audit recommends:

- Keep the aggregate per-type timer model and the goblin `def*60` extension (faithful).
- Fix the **reload** bugs: initialise anchors to "now" when a saved count is > 0, and make sure
  the golem refund uses a valid price (no NaN) — see B8.
- Decide deliberately on T1 for goblin/golem (B9): either keep the original
  interval-only behavior (faithful; group aggregate ~10×, single-unit ~4×) or apply ×10 to both
  deadline and interval so the tooltip is literally true. If using a simpler per-unit lifetime
  model (each merc dies X seconds after purchase), apply T1 to both deadline and cadence and
  document that this differs from the original aggregate callback model.

---

## 5. Spells

### 5.1 Requirements, costs, durations, effects

`magic.js` defines the requirements and the cast functions; `updateMagic()` recomputes costs and
updates buttons/tooltips/expiry every 20 ms.

| Order / key | Spell (id) | Hotkey | Magic req | Base cost | Duration | Live flag | Effect |
|---:|---|---|---:|---:|---:|---|---|
| 1 | Freeze (`#freeze`) | `1` (keyCode 49) | 20 | 60 | 10 s | `freezeLive` | While live: click attacks deal no HP loss; skeleton/goblin/golem kill callbacks skip killing. Does not stop merc/poison attacks, drops, EXP, or timers. |
| 2 | Lightning (`#lightning`) | `2` (50) | 50 | 20 | instant | none | Calls `clk('lightning', magic*21)`: `exp += 21*magic + 10p`; `gold += round(U*21*magic)`; **no** potions/items/drops; no HP loss. No cooldown. |
| 3 | Enchant (`#enchant`) | `3` (51) | 100 | 60 | 20 s | `enchantLive` | Click attack value `D = 3*dmg`: the `dmg`-based part of click EXP and the first gold roll are tripled (the flat `+1` and `+10*prestige` EXP are not). Does not affect mercs/poison/lightning/meteor, and does **not** triple HP loss. Displayed `dmg` becomes `dmg*3`. |
| 4 | Meteor (`#meteor`) | `4` (52) | 170 | 50 | instant | none | Calls `clk('meteor', magic*181)`: `exp += 181*magic + 10p`; **no** gold, potions, items or drops; no HP loss. No cooldown. |
| 5 | Poison (`#poison`) | `5` (53) | 250 | 80 | 60 s | `poisonLive` | While live, every 1 s calls `clk('merc', magic*7)` using **current** magic: `exp += 7*magic + 10p`, `gold += round(U*7*magic)`, full drops/potions. Not affected by Enchant or Freeze. |
| 6 | Wealth (`#wealth`) | `6` (54) | 350 | 100 | 10 s | `wealthLive` | Sets effective luck `Le = 2*luck` for `luckFactor` (item/material/legendary drop formulas); display shows `luck*2`. Does **not** change raw `luck` gates (`>99`) or crafting. |

Requirements and base costs: `magic.js:2–29, 35–46`. Requirements/durations in `updateMagic()`;
casts in `magic.js:184–280`; keyboard in `magic.js:282–312`.

Cast order inside each function: check `magic >= req`, `mana > cost` and (for live spells)
`!live`; subtract `mana -= cost`; set live/start or call `clk`; log. Effects are applied
immediately or over the following ticks. Enchant's `D` is read at each click from the current
`dmg`; if equipment changes during the 20 s, the new `dmg` is tripled. Poison's power is
recomputed each tick from current `magic`. Freeze's protection applies to any click while
`freezeLive` is true regardless of when it began.

### 5.2 Cost formula

For every spell (`magic.js:35–46`), with `m = floor(magic/10)`:

```
cost = floor(base * (1 - m/(900+m))) = floor(base * 900 / (900 + m))
```

`cost` is an integer; tooltips display it with `Math.round`. Base costs: meteor 50, freeze 60,
enchant 60, lightning 20, poison 80, wealth 100. Examples:

| magic | m | freeze (60) | lightning (20) | meteor (50) | poison (80) | wealth (100) |
|---:|---:|---:|---:|---:|---:|---:|
| 0 | 0 | 60 | 20 | 50 | 80 | 100 |
| 100 | 10 | 59 | 19 | 49 | 79 | 98 |
| 1,000 | 100 | 54 | 18 | 45 | 72 | 90 |
| 9,000 | 900 | 30 | 10 | 25 | 40 | 50 |

Cost reduction is very slow until magic is enormous (it approaches 0 only at extreme magic:
cost 0 requires `m > 900*(base-1)`); magic's main value is meeting the requirement thresholds.
Requirements are `magic >= req` (equality allowed). `magic` is `staff.val + magicpoints`.

### 5.3 Strict mana condition and no regeneration

- Every gate — button enable in `updateMagic()` and the guards in the cast functions — uses
  **`mana > cost`**, not `>=`. If `mana == cost`, the spell is not castable and the button is
  disabled/faded. See B27.
- `mana` is consumed only by casts; it never regenerates (the regen code is commented out,
  `main.js:566–568`). Potions give +10 (only if `mana < 100`; clamp 100). Mana potions come from
  drops or R2.
- Since initial mana, costs and potion gains are integers, a successful cast under strict `>`
  leaves at least 1 mana; mana normally cannot reach 0 by casting. A zero-cost spell still
  requires `mana > 0` and leaves mana unchanged.
- `if (mana < 0) mana = 0` is a safety clamp (`main.js:651–653`).
- Buttons are disabled if `magic < req` **or** `mana <= cost` **or** (live spells) `live` is
  true. Tooltip text shows only the requirement when `magic < req`; otherwise it shows the cost
  and description even when mana is insufficient or the spell is live (`magic.js:58–169`).
- The spell elements are `<div>`s with a `disabled` attribute; that attribute does not prevent
  `onclick` on a div. The actual protection is the guard inside each cast function. Similarly,
  keyboard shortcuts call the functions directly. This is why the strict checks in the functions
  are authoritative.

### 5.4 Timers, live flags and reload

- `freezeDuration = 10`, `enchantDuration = 20`, `poisonDuration = 60`, `wealthDuration = 10`
  (`magic.js:37–44`), stored in `freezeStart`, `enchantStart`, `poisonStart`, `wealthStart` as
  `Date.now()` at cast.
- `updateMagic()` clears each live flag when `now - start > duration*1000` and empties the
  timer span; otherwise displays `Math.round((duration*1000 - elapsed)/1000)` in the spell's
  `.timer` (`magic.js:81–87, 105–111, 146–152, 171–177`). Expiry is strict `>` and checked every
  20 ms, so a spell effectively lasts slightly over its nominal duration.
- Live spells cannot be recast while live (`!live` in button gate and function guard).
  Lightning and meteor have no live state and can be cast repeatedly as long as mana permits.
- Live flags and start times are **not persisted** (not in `cookie.js`). Reloading clears
  Freeze/Enchant/Poison/Wealth immediately; the mana already spent stays spent. (Frozen state,
  etc. therefore cannot be saved.)
- The five spell timers are checked independently; being frozen does not prevent casting other
  spells, and casting another spell while one is live is allowed.
- Spells can be cast while the player is "dead" (hp = 1), while the rat button is disabled, and
  regardless of whether the staff is equipped (see §5.5). Casting spells does not cause HP loss.

### 5.5 Staff visibility, hotkeys, and the hidden-cast loophole

- `updateArmor()` shows `#spells` iff `staff != null`, and hides it otherwise
  (`main.js:161–166`). `#spells` starts with `display:none` (`embed.html:77`). `updateArmor()`
  is called at page ready and after equip/unequip/cube operations, so the spell bar appears only
  while a staff is equipped.
- `magic` is still `staff.val + magicpoints` when no staff is equipped; without a staff,
  `magic = magicpoints` (`main.js:839–845`). Requirements are checked against `magic`.
- The keyboard listener is bound to `document` `keyup` (`magic.js:282–312`):
  `1` Freeze, `2` Lightning, `3` Enchant, `4` Meteor, `5` Poison, `6` Wealth,
  `Q` health potion, `W` mana potion. The functions do **not** check whether a staff is equipped
  or whether `#spells` is visible. Therefore a player with no staff but enough `magicpoints` to
  meet a requirement (e.g. 20 magic points → Freeze req 20) can cast that spell via hotkey while
  the spell bar is hidden. This is a real original behavior/loophole (B16).
- Key codes are the top-row number keys 49–54 and Q/W 81/87; numpad variants are not handled.
  There is no focus/typing filter. Shortcut handling is on `keyup` only.
- The 17yy operation hint says "数字1-5键使用技能" and omits `6` for Wealth
  (`page.html:152`); the actual code has six spells. Q and W are health/mana potions.
- The HTML `#spells` has six 50×50 `div.spell` elements in order: freeze, lightning, enchant,
  meteor, poison, wealth; the four timed spells have a `.timer` child, lightning/meteor do not
  (`embed.html:78–99`).

### 5.6 Spell logs and known text issues

- Freeze: `老鼠将被冰冻 10 秒.` (`magic.js:196`)
- Enchant: `你的攻击力在 20 秒内增加三倍.` (`magic.js:210`)
- Meteor: `你使用流星击杀了 {magic*181} 老鼠.` (`magic.js:225`)
- Lightning: `你利用闪电击杀了 {magic*21} 老鼠.` (`magic.js:240`)
- Poison: `老鼠已中毒并且受到 {magic*7} 伤害在 60 秒内.` (`magic.js:255`, power at cast time)
- Wealth: `你的攻击伤害在 10 秒内增加三倍.` (`magic.js:278`) — **wrong text**: the actual
  effect is double luck for drop rates (`#luck` displays `luck*2`), and the tooltip says
  "双倍幸运值". Fix the log text in the recreation (B17).
- Lightning's tooltip says it destroys carried items; the actual behavior is no potion/item
  drops but it still grants gold (B17). Meteor grants no gold and no drops.

---

## 6. Inventory, equipment, cube, selling, space, points, save

### 6.1 Inventory capacity, stacking and buying space

- Initial capacity `inventorySize = 8` (`init.js:76`). Each buy adds 4 (`main.js:109–116`);
  there is no upper limit.
- **Effective capacity** used for checks is
  `inv.length - numMaterialStacks` = non-material items + distinct material types
  (`main.js:315, 423, 891, 974, 1393`; derivation in §2.6). Materials of the same type stack
  into one slot; each distinct necklace type (material) takes one slot; every equipment item
  takes one slot. Cube items and equipped items do not count.
- `numMaterialStacks` is a derived global recomputed in `updateEq()` (`main.js:455–516`); it is
  not saved.
- Capacity checks:
  - equipment drops, necklace drops, `.box-take-out`, `.unequip`: `effective_used >= size` →
    log `背包已满`, action fails/lost.
  - material drop: full **and** no existing stack of that type → fail; full **with** an existing
    stack of that type → allowed (no new slot); not full → allowed.
  - `craft()` start: `effective_used >= size` → log `Inventory full` and abort everything.
  - cube displacement (`.put-into-box`, `.put-into-box2`, material `.equip`): **no check**;
    can push the evicted cube item into inventory even when full (B13).
- `#buySpace` (left chest icon, `embed.html:165`, `main.js:109–116`):
  - `inventoryCost = inventorySize^4` recomputed every `update()` (`main.js:582`).
  - Buy guard is strict `if (gold > inventoryCost)`; if `gold == inventoryCost` the purchase does
    **not** happen. No feedback/log if unaffordable. See B11 and B41.
  - Effect: `gold -= inventoryCost; inventorySize += 4`; no immediate recompute of
    `inventoryCost` (next tick), no immediate cookie save.
  - Cost table: 8 → 4,096; 12 → 20,736; 16 → 65,536; 20 → 160,000; 24 → 331,776; 28 → 614,656;
    32 → 1,048,576; 36 → 1,679,616; 40 → 2,560,000; etc.
  - The element is an `<a><img></a>` with an inline `onclick`; it is never disabled. The initial
    tooltip says "购买4个库存空间花费 4,096金币"; the dynamic tooltip is set each tick with
    comma formatting (`main.js:584`).
- **Inventory display** (`main.js:590–602`, `style.css:68–78, 93–104`):
  - Items are 70×70 cards, 4 per row (Bootstrap border-box + 2px margins; `#inv` width 290px).
  - For `inventorySize <= 36`: height = `2*(size/4) + (size/4)*70 + 2` px = `rows*72 + 2`
    (8 → 146px, 12 → 218px, … 36 → 650px).
  - For `inventorySize > 36`: height fixed at 650px, `overflow-y: scroll`, width 308px.
  - Initial inline height is 146px (`embed.html:170`); 2 rows for 8 slots.
- `updateEq()` renders both `#inv` and `#cube` (`main.js:451–559`):
  - Equipment cards: `tiers/<lowercase type>-<tier>.png`, value, and three action icons:
    put-into-box (`class="put-into-box2 craft"`), equip (`class="equip"`, title `装备`), sell
    (`class="del"`, title `出售`).
  - Material cards: `craft/<type>.png`, `xN` stack count for the first card of that type in
    inventory, and action icons: "use"/equip (`class="equip"`, title `使用`) and sell
    (`class="del"`, title `Sell` — English in the original here). Necklaces are materials and
    render this way; their value is not shown.
  - Cube cards: image plus take-out icon (`class="box-take-out"`, title `取出`); materials in the
    cube are individual cards (no stack count).
  - Any card whose title contains `"ecklace"` gets CSS class `tier-unique` (green border/color,
    `main.js:550–557`; `style.css:220–223`).
- Material stack display has a selector bug for names containing spaces (`Ruby necklace`);
  unique necklaces never stack in normal play, so it is not visible. Use a robust UI instead
  (B35).
  - Item DOM ids are the item's `hash` (§2.5). Same-millisecond duplicates collide (B31).

### 6.2 Equip / unequip and cube flows

All inventory/cube/slot changes call `updateEq()` and/or `updateArmor()`; derived combat stats
are recomputed on the next 20 ms `update()` tick. `updateArmor()` is what recalculates
`craftingEnabled`, `talismansEnabled`, and `#spells` visibility.

#### Equip from inventory (`.equip`, `main.js:1038–1093`)

- Clicking the equip icon on an `Armor`, `Weapon`, `Helmet`, `Staff` or `Gloves` card:
  - If the corresponding slot is occupied, the old item is pushed into `inv` (`inv.push(old)`);
  - the clicked item becomes the slot's item;
  - the clicked item is removed from `inv` (`inv.splice(i--,1)`).
  - Net inventory count is unchanged; there is no capacity check (not needed). The old item is
    pushed *before* the clicked item is removed; with the same hash collision this loop could
    process unexpectedly (B31).
  - `updateArmor(); updateEq();` are called. Equipping a staff shows `#spells`; equipping the
    fifth demonic item sets `talismansEnabled`; other stats apply next tick.
- Clicking `.equip` on a **material or necklace** does not equip it: it falls into the `else`
  branch and moves it into the cube (same logic as `.put-into-box2`, including evicting
  `cube[0]` to inventory without a capacity check). `updateArmor(); updateEq();`.

#### Unequip (`.unequip`, `main.js:972–1007`)

- If `effective_used >= inventorySize` → log `背包已满`, do nothing.
- Otherwise the slot's item is pushed to `inv` and the slot set to `null`; `updateArmor()`;
  `updateEq()`.
- There is no per-slot "bag full" exception for materials (not applicable) and no auto-stack.

#### Move equipped item into cube (`.put-into-box`, `main.js:910–940`)

- If `cube.length == 3`: `inv.push(cube[0]); cube.splice(0,1)` — **no inventory capacity
  check**.
- Push the equipped item onto `cube`; set its slot to `null`; `updateArmor(); updateEq()`.
- Consequences: the item is unequipped (stats/spells/talismans recomputed next tick), and if
  the cube was full the oldest cube item is returned to inventory possibly beyond capacity.

#### Move inventory item into cube (`.put-into-box2`, `main.js:941–968`)

- Find the item by hash in `inv`.
- If `cube.length == 3`: `inv.push(cube[0]); cube.splice(0,1)`; then push the clicked item onto
  the cube; else just push it.
- Remove the clicked item from `inv` (`inv.splice(i--,1)`); `updateEq()` only (no
  `updateArmor()`).
- Again, no capacity check on the evicted cube item. Net inventory count normally unchanged
  (one out, one in), but the evicted item can be an extra material/equipment and push effective
  usage above capacity.

#### Take item out of cube (`.box-take-out`, `main.js:887–908`)

- If `effective_used >= inventorySize` → log `背包已满`; do nothing. (This blocks even a
  material whose type already stacks in inventory; B14.)
- Otherwise find the cube item by hash, push it into `inv`, remove from `cube`;
  `updateArmor(); updateEq()`.

#### Cube size and persistence

- The cube normally holds at most 3 items. The displacement logic above enforces this by
  evicting `cube[0]` on a 4th insertion (only when `cube.length == 3` exactly). Cube contents are
  saved in the `scube` cookie and restored on load.
- Cube items cannot be sold directly; take them out first. They are not counted against
  inventory capacity.
- The `#cube` UI is inside `#crafting`; when crafting is disabled the cube is hidden but its
  contents still exist and still block/participate in capacity only when taken out. (A saved
  cube with crafting disabled is possible if `craftingEnabled` was reset/wiped while `scube` was
  not, or via cookie manipulation.)
- Materials in the cube are individual items: two Crystals in the cube are two `Item` objects
  with distinct hashes, occupying two of the three slots.

#### Recipe-relevant equip/cube interactions

- Moving equipment from an equipped slot into the cube is the only way to feed an equipped item
  into R1/R5 without unequipping it first; it still consumes stats immediately.
- `updateArmor()` is **not** called by `craft()`; after crafting, no slot changes. After
  crafting an item into inventory, it must be equipped manually.
- `craftingEnabled` is set in `update()` too (line 608), so the crafting UI can appear one tick
  after raw luck crosses 100. `talismansEnabled` is only set in `updateArmor()` (equip/cube
  events); equipping the last demonic item triggers it.

### 6.3 Selling

#### Single-item sell (`.del`, `main.js:1011–1036`)

- Triggered by the coin icon on an inventory card (not equipped, not cube). Finds items in
  `inv` with the matching hash and removes them.
- Gold added **per item** by tier:

  | Tier | Gold |
  |---|---:|
  | `tier-rare` | `floor(val * 200)` |
  | `tier-magic` | `floor(val * 10)` |
  | `tier-legendary` | `floor(val * 3000)` |
  | `tier-demonic` | `floor(val * 9000)` |
  | anything else (materials, necklaces) | `3000` |

- Because each material unit is a separate `Item` in `inv`, selling a material stack removes
  **one unit** (the clicked hash) and pays 3,000, not the whole stack. Necklaces also sell for
  3,000. This is not mentioned in the guide.
- `updateEq()` is called; `updateArmor()` is not needed (inventory only).
- There is no confirmation and no log. The item's `hash` is used; same-millisecond collisions
  can cause multiple items to be sold (B31).

#### Sell-all (`sellAll()`, `main.js:72–106`; `#sell-all`, `embed.html:169`)

- Iterates `inv` and sells everything **except**:
  - `tier-legendary` (explicitly excluded),
  - `tier-demonic` (explicitly excluded),
  - `material` (materials and necklaces; explicitly excluded).
- Sold: `tier-rare` at `floor(val*200)` and `tier-magic` at `floor(val*10)`. The `else` branch
  (`+3000`) is unreachable for the standard tiers because the outer `if` already excludes the
  three kept tiers; it would only apply to an unknown tier.
- `updateEq()` once at the end; no `updateArmor`, no log, no confirmation.
- The tooltip `卖掉除传奇装之外的所有装备` ("sell all equipment except legendary") is inaccurate:
  demonic equipment, materials and necklaces are also kept. The code's legendary sell branch was
  commented out (`main.js:89–91`). See B15.

#### Gold from sales

- Added immediately to `gold`; displayed with commas. If `hp < 1` at the next 20 ms `update()`,
  the gold is zeroed along with all other gold (death). Sales are not blocked while dead.

### 6.4 Attribute point allocation and reset (UI side)

- Four "+" icons (`#addDmg`, `#addDef`, `#addMagic`, `#addLuck`) are spans/anchors with click
  handlers (`main.js:13–39`). Each click: if `points > 0`, increment the matching pool and
  decrement `points`. No log/feedback.
- `#reset-points` (`main.js:40–50`; `embed.html:54`): if `gold > 100000` (strict), subtract
  100,000 gold, zero the four pools, set `points = sum`. It always charges when the gold test
  passes, even if no points are allocated. No confirmation or log. See B10.
- The canonical unspent count is recomputed every tick from `floor(lvl/3) - allocated`
  (`main.js:631`); the `points` variable also exists in cookies but is overwritten.
- Resetting points can drop raw luck below 100; `craftingEnabled` stays latched (B18) while
  material/necklace drops stop until raw luck is ≥ 100 again.
- Point allocation does not cost gold; only respec does. Points can be allocated to any pool in
  any order, and each point adds exactly +1 to `dmg`/`def`/`magic`/`luck` via the formulas in
  §1.1.

### 6.5 Save, load, reset, version wipe

#### Save (`cookie.js:1–43`)

Every 10,000 ms, the following globals are written as cookies with `expires: 360` days and
`$.cookie.json = true` (JSON encoding, set in `init.js:14`):

```
slvl, shp, smana, sexp, sgold,
smerc, smerc1, smerc2, smerc3,
spotions, smanapotions,
spoints, sdmgpoints, sdefpoints, smagicpoints, sluckpoints,
sinv, scube,
sarmor, shelmet, sweapon, sstaff, sgloves,
scraftingEnabled, sinventorySize,
stalismans, stalismansEnabled,
sprestige, sbone_stacks
```

Not saved (or derived on load):

- `lastRatTier` (rat-tier log only);
- all spell live flags, start times and remaining durations (`freezeLive/...`, `*Start`);
- mercenary timer anchors (`skeletonTimer`, `goblinTimer`, `golemTimer`) — only counts are saved;
- drop checkbox states (HTML defaults to checked each load);
- `#log` contents, `inventoryCost`, `mercPrice*`, `def/dmg/magic/luck`, `luckFactor`,
  `numMaterialStacks`;
- `lvl` is saved (`slvl`) but recomputed from `exp` when `exp>0`; `points` is saved but
  recomputed from level/allocations. `lvl` stays at its saved value only if `exp` is 0.

#### Load (`init.js:2–105`)

1. `version = 131`; read `sversion`; if missing treat 0.
2. If `version != sversion`: call `removeCookies()` (which **does not** remove `sprestige` or
   `sbone_stacks`), set `sversion = 131`, `location.reload()`. On a first visit this always
   triggers one wipe/reload; a reset also triggers an extra reload because `sversion` is removed.
3. After the version check, `$.cookie.json = true`; load all saved globals if `slvl` cookie
   exists, else use defaults in `init.js:50–77`. `talismans`/`talismansEnabled` are loaded
   separately (`init.js:79–91`); prestige/bone stacks (`init.js:93–105`).
4. `$(function(){ updateEq(); updateArmor(); updateTalismans(); ... })` runs at DOM ready
   (`main.js:7–60`); `update()` starts at 20 ms; the kill chains start synchronously at script
   load; the 1 s attack intervals start at script load.

Reload semantics and hazards:

- Progress is only as fresh as the last 10 s cookie write; closing/reloading before a save loses
  any changes since the last write.
- Reloading resets all live spells, merc timer anchors, and `lastRatTier`; T5's bone-stack
  increment happens at ready and may be lost if you reload again before the 10 s save (B6, B23).
- Reloading with saved skeleton/goblin/golem counts causes immediate deaths and, for golems, a
  possible gold wipe due to `NaN` (B8).
- No offline progress; all timers start at zero on load. Heal/attack/poison intervals start at
  load, not at purchase/cast.

#### Reset game (`resetGame()`, `cookie.js:119–126`; `embed.html:71–73`)

- Clicking the skull icon shows `confirm("你将会失去你的游戏进度! (除了声望)")`; on OK:
  `removeCookies(); location.reload()`.
- `removeCookies()` removes every saved cookie listed above **except** `sprestige` and
  `sbone_stacks` (`cookie.js:48–117`). It includes `sversion`, so the reload performs the
  version-mismatch wipe path again (which preserves the same two cookies) and reloads once more.
- Net result: level/exp/gold/HP/mana/equipment/inventory/cube/mercs/potions/allocations/
  talismans/craftingEnabled/talismansEnabled/inventorySize reset to defaults; **prestige and
  bone_stacks are retained**. Because `bone_stacks` affects the T1–T4 prestige formulas, later
  talismans can inherit accumulated stacks (B22).
- The reset does not wait for a save; any unsaved progress is irrelevant; if T5 had incremented
  bone_stacks/prestige but the 10 s save had not occurred, the retained values are the older
  saved ones.

#### Version mismatch

- If `sversion != 131`, everything except `sprestige`/`sbone_stacks` is removed; this is an
  automatic wipe for incompatibilities, not a normal reset. `sversion` cookie then set to 131.
- `sversion` is written without a path; `removeCookies` attempts both `{path:'/'}` and default
  path removals (the cookies were written with the default path), so removal works in browsers,
  though the double attempt is redundant.

### 6.6 Summary table of inventory actions

| Action | Source → destination | Capacity checked? | Notes |
|---|---|---|---|
| `.equip` equipment | inv → slot; old slot → inv | no (net count unchanged) | `updateArmor` + `updateEq`; sets `talismansEnabled` when full demonic set |
| `.equip` material/necklace | inv → cube | no (displaces `cube[0]` → inv) | same as `.put-into-box2` else-branch; no `updateArmor` in `.put-into-box2` path, but `.equip` path calls it |
| `.unequip` | slot → inv | yes | fails with `背包已满` |
| `.put-into-box` | slot → cube | no (displaces `cube[0]` → inv) | item is unequipped; `updateArmor` + `updateEq` |
| `.put-into-box2` | inv → cube | no (displaces `cube[0]` → inv) | `updateEq` only |
| `.box-take-out` | cube → inv | yes | blocks stacking materials as well |
| `.del` | inv → sold | n/a | one item/unit; prices by tier; materials 3,000 |
| `sellAll` | inv → sold (magic/rare only) | n/a | keeps legendary, demonic, materials, necklaces |
| `craft()` | cube consumed → output | yes (start; full → abort) | recipe order §3; output pushed without re-check |
| `#buySpace` | gold → +4 slots | strict `gold > cost` | cost = size⁴ |

---

## 7. UI layout, text and guide

### 7.1 Overall layout

`embed.html:30–172`; CSS in `style.css`. The game is a three-column float layout inside a
`#wrapper` of 900px width (`style.css:18–22`); the 17yy wrapper loads it in an iframe
`920×800` (`page.html:120`). Body: black background, gold bold Arial 10pt text
(`style.css:10–17`). `.box` default 200×200 with 10px padding (`style.css:26–31`).

**Left column — `.box.rat` (`embed.html:31–75`)**

- `#button`: 120×120 rat image button (`embed.html:32`; `style.css:224–230`), calls
  `clk('char')`. Border color updates to the current level color each tick.
- `#log`: 200px wide, 100px high, `overflow:hidden`, 10px Arial, auto-scrolls to bottom
  (`embed.html:33`; `style.css:84–92`; `main.js:1266–1270`). Timestamp is unpadded
  `H:M:S`; entries appended; unbounded; not saved.
- Character block (`embed.html:34–74`):
  - `等级: <span id="lvl">` with 6px border in the level color; `(<span id="exp"> 经验)`;
  - `#expBar` 100×4px bar in a 100×4px grey track (`style.css:35–51`); width is
    `(exp^0.32 - lvl)*100` px;
  - gold amount (`#gold`) + coin image; `升级点: #points`;
  - four attribute rows, each with a "+" icon (`#addDmg`, `#addDef`, `#addMagic`, `#addLuck`)
    and a stat icon/label: 攻击力 (`#dmg`), 护甲 (`#def`), 魔法 (`#magic`), 幸运值 (`#luck`);
    the `#dmg` value includes `(+ mercDPS/s)`;
  - `#reset-points` icon (title "重置属性 (100 000g)");
  - circular HP bar (`#hpBar`, 50px) with `#hpVal` (`floor(hp)%`) and `#fore` mask height
    `50 - floor(hp)/2`; circular mana bar (`#manaBar`) with `#manaVal` and mask
    `50 - round(mana)/2` (`style.css:232–274`; `main.js:729–733`);
  - `声望: #prestige`;
  - skull icon with `onclick="resetGame();"` (title 重置游戏).

**Middle column — `.box.inv` (`embed.html:76–163`, width 320, height 720)**

- `#spells` (hidden until a staff is equipped; `embed.html:77–101`): six 50×50 `.spell` boxes,
  order Freeze, Lightning, Enchant, Meteor, Poison, Wealth; each has `onclick`; timed spells
  contain `.timer` at bottom-right (`style.css:165–197`). Initial `disabled` + `.fade`.
- `#slots` (`embed.html:102–109`): five 60×90 `.slot` boxes in DOM order **weapon, armor,
  helmet, staff, gloves**; each slot shows the equipped item's icon/value plus "加入合成" and
  "卸下" icons, and takes the tier class for border color (`main.js:129–201`).
- `#crafting` (hidden until `craftingEnabled`; `embed.html:110–114`): right-aligned craft icon
  (`icon_84.png`, title 合成, `onclick="craft()"`) and a 224px `#cube` slot area within
  `#crafting` (80×80 cards; darkviolet border) (`style.css:156–164`).
- `#upgrades` (hidden until `talismansEnabled`; `embed.html:115–121`): five 50×50 `.upgrade`
  boxes (limegreen border) with id `upgrade1..upgrade5`; icons are the necklace images with
  English tooltips (`style.css:175–189`; `main.js:1316–1345`).
- Shop (`embed.html:122–161`):
  - `.shop` width 75%: four mercenary blocks `#skeleton`, `#goblin`, `#golem`, `#dragon`, each
    with a `<button>` (`#button2`, `#button11`, `#button22`, `#button33`) showing icon, count
    (`#merc*`) and next price (`#mercPrice*`); `.fade` when unaffordable; disabled when
    unaffordable;
  - second `.shop` row (height 65px): health potion button `#button3` showing `#potions` and
    red `P_Red02.png`; mana potion button `#button4` showing `#manapotions` and blue
    `P_Blue02.png`; disabled when count is 0; `.fade` on their `#divpotions`/`#divmanapotions`
    wrappers when count is 0 (`main.js:681–692, 776–792`).

**Right column — inventory box, inline `width:320px` (`embed.html:164–171`)**

- Top row:
  - left: chest icon `#buySpace` (`I_Chest01.png`), `onclick="buySpaceF()"`, dynamic tooltip
    showing cost;
  - middle: three checkboxes with colored square backgrounds and no text labels:
    `#check-blue` (blue), `#check-yellow` (yellow), `#check-orange` (orange), all
    `checked` by default (`embed.html:166–168`; `style.css:332–340`);
  - right: chest icon `#sell-all` (`I_Chest02.png`), `onclick="sellAll()"`, title
    "卖掉除传奇装之外的所有装备" (`embed.html:169`).
- `#inv` grid below: 290px wide, initial inline height 146px; 70×70 cards, 4 per row, grows
  with `inventorySize`; scrolls above 36 (`embed.html:170`; `style.css:68–78, 93–104`;
  `main.js:590–602`).

### 7.2 Styling and visual states

- Tier colors (`style.css:204–223`): magic `#68f`; rare `yellow`; legendary and material
  `darkorange`; demonic `darkviolet`; `.tier-unique` (necklace) `limegreen`. Cards use these for
  text and border color.
- Card sizes: `.item` 70×70, 1px gray border, dark background; `.slot` 60×90; `.spell` 50×50;
  `.upgrade` 50×50; `.fade` opacity 0.7 (`style.css:52–54, 93–104, 142–189`).
- Level/rat-button border color from the 99-color `colors` array (`embed.html:13`;
  `main.js:723–725`); OOB at lvl ≥ 990 (B25).
- Tooltip styling: Bootstrap tooltips; `.tooltip` inner background brown, right tooltips
  left-aligned/`pre-line`, width 200px (`style.css:312–326`); delegated `mouseenter`/`mouseleave`
  shows/hides tooltips with placement right (`main.js:875–884`); `#sell-all` specifically gets
  placement left (`main.js:864`). `[title]` elements get `data-html=true` (`main.js:580`).
- Buttons and `.increase` icons are 20px; merc/potion buttons transparent with brown border;
  rat button transparent with level-color border.
- `#lvl` is a rounded circle; `#points` white.
- The HTML initial values are placeholders and are overwritten at the first `update()` tick:
  level 1, exp 0, gold 0, points 0, dmg `1 (+0/s)`, def 0, magic 0, luck 0, prestige 0, merc
  counts 0, prices 10 / 1,000 / 10,000 / 1,000,000, potions 0, HP/MP 100%.

### 7.3 Tooltips and text inventory

- Static Chinese tooltips in `embed.html` for stats, reset, attack/def/magic/luck, health/mana,
  potions, sell-all, buy-space and mercenaries; dynamic JS tooltips:
  - mercenary tooltips are reset in `main.js:52–55` (same as HTML);
  - spell tooltips are reset every tick in `magic.js:58–169` (requirement only if magic too low;
    otherwise cost + description);
  - buy-space tooltip every tick (`main.js:584`);
  - talisman tooltips are English HTML strings (`main.js:1321–1337`).
- Inventory action icon titles: equipment in inventory: craft title `加入合成`, equip `装备`,
  sell `出售`; equipped items: craft `加入合成`, unequip `卸下`; materials in inventory: use
  `使用`, sell `Sell` (English); cube cards: take-out `取出` (`main.js:146–149, 470–477,
  490–494, 533–540`).
- There is no visible text label for the three checkboxes; users must infer from color and the
  guide.
- The Chinese localization is incomplete: talisman names/effects, some icon titles and
  `Sell` remain English; the guide itself apologizes that some icons cannot be localized
  (`page.html:200`). The game logs are Chinese except `Inventory full` in `craft()`.
- The spell bar is hidden without a staff; the guide says "有法杖（魔法力）之后，就能用魔法"
  (`page.html:201`), matching visibility, but not the hotkey loophole (§5.5, B16).

### 7.4 Operation hint (17yy page)

`page.html:152`:

> 操作，数字1-5键使用技能，Q键所有生命药膏，W键使用魔法药膏，点击宝箱图标可购买物品栏/出售物品。

Meaning: number keys 1–5 cast skills, Q uses health potions, W uses mana potions, click the
chest icons to buy inventory / sell items. Actual code: keys **1–6** (6 = Wealth); Q health
potion, W mana potion; left chest buys inventory space, right chest sells all sellable
equipment, and each item card has its own coin icon for single sale. The "1–5" hint is outdated
(B37).

### 7.5 Game guide (`page.html:190–221`)

Headings: 游戏介绍; 如何开始: "加载完成自动开始游戏。"; 游戏目标: "恰当操作，不断的升级挂机。" The
guide's game description and crafting section (verbatim, lines 200–217):

> **无尽的灭鼠大战中文版**：一款很有趣的挂机小游戏，这是17yy小编给大家带来的汉化版本(由于程序的问题，部分图标无法汉化，尽请谅解，艾萌少锐！)，喜欢挂机一下的朋友快乐体验吧！无尽的灭鼠大战中文版与其他挂机游戏不同是你被老鼠打会扣HP，使用技能也会扣MP，HP没了就会死掉，金币清零，所以前期在点击的时候千万要注意自己的血量。灭鼠过程中你购买的怪物有几率会被老鼠打死，所以要保持自身军队的数量，还可能会捡到各种装备，选择最好的进行配置，非常有趣的挂机游戏，喜欢的朋友千万不要错过了！
>
> 有法杖（魔法力）之后，就能用魔法，攻击性的魔法效果跟魔法力成正比。
>
> 幸运值达到100之后，会出来合成栏，就能合成装备。
>
> 装备分为 蓝、黄、橙、紫 蓝黄橙能打出来，紫装通过素材合成
>
> 合成必须要有： （1）碳coal+（2）材料+（3）蓝装
>
> 而且不同部位的装备对应材料不用，而且碳和材料爆率不高
>
> **装备合成提示**：
>
> 2个魔法手套+魔法杖+20个生命恢复药膏=20个魔法药水
>
> 煤(coal)+爪子+蓝剑=紫剑
>
> 煤+翅膀+蓝甲=紫甲
>
> 煤+眼睛+蓝盔=紫盔
>
> 煤+腿+蓝杖=紫杖
>
> 煤+羽毛+蓝手套=紫手套
>
> 魔法装备+稀有装备+水晶=传奇装备(档次低于紫装)
>
> 三个一样的素材(不是武器装备)+牺牲1条龙=煤
>
> 任意合成材料+水晶=随机材料
>
> 全身紫装后再次出现四个格子，配置各种挂件：
>
> 项链+2个水晶=护身符

English summary of the guide's claims:

- Idle game; being hit by rats costs HP, spells cost MP; when HP runs out you die and gold is
  cleared; early on watch your HP. Bought monsters can be killed by rats; keep army counts up.
  Equipment can be picked up and equipped for the best stats.
- After obtaining a staff (magic), you can use magic; offensive spell effects are proportional
  to magic.
- At luck 100 the crafting bar appears and equipment can be crafted.
- Equipment has blue/yellow/orange/purple tiers; blue, yellow and orange drop; purple is crafted
  from materials.
- Crafting requires (1) Coal + (2) a material + (3) blue equipment; different slots need
  different materials; Coal and materials are rare.
- Crafting hints: 2 magic gloves + magic staff + 20 health potions = 20 mana potions; Coal + claw
  + blue sword = purple sword; Coal + wing + blue armor = purple armor; Coal + eye + blue helmet
  = purple helmet; Coal + leg + blue staff = purple staff; Coal + feather + blue gloves = purple
  gloves; magic equipment + rare equipment + crystal = legendary equipment (lower grade than
  purple); three identical materials (not equipment) + sacrifice 1 dragon = Coal; any crafting
  material + crystal = random material.
- After a full purple/demonic set, four more slots appear to configure accessories: necklace +
  2 crystals = talisman.

Guide vs. code discrepancies are enumerated in §3.8, §5.5, §5.6 and §7.4; the most important
are: five talisman slots (not four), keys 1–6 (not 1–5), Coal excluded from dragon sacrifice,
rare-base demonic crafting with T4, the exact crystal-conversion rules, and the necklace order /
`talismansEnabled` gate. The guide's "合成必须要有 Coal+材料+蓝装" describes only R1 and omits
T4's rare substitution.

---

## 8. Original JS bugs, ambiguities and recommended faithful-vs-fixed choices

**Policy.** "Faithful" means reproduce the original runtime behavior (not necessarily author
intent). "Fixed" means a deliberate, documented deviation recommended for the recreation.
Default: **faithful** for formulas, drop rates, recipe order, item values, strict mana, death,
sell rules, latches and aggregate merc timers; **fixed** for destructive reload bugs, the T2
early-return bug, reload-farming prestige, inventory overflow, unvalidated purchases, the hidden
hotkey loophole, text-only errors and other items marked Fixed below. Where a row says "Fixed
(or faithful if exact parity is required)", prefer Fixed unless the project is being graded on
byte-exact original behavior.

| ID | Finding (source references) | Recommendation |
|---|---|---|
| B1 | **`dropNecklace` "empty item" bug that is not actually a bug.** `itype` starts as `""`; the guard is loose `if (itype != 0)` (`main.js:1365, 1392`). In JS `"" == 0` is true, so `"" != 0` is false; nothing is pushed when no stage matched. Only a matched necklace string passes. | **Faithful:** do not add an empty item. Implement an explicit non-empty / matched check. Do **not** switch to `itype !== 0` or a truthiness test that would insert `""`. |
| B2 | **Obfuscated truthy condition in T1/T2.** `&& [1][["0"][0]]` (`main.js:1288, 1291, 1320, 1324`) evaluates to `[1]["0"]` = `1` (truthy). T1/T2 tooltips and prestige branches are active. | **Faithful:** treat as unconditional; no need to reproduce the obfuscation. |
| B3 | **Unchecking blue aborts the whole attack.** When the item gate succeeds and the tier falls through to magic with `#check-blue` unchecked, the code sets `itier=tier-magic` then `return`s from `clk` (`main.js:343–347`). For T2 this cancels all remaining attacks, not just the item; potions/EXP/gold/material/necklace from the current attack remain. | **Fixed:** skip only the equipment item (and continue the attack loop); keep the "no magic items when blue is off" rule. Note the divergence if exact parity is desired. |
| B4 | **Non-integer `rnd` bounds.** `rnd(lvl/2,lvl)`, `rnd(lvl,lvl*1.5)`, `rnd(lvl*1.5,lvl*3)` (`main.js:354–418`) use the integer-range formula with fractional bounds, so results are skewed and can reach `ceil(b)` (e.g. lvl 1 rare can be 2; lvl 3 rare can be 5; lvl 1 magic can be 0; lvl 1 legendary can be 1). Weapon value 0 gives `dmg=0`. | **Faithful:** reproduce `floor(U*(b-a+1)+a)` exactly. Document zero/low values; do not round bounds to integers. |
| B5 | **T3's tooltip overstates its effect.** "Increases items' potential stat roll" but `checkT(3)` appears only in R1 (`crafting.js:18`): demonic base multiplier 4→5. Dropped, legendary and other values are unaffected. | **Faithful mechanics** (4 or 5 multiplier); fix the tooltip to describe demonic crafting only. |
| B6 | **Prestige reload stacking (T5).** `bone_stacks += 1` runs inside `updateTalismans()`, which is called at page ready and after a successful talisman craft (`main.js:1336–1340`; `crafting.js:145`). With T5, every reload increments the stack; cookie saves only every 10 s, and `updatePrestige()` uses `315 + bone_stacks*634` (`main.js:1274–1314`). Reload-farming for prestige. | **Fixed (recommended):** increment `bone_stacks` only when T5 is crafted (or at an explicit prestige reset), never on page load; preserve `bone_stacks` across resets; keep `315 + bone_stacks*634` and the max-with-floor. If exact parity is required, keep the original and document/warn about reload farming. |
| B7 | **T5 / T1–T4 prestige formula.** T1=11, T2=34, T3=104, T4=315, T5=315, each `+ bone_stacks*634` (`main.js:1288–1302`). T5 gets its "+634" from the increment to `bone_stacks=1` when crafted (949). T1–T4 also include `bone_stacks*634` if `bone_stacks` is retained. | **Faithful:** keep the formula and the bone term (given the B6 choice, T5 still yields 949 on craft). Do not "correct" T5 to `+634` on top of the formula. |
| B8 | **Reload kills saved mercenaries; reload with golems can wipe gold.** Merc timer anchors are 0 on load (`init.js:121–123`), the kill chains start at load; with saved counts, the first callback sees `now - 0 > deadline` and kills one of each type (`main.js:1198–1257`). For golem, `mercPrice2` is undefined before the first `update()` tick, so refund = `NaN`, and `if (isNaN(gold)) gold = 0` zeroes gold (`main.js:713–716, 1245, 867–869`). Pre-DOM logs can be lost. | **Fixed:** initialise anchors to "now" for saved counts so nothing dies at load; ensure refund price is initialised/valid; never write `NaN` gold. Do not reproduce the gold wipe. |
| B9 | **T1 goblin/golem timer quirk.** Skeleton uses `skeletonCounter` as both deadline and interval (both ×10 with T1). Goblin/golem deadlines are hardcoded `30000+def*60` and `180000`; T1 only multiplies the **check interval** (30→300 s, 180→1,800 s) (`main.js:1203–1214, 1223–1234, 1243–1255`). One death per callback; aggregate group lifetime ≈10×, single-unit ≈4×; T1 acquired mid-chain affects only subsequent schedules; freeze skips callbacks. | **Faithful (recommended):** use one aggregate timer per type with first-purchase/load anchors and the interval-only T1 rule; apply `def*60` to goblin only; keep freeze skipping kills without pausing elapsed time. If you instead use per-unit lifetimes, apply ×10 to both deadline and cadence and document the divergence. |
| B10 | **Reset points strict `>` and charges with nothing allocated.** `if (gold > 100000)` (`main.js:40–50`): exactly 100,000 gold cannot respec; the 100,000 is charged even when all four pools are 0. No confirmation/log. | **Fixed:** use `>= 100000` (matching the advertised cost) and require at least one allocated point; log/return points. Alternatively faithful with docs. |
| B11 | **Buy-space strict `>`.** `if (gold > inventoryCost)` (`main.js:111`): exactly `inventorySize^4` gold cannot buy. Cost is `size^4`, no feedback if unaffordable, no immediate recompute; `inventoryCost` is undefined before the first tick. | **Fixed:** accept `gold >= cost` (or explicitly document strict), give feedback on failure, initialise cost on load. Cost sequence and +4 slots are faithful. |
| B12 | **Demonic craft consumes equipment (intended) and base-selection ambiguity.** R1 consumes the entire cube (base equipment + Coal + material, plus extras if any); output value uses the **last** cube item matching the recipe type, regardless of tier (`crafting.js:8–28`). T4 allows rare; T3 gives ×5. | **Faithful:** consume the cube/equipment; T4 rare eligibility; T3 multiplier. Enforce the 3-slot cube and, if abnormal cubes are possible, make base selection explicit (original = last matching in cube order). |
| B13 | **Cube add when full.** `.put-into-box`, `.put-into-box2` and material `.equip` evict `cube[0]` into `inv` with **no capacity check** (`main.js:910–940, 941–968, 1072–1083`); inventory can exceed `inventorySize`. Displacement only triggers on `cube.length == 3`. | **Fixed:** reject the add or check capacity before returning the evicted item; cap the cube at 3; never allow inventory overflow. |
| B14 | **Inventory-full craft.** `craft()` aborts **all** recipes when `inv.length - numMaterialStacks >= inventorySize` (`crafting.js:3–6`), logging the English `Inventory full`; this also blocks no-inventory-output recipes (enchant, dragon, conversion, talisman). Cube items are already out of inventory at this point, so the block mainly matters when the inventory is still full of other items (e.g. cube filled from equipped gear). `.box-take-out` similarly refuses stackable materials at full capacity (`main.js:887–908`). | **Fixed (recommended):** check capacity only when a recipe outputs to inventory, using the same `can_add` logic as drops; allow no-output recipes when cube ingredients are valid; allow taking a material out onto an existing stack; unify the message to Chinese. If exact parity: faithful (including English log). |
| B15 | **Sell-all / material & necklace sales.** `sellAll` keeps legendary, demonic and material (including necklaces); sells magic/rare (`main.js:72–106`). Tooltip says "except legendary" only; legendary sale code is commented out (`main.js:89–91`). Single `.del` sells material/necklace for 3,000, one unit; legendary ×3000, demonic ×9000 (`main.js:1011–1036`). | **Faithful rules** (keep legendary/demonic/materials in sell-all; single-sell material/necklace 3,000). Fix the tooltip and document necklace/material sales. |
| B16 | **Hidden spells can be cast via hotkeys without a staff.** `#spells` is hidden unless a staff is equipped (`main.js:161–166`), but document `keyup` calls the cast functions directly; they check only `magic`, `mana`, `live` (`magic.js:184–312`). With enough `magicpoints` (no staff), a hidden spell can be cast. | **Fixed (recommended):** require a staff for all casts/hotkeys, matching the guide's "有法杖之后，就能用魔法"; or keep original as a documented quirk. |
| B17 | **Text-only errors.** Wealth log says "你的攻击伤害在 10 秒内增加三倍" (`magic.js:278`) but the effect doubles luck for drop rates (`#luck` shows `luck*2`; tooltip "双倍幸运值"). Lightning tooltip says items are destroyed; actual behavior is no potion/item drops but gold **is** gained (`main.js:258–260`; `magic.js:126`). | **Fixed text:** correct the Wealth log and Lightning description; keep the effects faithful (Wealth = luckFactor/display doubled; Lightning = gold but no drops; Meteor = no gold/drops). |
| B18 | **Sticky unlock latches and raw-luck gates.** `craftingEnabled` and `talismansEnabled` are only set true (`main.js:169–199, 608–629`); unequipping demonic gear or resetting luck points leaves the UI unlocked/cookie-true. Necklace/material drops still require current raw `luck > 99` (`main.js:283`), so UI can stay while drops stop. | **Faithful:** keep latched unlocks and the raw-luck gate; document. Optionally recompute `talismansEnabled` from equipped gear each tick if "full set required" should be strict. |
| B19 | **Merc purchases use stale price and have no gold validation.** Buttons are gated by last-tick prices (`main.js:655–679, 713–716`); `buyMerc*` blindly does `gold -= mercPrice; count += 1` (`main.js:1098–1135`). A 20 ms window can buy at an outdated price and make gold negative (clamped to 0); buying does not reset a non-zero timer. | **Fixed:** compute price at click and require `gold >= price`; keep the price formula and timer-anchor behavior. |
| B20 | **Golem refund basis.** `gold += floor(mercPrice2/2)` (`main.js:1239–1247`) uses the last-tick next-golem price for the pre-death count, not cumulative spend or the last purchase price: n=1 → 5,000; n=2 → 5,003; n=10 → 5,158; n=100 → 55,000. | **Faithful:** reproduce the formula; document examples. |
| B21 | **R4 crystal conversion precedence and necklace consumption.** R4 matches exactly 1 Crystal + at least one non-crystal `material`; it runs **after** dragon sacrifice and **before** legendary/talisman (`crafting.js:45–103`). A necklace is `tier='material'`, so `[Crystal, necklace]` consumes the necklace and yields a uniform base material; `[Crystal, baseX]` yields uniform over the other five; outputs never Crystal. 3 Crystals + dragon → Coal; 3 Crystals without dragon → nothing; 2 Crystals + non-crystal material → nothing. | **Faithful:** keep exact order and conversion rules; add warnings/tests. Do not protect necklaces from conversion unless intentionally fixing (would be a gameplay change). |
| B22 | **Reset/version retains prestige and `bone_stacks`.** `removeCookies()` omits `sprestige` and `sbone_stacks` (`cookie.js:48–117`); reset confirm says "except prestige" (`cookie.js:120`); version mismatch also retains both (`init.js:2–12`). Because `sversion` is removed, reset triggers a second reload via the version wipe. | **Faithful:** retain both cookies across reset and version wipe; document that `bone_stacks` is also retained and can feed T1–T4 formulas. |
| B23 | **Save cadence and unsaved state.** Cookies are written every 10 s (`cookie.js:1–43`); live spells, merc timer anchors, `lastRatTier`, checkbox states, log, prices and derived stats are not saved. Closing/reloading before a save loses progress; T5 increments and prestige may be lost if reloaded before the save. | **Faithful** (optionally also save on close for UX); document. Do not add offline progress. |
| B24 | **Death is a soft state.** `hp < 1` → gold=0, hp=1, rat button disabled, log; re-enabled only when `hp > 1` (`main.js:639–650`). Level, EXP, items, mercs, mana, talismans, prestige are kept; mercs/poison keep earning and dropping; Q health potion revives (1→11); `hp == 1` is not death; only clicks cause HP loss. | **Faithful:** keep this core behavior; do not make death a full reset or block other systems. |
| B25 | **Level color index out of range.** `colors[floor(lvl/10)]` with 99 colors (`main.js:723–725`; `embed.html:13`); lvl ≥990 indexes past the end → invalid CSS border color. | **Fixed cosmetic:** clamp/modulo or fallback color; no gameplay impact. |
| B26 | **T2 resolves all 10 attacks after HP drops below 1.** The loop has no death check (`main.js:205–237`); death is handled in the next `update()`. EXP/items from the whole click are kept; gold earned is zeroed. | **Faithful:** resolve the complete click against current stats, then run death; document. Or stop the loop at hp<1 if fixing (divergence). |
| B27 | **Strict mana `>` and no regeneration.** All gates use `mana > cost`, not `>=`; `mana == cost` is uncastable; successful casts leave at least 1 mana; mana regen is commented out (`main.js:566–568`); only mana potions (+10, cap 100) restore it. | **Faithful** (explicitly called out in the task); document the equality edge and no-regen rule. |
| B28 | **Auto-heal can overshoot 100.** `heal()` does +1 when `hp < 100` without clamping (`main.js:562–571`); 99.6 → 100.6, displayed 100%; the next attack or potion clamps. | **Faithful** or clamp at 100 (negligible); keep HP floating internally for the damage formula/display floor. |
| B29 | **Duplicate obfuscated talisman loop.** `crafting.js:149` repeats the R6 loop with hex-obfuscated strings. After a success `cube=[]`, so it is dead code; harmless. | **Faithful/ignore:** implement one talisman loop; do not copy the duplicate. |
| B30 | **Checkbox state is not persisted; orange gates materials.** Defaults all checked (`embed.html:166–168`); `#check-orange` gates both legendary and materials (`main.js:285, 337`); necklaces ignore all checkboxes; blue unchecked enables the B3 abort. | **Faithful:** default all checked; optionally persist states as a UX fix. Document that "orange off" also turns off materials. |
| B31 | **Same-millisecond hash collisions.** `hash = type.val.timestamp` (`main.js:119–125`); two identical items created in one ms share a DOM id, and `.del`/`.equip` hash scans can sell/equip both. | **Fixed:** use a unique monotonic ID internally while keeping type/val for game logic; do not use timestamps as identity. |
| B32 | **Undefined cost variables before the first tick.** `inventoryCost` and `mercPrice*` are undefined until the first 20 ms `update()` (`init.js:114–117, 132`; `main.js:582, 713–716`); early clicks/initial golem death hit undefined values. | **Fixed:** initialise these on load; combined with B8/B11. |
| B33 | **20 ms UI/stat lag.** `update()` prints dmg/def/magic/luck before recomputing them; `points`, crafting checks and spell buttons use values from the previous tick; kill/price checks use previous prices. | **Fixed (clean event ordering)** or faithful if using a 20 ms tick; ensure combat uses live derived stats, not the displayed lagged values, in the recreation. |
| B34 | **`craft()` does not check `craftingEnabled`/luck.** The UI hides the icon unless `craftingEnabled`; the function itself only checks inventory capacity and recipes (`crafting.js:1–6`). | **Fixed:** gate craft calls on `craftingEnabled` in the backend/UI; keep the UI hide behavior. |
| B35 | **Material stack DOM selector bug for names with spaces.** `$("#inv .material[title="+item.type+"] .mat-stacks")` (`main.js:510`) breaks for "Ruby necklace"; unique necklaces do not stack, so it is cosmetic. | **Fixed UI:** address by data attribute; no game-logic change. |
| B36 | **Freeze skips death callbacks but does not pause elapsed time.** Kill conditions include `!freezeLive`; the callback chain continues and reschedules; elapsed time keeps running; after freeze the next callback kills one (no catch-up for skipped callbacks). With long T1 intervals a 10 s freeze can postpone death by nearly an interval. | **Faithful:** keep the skip-only behavior; document. (If you want a true pause, track frozen duration and shift deadlines — a divergence.) |
| B37 | **Operation hint / guide mismatches.** Hint says keys 1–5, omits Wealth on 6 (`page.html:152`); guide says "四个格子" for talismans while code has five (`page.html:216`; `embed.html:115–121`); guide's "Coal+material+blue" is only R1; "三个一样素材" omits Coal exclusion; "任意材料+水晶" omits exactly-1-Crystal and necklace conversion. | **Fixed text/help:** update the in-app help and guide; follow the code for mechanics (and the §3.8/§7.5 details). |
| B38 | **Level-update timing.** `lvl` is recomputed only inside `update()` (`main.js:718–720`, every 20 ms). A T2 click's 10 attacks and all its item rolls use the level from the last tick; EXP can cross several thresholds at once; `points`, item values and `expBar` reflect the new level at the next tick. `lvl` is never updated inside `clk`. | **Faithful:** resolve the whole click against the current `lvl` and current stats, then recompute level/points; do not recalculate level/drop values between attacks in a T2 click. Add boundary tests (e.g. reaching a level mid-click). |
| B39 | **Rat-tier announcement only.** A log fires at lvl multiples of 10 when `round(exp^0.32)==lvl` (`main.js:633–637`); there is no rat-tier stat multiplier (only continuous `lvl/2000` damage); `lastRatTier` is not saved and can re-fire after reload. | **Faithful flavor:** keep the log; do not invent rat-tier HP/damage scaling. |
| B40 | **RNG draws for disabled checkboxes/stages are still consumed.** `rnd(...)==... && checked` evaluates the random first (`main.js:337, 340`); all five necklace stage rolls run (`main.js:1369–1389`). This only changes RNG-stream alignment, not outcome probabilities. | **Faithful outcomes:** no need to reproduce exact draws; if deterministic seeded tests are added, define an explicit roll order in the spec/implementation. |
| B41 | **No feedback for several actions.** Insufficient-gold buys are silently ignored; reset-points, merc buys, sell-all and respec have no log/confirmation; the reset-game confirm is the only confirmation. | **Faithful rules**; optional UX improvement (messages/disable states) without changing outcomes. |
| B42 | **Reload with hp=1 leaves the rat button enabled.** HTML button has no `disabled` (`embed.html:32`); `update()` only disables when `hp < 1` and enables when `hp > 1` (`main.js:639–650`), so a saved hp=1 state is not disabled at load. | **Fixed edge:** treat `hp <= 1` as dead for button state or persist a dead/disabled flag; otherwise faithful. |

### 8.1 Things that look like bugs but are not (verified)

- `"" != 0` in `dropNecklace` does **not** insert an empty item (B1).
- `[1][["0"][0]]` is truthy, so T1/T2 work (B2).
- T5's `315 + bone_stacks*634` is consistent with its "+634" tooltip because `updateTalismans()`
  increments `bone_stacks` on craft (B7); the problem is the extra increments on reload (B6).
- `lightning` granting gold is real and intentional-looking in code; only its tooltip is wrong
  (B17). The guide's "destroy items" refers to drops, not to the gold.
- `sellAll`'s exclusion of legendary/demonic/materials is deliberate in code (the legendary sale
  branch is commented out); only the tooltip is stale (B15).
- `talismansEnabled` / `craftingEnabled` being sticky is the code's design; material drops still
  re-check raw luck (B18).
- `hp < 1` vs `hp > 1` leaves hp exactly 1 in limbo; normally unreachable for long because heal
  +1 or potion +10 moves it, but reload makes it visible (B42).

---

## Appendix A — Log and message inventory

`log(text)` prefixes unpadded `H:M:S` and appends `<br>`; `#log` is not capped or saved
(`main.js:1266–1270`). Messages (refs in parentheses):

| Event | Text |
|---|---|
| Health potion drop | `你拾取了一个治疗药水.` (`main.js:268`) |
| Mana potion drop | `你拾取一个魔法药水.` (`main.js:272`) |
| Inventory full | `背包已满` (`main.js:317, 425, 893, 976, 1395`) |
| Material drop | `你拾取了一种材料!` (`main.js:322`) |
| Equipment drop | `你拾取了一件物品!` (`main.js:430`) |
| Necklace drop | `你拾取了一条古老的项链!` (`main.js:1400`) |
| Craft with full inventory | `Inventory full` (English; `crafting.js:5`) |
| Demonic craft | `你合成了一个恶魔物品!` (`crafting.js:23`) |
| Enchantment recipe | `你制造出了魔法药水!` (`crafting.js:38`) |
| Dragon sacrifice | `你牺牲了一条龙换取了煤!` (`crafting.js:57`) |
| Crystal conversion | `你转化出了一种材料!` (`crafting.js:99`) |
| Legendary craft | `你变换出了一件物品!` (`crafting.js:125`) |
| Talisman craft | `你制造出了马尔文亨宁的一个古老护身符!` (`crafting.js:142`) |
| Death | `你已经被击倒了` (`main.js:649`) |
| Rat tier announcement | `老鼠变得更加强大了!` (`main.js:634`) |
| Skeleton death | `一个骷髅已散架.` (`main.js:1205`) |
| Goblin death | `一个地精死亡.` (`main.js:1225`) |
| Golem death | `一个石像人死亡. 你回收到它 50%的金钱` (`main.js:1246`) |
| Freeze cast | `老鼠将被冰冻 10 秒.` (`magic.js:196`) |
| Enchant cast | `你的攻击力在 20 秒内增加三倍.` (`magic.js:210`) |
| Meteor cast | `你使用流星击杀了 {magic*181} 老鼠.` (`magic.js:225`) |
| Lightning cast | `你利用闪电击杀了 {magic*21} 老鼠.` (`magic.js:240`) |
| Poison cast | `老鼠已中毒并且受到 {magic*7} 伤害在 60 秒内.` (`magic.js:255`) |
| Wealth cast | `你的攻击伤害在 10 秒内增加三倍.` (`magic.js:278`; **wrong**, see B17) |
| Reset confirm | `你将会失去你的游戏进度! (除了声望)` (`cookie.js:120`) |

No logs exist for buying mercenaries/space, selling, equipping, point allocation/respec,
crafting failure (other than full), or level-up (other than the 10-level rat message).

## Appendix B — Highest-risk implementation checklist

1. **Attack events, not damage:** per-event potion/item/material/necklace rolls; T2 = 10 events
   per click; merc types = 1 event/s each regardless of count; poison = 1 event/s; no drops from
   lightning/meteor.
2. **Click math:** per attack `HP -= 1 - def/(def+100) + lvl/2000`; `exp += D + 1 + 10p`;
   `gold += round(U1*D)+round(U2*1)`, `D = dmg*(enchant?3:1)`. Enchant does not affect mercs or
   HP loss.
3. **Strict mana:** `mana > cost`; cost = `floor(base*900/(900+floor(magic/10)))`; no regen;
   potions +10; post-cast mana ≥1.
4. **Drop formula:** `q = 1500/(1500+Le)`, `Le = 2*luck` with Wealth; `A=ceil(100q)`;
   `B=ceil(150q)`; legend `1/B`; rare `(1-1/B)/15`; material `1/A²` (raw luck>99, orange);
   necklace stage `(1/A)*(1/2)*(1/D)`; blue-unchecked no-item/abort behavior (B3).
5. **Checkbox gating:** orange = legendary + material; yellow = rare; blue = magic fallback;
   necklace independent; potions independent; raw-luck gate not doubled by Wealth.
6. **`rnd` and values:** exact `floor(U*(b-a+1)+a)`; non-integer bounds; helmet `/2`;
   T3 only demonic; dropped/legendary values ignore T3/T4.
7. **Recipes in order:** R1 demonic (Armor, Weapon, Helmet, Staff, Gloves) → R2 enchant →
   R3 dragon → R4 crystal → R5 legendary (Weapon, Armor, Helmet, Gloves, Staff) → R6 talisman
   (0→4). Whole cube consumed; R4 consumes necklaces; 3 Crystals + dragon → Coal; 2 Crystals +
   non-crystal material → nothing.
8. **Craft inventory check:** original aborts all recipes when full (B14); recommended fixed.
9. **Talismans:** necklaces Ruby→Silver→Diamond→Sapphire→Bone; 2 Crystals + current necklace;
   strict order; `talismansEnabled` latched by full demonic; T1–T5 effects per §3.4; T3
   multiplier; T4 rare; T5 bone stacks/prestige.
10. **Prestige:** max-with-saved-floor; T5 stack semantics; reset/version retention; +10*prestige
    EXP per attack event; reload-farming decision B6.
11. **Mercs:** prices `base+round(n^p)` with n pre-purchase; 1/s aggregate attack; one death per
    callback; anchors at first purchase/load; goblin `def*60`; golem refund = half of
    next-golem price; dragon immortal; reload bugs B8; T1 interval quirk B9.
12. **Inventory:** effective slots = non-materials + distinct material types (necklaces count);
    material stack single-sell 3,000; capacity checks; cube displacement overflow B13.
13. **Selling:** magic ×10, rare ×200, legendary ×3000, demonic ×9000, material/necklace 3000;
    sell-all keeps legendary/demonic/materials; single sell one unit.
14. **Buy space / respec:** cost `size^4`, +4; strict `>` originally (recommended >=); respec
    100,000 gold; recommended `>=` and require allocated > 0 (B10/B11).
15. **Death:** hp=1, gold=0, button disabled until hp>1; no other loss; mercs continue; Q can
    revive; reload hp=1 edge B42.
16. **Level timing:** recompute level only after the click/event batch; pre-click level for all
    T2 item rolls; points/expBar next tick (B38).
17. **Persistence:** 10 s cadence; saved vs unsaved list in §6.5; live spells/timers/checkboxes
    not saved; reset/version retain prestige+bone_stacks.
18. **UI text:** Chinese logs except `Inventory full` and `Sell`; English talisman tooltips;
    Wealth log error; Lightning/Meteor behavior text; guide/hint mismatches B37.
19. **IDs:** unique item IDs, not timestamps (B31).
20. **Selection sanity tests:** level thresholds; HP loss/death/freeze/T2; drop rate table
    (§2.7); R1–R6 precedence (incl. R4 necklace, 3 Crystals + dragon, 2 Crystals + material);
    T1–T5; prestige 949/1583; merc prices/refunds/deaths; strict mana; sell prices; capacity.

---

*End of spec.*
