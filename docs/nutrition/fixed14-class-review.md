# Fixed 14-class nutrition mapping

Status: **USDA source rows verified; one owner-authorized preparation default per assisted model class; local runtime database seeded.**

The approved YOLO26s assisted profile maps the listed original class IDs to the 14 MyFoodRepo food IDs. Every selected class has an exact USDA SR Legacy FoodData Central record, per-100-g nutrients, source ID, and a visible preparation default. A default describes the lookup row; it does not mean the model recognized preparation. The detector still requires user confirmation and correction. If the default does not describe the visible food, leave the event unresolved or correct it before saving.

The source archive is the USDA FoodData Central SR Legacy CSV, April 2018. Its SHA-256 is `b80817294b8850530aaedf2e515c02593b1824f763a0ff356e5c2081643e6fd0` (6,074,592 bytes). The curated fixed-14 package is `backend/nutrition/data/fixed14_usda_2018_04.json`, SHA-256 `972e67b8230f8b9db7d48b883ad96418ef9daa284f9b5f6ad1be7b418b968bc7`. The archive is retained in ignored local output at `outputs/nutrition-source/FoodData_Central_sr_legacy_food_csv_2018-04.zip`; it is not committed. Nutrients were extracted from the source CSV, not copied from rounded display values.

| Model ID | Class | FDC ID and source description | Preparation default shown for review | kcal | Protein g | Carbs g | Fat g |
|---:|---|---|---|---:|---:|---:|---:|
| 1 | apple | [171688](https://fdc.nal.usda.gov/food-details/171688/nutrients) — Apples, raw, with skin | Raw apple with skin; exclude the core and seeds if not eaten | 52 | 0.26 | 13.81 | 0.17 |
| 5 | banana | [173944](https://fdc.nal.usda.gov/food-details/173944/nutrients) — Bananas, raw | Raw, peeled edible portion | 89 | 1.09 | 22.84 | 0.33 |
| 53 | orange | [169097](https://fdc.nal.usda.gov/food-details/169097/nutrients) — Oranges, raw, all commercial varieties | Raw, peeled edible portion | 47 | 0.94 | 11.75 | 0.12 |
| 75 | tomato | [170457](https://fdc.nal.usda.gov/food-details/170457/nutrients) — Tomatoes, red, ripe, raw, year-round average | Red, ripe, raw | 18 | 0.88 | 3.89 | 0.20 |
| 27 | cucumber | [168409](https://fdc.nal.usda.gov/food-details/168409/nutrients) — Cucumber, with peel, raw | Raw with peel | 15 | 0.65 | 3.63 | 0.11 |
| 19 | carrot | [170393](https://fdc.nal.usda.gov/food-details/170393/nutrients) — Carrots, raw | Raw carrot | 41 | 0.93 | 9.58 | 0.24 |
| 60 | potato | [170026](https://fdc.nal.usda.gov/food-details/170026/nutrients) — Potatoes, flesh and skin, raw | Raw flesh and skin | 77 | 2.05 | 17.49 | 0.09 |
| 64 | salad greens | [169249](https://fdc.nal.usda.gov/food-details/169249/nutrients) — Lettuce, green leaf, raw | Raw green-leaf lettuce; no dressing | 15 | 1.36 | 2.87 | 0.15 |
| 30 | egg | [173424](https://fdc.nal.usda.gov/food-details/173424/nutrients) — Egg, whole, cooked, hard-boiled | Whole hard-boiled egg, shell removed | 155 | 12.58 | 1.12 | 10.61 |
| 12 | bread | [174924](https://fdc.nal.usda.gov/food-details/174924/nutrients) — Bread, white, commercially prepared | Commercial white bread | 266 | 8.85 | 49.42 | 3.33 |
| 81 | yogurt | [171284](https://fdc.nal.usda.gov/food-details/171284/nutrients) — Yogurt, plain, whole milk | Plain, unsweetened, whole-milk yogurt | 61 | 3.47 | 4.66 | 3.25 |
| 63 | rice | [168878](https://fdc.nal.usda.gov/food-details/168878/nutrients) — Rice, white, long-grain, enriched, cooked | Cooked enriched white long-grain rice | 130 | 2.69 | 28.17 | 0.28 |
| 23 | chips/french fries | [170698](https://fdc.nal.usda.gov/food-details/170698/nutrients) — Fast foods, potato, french fried in vegetable oil | French fries; this model class also includes potato chips. Do not accept this mapping for potato chips. | 312 | 3.43 | 41.44 | 14.73 |
| 0 | almonds | [170158](https://fdc.nal.usda.gov/food-details/170158/nutrients) — Nuts, almonds, dry roasted, without salt added | Dry-roasted, unsalted almonds | 598 | 20.96 | 21.01 | 52.54 |

The package also preserves USDA protein, carbohydrate, fat, fiber, total sugar, and sodium values with their nutrient IDs and units. Missing values are never replaced with zero. USDA values are reference estimates per 100 g; SmartNutri scales them by measured mass. Preparation, edible portion, model identity, and sensor error can affect the meal estimate.

## Runtime installation and checks

The prepared ignored database `outputs/smartnutri-live-assisted-demo.sqlite3` contains the reviewed 83-class model taxonomy and all 14 production nutrition records. It was backed up before import to `outputs/smartnutri-live-assisted-demo-pre-nutrition-20261213.sqlite3`. The database contains no seeded account, meals, or hardware readings. The live runner separately checks class coverage before it starts.

To regenerate the curated data from the retained archive:

```powershell
venv\Scripts\python.exe -B scripts\curate-fixed14-usda-catalog.py --archive outputs\nutrition-source\FoodData_Central_sr_legacy_food_csv_2018-04.zip
```

For a fresh local runtime database, initialize the assisted taxonomy once, then install the reviewed fixed-14 defaults:

```powershell
venv\Scripts\python.exe -B -m backend.api.initialize_assisted_demo_database --database outputs\smartnutri-live-assisted-demo.sqlite3 --approve-assisted-demo-taxonomy
venv\Scripts\python.exe -B -m backend.nutrition.fixed14_catalog --database outputs\smartnutri-live-assisted-demo.sqlite3 --owner-authorized-defaults
```

The initializer refuses to replace an existing database. The installer requires an existing production-mode database with the reviewed taxonomy and is idempotent. The tracked package digest, source archive digest, model IDs, FDC IDs, and all seven source nutrient fields are validated before import. Automated checks include independent 57 g apple calculations and a production-catalog import/reimport test. These verify data and arithmetic, not physical weighing or food-recognition accuracy.

The 14 model IDs each link to a registered vector illustration; the existing 186-ID Flutter test checks the 83-class art registry. Illustration is symbolic and does not represent exact item count or mass. The approved checkpoint remains local-only, assisted, and not qualified for unattended recognition; held-out recall is 38.5%. Physical camera, model-on-food, calibrated scale, app tare, and saved-meal acceptance remain separate gates.
