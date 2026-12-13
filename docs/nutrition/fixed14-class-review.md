# Fixed 14-class nutrition review

Status: **implemented with nutrition intentionally unavailable pending owner review**.

The approved YOLO26s assisted profile recognizes these 14 MyFoodRepo v2.1 class IDs. The detector-to-art mapping is present in the Flutter vector registry and the 186-ID illustration regression includes the full 83-class model taxonomy. Nutrition records are a separate mapping decision: the isolated live database starts with the pinned class taxonomy only and has **zero production nutrition records**. The app/backend must preserve missing nutrients as unavailable and mark totals incomplete.

The local USDA package is `backend/nutrition/data/usda_sr_legacy_2018_04.json`, source release `USDA FoodData Central SR Legacy CSV, April 2018`, archive SHA-256 `b80817294b8850530aaedf2e515c02593b1824f763a0ff356e5c2081643e6fd0`. The 12 package records retain FDC IDs, source descriptions, preparation and edible-portion assumptions, and per-100-g nutrients (kcal, g, and mg as defined by the source). Package and archive verification passed in the earlier catalog batch; the original archive is not present in the canonical workspace during this consolidation. The package remains marked `provisional`, and its canonical IDs do not directly substitute for the model's MyFoodRepo IDs.

| Model ID | Class | Vector art family | Candidate record and preparation | Current decision |
|---:|---|---|---|---|
| 1 | apple | apple | FDC 171688; raw apple with skin | Candidate only; confirm class and preparation |
| 5 | banana | banana | FDC 173944; raw, peeled edible portion | Candidate only; confirm class and preparation |
| 53 | orange | orange | FDC 169097; raw, peeled edible portion; all commercial varieties | Candidate only; confirm class and preparation |
| 75 | tomato | tomato | FDC 170457; red, ripe tomato, raw; year-round average | Candidate only; confirm class and preparation |
| 27 | cucumber | cucumber | FDC 168409; raw with peel | Candidate only; confirm class and preparation |
| 19 | carrot | carrot | FDC 170393; raw carrot | Candidate only; confirm class and preparation |
| 60 | potato | round | None reviewed | Unknown until raw/cooked/fried form is specified |
| 64 | salad greens | salad | None reviewed | Unknown until the greens or mixture and dressing are specified |
| 30 | egg | egg | FDC 173424; whole hard-boiled egg, shell removed | Candidate only; confirm class and preparation |
| 12 | bread | bread | None reviewed | Unknown; the model class does not identify bread type or recipe |
| 81 | yogurt | bowl | None reviewed | Unknown until plain/flavored, sweetening, and fat level are specified |
| 63 | rice | rice | FDC 168878; cooked white long-grain enriched rice | Candidate only; confirm class and preparation |
| 23 | chips/french fries | fries | None reviewed | Unknown; product/cut, cooking oil, and salt differ |
| 0 | almonds | seed | None reviewed | Unknown until raw/roasted and salted/unsalted form is specified |

All 14 rows in the local fixed-14 review sheet at `outputs/precal-qa/nutrition-link-review.csv` currently say `linked_production=no`: eight have preparation-specific candidate records and six have no qualified record. No candidate is treated as reviewed or imported. The source worksheet in the App worktree was left intact; a hash-verified copy is preserved as ignored canonical output, not a project dependency.

The USDA package schema stores, per 100 g, energy (kcal), protein (g), carbohydrate (g), total fat (g), dietary fiber (g), total sugars (g), and sodium (mg). Production import remains closed while the package is provisional. After the owner confirms preparations, update canonical model-to-food links and review/import records through the existing USDA catalog importer. Do not assign a broad model class a narrower USDA preparation, convert absent values to zero, or claim a complete calorie/macro total when any item is unresolved.

The 14 vector keys are visual aids only; related preparations can share artwork. They do not imply 14 qualified nutrition mappings or 186 automatic detector classes.
