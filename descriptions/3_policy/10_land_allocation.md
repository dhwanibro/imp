# Land allocation (policy dashboard)

The optimiser: how the district's land could be split across crops to raise income **without using more irrigation water than today**.

---

## 1. What you see

**Six sliders** (changing one re-runs the optimiser when you let go):

| Slider | Range | Default | Meaning |
|---|---|---|---|
| Max gain per crop | 0–30% | 10% | the most land any crop can gain, as a share of total land |
| Max drop per crop | 0–100% | 50% | the most a crop can lose, as a share of its own current area |
| Irrigation water vs today | −30% to +100% | 0% | how much more (or less) irrigation water the plan may use than today's crops |
| Min pulses share | 0–40% | 0% | pulses (gram, tur, moong, urad) must cover at least this share of total land |
| Weight on bad year | 0–100% | 30% | how much the bad-year income counts against the average (risk aversion) |
| Usable fallow | 0–100% | 50% | (pilot districts only) share of fallow land that can be brought into use |

**Three summary tiles:**

- **Income change**: ₹ crore per season, on the crops the optimiser can move (before → after).
- **Irrigation water**: million m³ (before → after). If the water cap could not be met even with the smallest allowed areas, it is relaxed and the tile says so.
- **Land**: hectares used, of the total available (including usable fallow), and hectares left idle.

**A one-line diagnosis**: which constraint is binding and what relaxing it is worth ("Water is the binding constraint: each extra 1,000 m³ would add about ₹X"), plus where today's land figures come from.

**A table**, one row per crop:

| Column | Meaning |
|---|---|
| Today | current hectares (dataset, or satellite map in Mandya) |
| Optimal | hectares in the optimised plan |
| Change | blue bar = gain, red bar = loss |
| Income /ha (bad yr) | expected and bad-year net income per hectare at MSP |
| Irrigation | FAO-56 irrigation the crop needs (mm per season) |
| Sow | the sowing month used |
| Note | "at max gain" / "at max drop" when a limit stops it |

Below them: **held** crops (kept at today's area, with the reason) and, in Mandya, **not modelled** land (sugarcane, coconut) with its irrigation demand.

---

## 2. The question it answers

The tiers say *which* crops suit the district. A department also needs *how much*: if moong earns more per drop of water than paddy, how far should land shift, given that farmers change gradually, water is limited and flooding the market with one crop crashes its price? This is the proposal's applied-mathematics step ("linear programming to calculate the feasible shift in land allocation to a new crop without disturbing market dynamics").

---

## 3. The model

A **linear programme** chooses hectares x for each crop c:

```
maximise    Σ  v_c · x_c

subject to  Σ  x_c                    ≤  free land
            Σ  irr_c · x_c            ≤  (1 + water change) × today's irrigation use  −  held crops' use
            (1 − max drop) · today_c  ≤  x_c  ≤  today_c + max gain × total land
            Σ  x_c over pulses        ≥  pulse minimum × total land
```

Solved exactly with the HiGHS solver (via SciPy).

### Where each number comes from

| Symbol | Source |
|---|---|
| v_c (value per ha) | `(1 − risk) × expected income + risk × bad-year income`, from the `income` scorer, for the crop's **best sowing month**: the highest risk-adjusted income among its options that pass in at least the feasibility threshold of futures |
| irr_c (mm) | FAO-56 irrigation that crop needs in that sowing month, averaged over futures |
| today_c (ha) | the district dataset's latest year, for the season of the first forecast month (Oct–Feb → Rabi, May–Sep → Kharif, Mar–Apr → Summer); in Mandya, the satellite crop map |
| total land | today's area of the modelled crops + usable fallow (Mandya) |
| free land | total land − held crops |
| today's irrigation use | Σ irr_c × today_c, over all modelled crops including held ones |

### Held crops

A crop stays at today's area if it has **no MSP** (no income can be computed), **no yield record**, or **no sowing month feasible** in enough futures this season. Its land and water still count, so the plan cannot quietly take them.

---

## 4. Why each constraint

| Constraint | Why it is there |
|---|---|
| **Land** | You cannot plant more than you have. |
| **Water ≤ today** (default) | The goal is *more income per drop*, not more drops. In groundwater-stressed districts (NITI Aayog's Composite Water Management Index) recommending more irrigation is the problem, not the answer. Move the slider to ask "what if 20% more water came from a new canal or micro-irrigation savings?" |
| **Max gain per crop** | Stands in for the proposal's **price ceiling**: if too much land moves into one crop, its mandi price falls and the income gain disappears. Without mandi arrivals and price data to estimate that fall, a cap on expansion is the honest substitute. |
| **Max drop per crop** | Farmers do not abandon a crop overnight; seed, equipment, habit and markets change gradually. |
| **Min pulses share** | A lever for the proposal's nutrition and import-substitution argument (India's Global Hunger Index rank; pulse imports). |
| **Weight on bad year** | Planners and farmers are risk-averse. A crop that earns well on average but loses heavily in a bad year should count for less than its average suggests. |
| **Usable fallow** | Fallow land is a reserve, but not all of it can be cropped (soil, access, ownership). |

---

## 5. A worked example (illustrative numbers)

A district has 600 ha of a thirsty crop A and 400 ha of a thrifty crop B, plus 200 ha of usable fallow. Total land 1,200 ha. Max gain 10% (120 ha), max drop 50%, water no more than today, risk weight 0.

| | Income /ha | Irrigation /ha | Today |
|---|---|---|---|
| Crop A | ₹10,000 | 800 mm | 600 ha |
| Crop B | ₹8,000 | 150 mm | 400 ha |

Today's water: 600 × 800 + 400 × 150 = 540,000 ha·mm = **5.4 million m³**. Today's income: **₹92 lakh**.

The optimiser's answer:

| | Today | Optimal | Change |
|---|---|---|---|
| Crop A | 600 ha | 577.5 ha | −22.5 |
| Crop B | 400 ha | 520 ha | +120 (at max gain) |

- Income rises to **₹99.35 lakh** (+₹7.35 lakh) with **exactly the same water**.
- Land used: 1,097.5 of 1,200 ha; **102.5 ha stay idle**, because there is no water left to crop them.
- Binding constraint: **water**. Its shadow price is ₹12.5 per ha·mm, i.e. **₹1,250 per extra 1,000 m³**.

Why: A earns ₹10,000 / 800 mm = ₹12.5 per ha·mm of irrigation, B earns ₹8,000 / 150 mm = ₹53 per ha·mm. Per drop, B is four times better, so the optimiser expands B as far as the max-gain cap allows and trims A just enough to free the water B needs. A per-hectare comparison (A earns more) would have pointed the wrong way.

---

## 6. Reading the shadow prices

The solver reports how much the objective would rise if a binding constraint were relaxed by one unit:

- **Land**: ₹ per extra hectare. If land binds, there is more profitable cropping than land to put it on.
- **Water**: ₹ per extra 1,000 m³ of irrigation water. If water binds, water is what holds the district back, and the shadow price is a ceiling on what a water-saving investment (drip, sprinkler, canal lining under PMKSY) is worth per 1,000 m³ saved.
- If **neither** binds, the per-crop limits (max gain, max drop) are what stop further change; the message says so.

---

## 7. What the numbers mean, and do not mean

- **"Income" here is risk-adjusted**: (1 − risk) × expected + risk × bad-year income, summed over the crops the optimiser can move. With the default 30% weight it is a little below expected income.
- Income is **at MSP after full cost (C2)**, using district normal yields and FAO-56 water stress. Market prices and actual procurement differ.
- The change is for **one season**.
- **Held** crops and **not modelled** land (sugarcane, coconut) are excluded from the income total.

---

## 8. Typical patterns and what they tell you

| Pattern | Meaning |
|---|---|
| Thrifty crops hit "at max gain", water binding | Water efficiency is the district's lever; raising max gain only helps if the price can absorb it. |
| Fallow left idle with water binding | Fallow is a **water** problem, not a land problem. Bringing it into use needs new water or water freed from thirsty crops. |
| Nothing moves | Today's mix is already the best under these limits, or the main crops are held (no MSP / infeasible). Check the held rows. |
| "water cap could not be met and was relaxed" | Even the smallest allowed areas of today's crops need more water than today's total (usually because a held crop's need was re-estimated). Treat the water figures with care. |
| Big income change from tiny areas | Check "before": it covers only the movable crops. |

In the Mandya demo, water binds and much of the usable fallow stays idle: with no more water than today, the fallow cannot be cropped profitably. The sugarcane finding (10% of its water could irrigate tens of thousands of hectares of a short pulse) is the policy counterpart.

---

## 9. Limits

- **Linear**: prices do not fall as supply rises; the max-gain cap stands in until mandi arrivals data is added (Agmarknet).
- **One season** at a time; no rotations across seasons.
- **MSP prices**, CACP all-India C2 costs, dataset yields (assumed tonnes and hectares).
- **Today's land** for ordinary districts is the dataset's latest year, which may be several years old.
- Only crops with an MSP can be optimised; rabi crops need rabi rows in the MSP sheet.
- Requires the `income` scorer; with any other scorer the panel explains this instead.

---

## 10. Code

`krishi/allocate.py` (`AllocParams`, `allocate()`, `current_land_from_data()`); called from `server/app.py` → `_allocation()`; rendered by `server/static/policy.html` → `renderAlloc()`. Tested in `tests/test_smoke.py` → `test_income_scorer_and_allocator` (respects land and water limits; never worse than today's mix).
