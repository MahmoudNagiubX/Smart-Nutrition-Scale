# Demo food coverage

Detector counts are deduplicated boxes. Classifier counts are single-food images. Metrics are from the existing detector with NMS and original classifier on full frames, before the specialized pilot comparison. Precision and recall are percentages.

| Food | العربية | Detector train / val | Detector P / R | Classifier train / val | Classifier P / R |
|---|---|---:|---:|---:|---:|
| Apple | تفاح | 920 / 122 | 90.8 / 64.8 | 90 / 98 | 98.8 / 83.7 |
| Banana | موز | 611 / 72 | 89.8 / 61.1 | 90 / 55 | 100.0 / 90.9 |
| Orange | برتقال | 209 / 29 | 81.8 / 62.1 | 90 / 26 | 83.9 / 100.0 |
| Pear | كمثرى | 247 / 19 | 66.7 / 52.6 | — | — |
| Tomato | طماطم | 1045 / 105 | 80.0 / 19.0 | 90 / 24 | 72.0 / 75.0 |
| Cucumber | خيار | 416 / 36 | 66.7 / 27.8 | 90 / 13 | 85.7 / 92.3 |
| Carrot | جزر | 819 / 91 | 71.4 / 22.0 | 90 / 32 | 89.3 / 78.1 |
| Potato | بطاطس | 279 / 40 | 66.7 / 15.0 | 90 / 14 | 29.0 / 64.3 |
| Green leaf lettuce | خس أخضر | 1149 / 123 | 76.1 / 67.5 | 90 / 49 | 93.6 / 89.8 |
| Onion | بصل | 161 / 21 | 0.0 / 0.0 | — | — |
| Egg | بيض | 776 / 93 | 88.6 / 33.3 | 90 / 43 | 91.7 / 76.7 |
| Feta cheese | جبنة فيتا | 95 / 9 | 0.0 / 0.0 | — | — |
| Bread | عيش | 849 / 112 | 57.1 / 7.1 | 90 / 54 | 91.1 / 94.4 |
| Yogurt | زبادي | 227 / 23 | 50.0 / 13.0 | 90 / 9 | 47.1 / 88.9 |
| Rice | أرز | 516 / 63 | 79.3 / 36.5 | 90 / 20 | 76.2 / 80.0 |
| Pasta | مكرونة | 181 / 20 | 50.0 / 15.0 | — | — |
| Chicken | فراخ | 158 / 14 | 0.0 / 0.0 | — | — |
| French fries | بطاطس مقلية | 192 / 30 | 80.8 / 70.0 | 90 / 23 | 100.0 / 95.7 |
| Dark chocolate | شوكولاتة داكنة | 378 / 41 | 95.5 / 51.2 | — | — |
| Almonds | لوز | 246 / 26 | 71.4 / 57.7 | 90 / 18 | 100.0 / 94.4 |

The 14 classifier foods are the rows with classifier counts. The scope covers common fruit, vegetables, breakfast foods, snacks and main-meal ingredients. Green leaf lettuce is a visual category with a romaine nutrition reference. Bread uses a generic white bread reference. The chicken reference is roasted breast. Reference preparation should be confirmed before logging foods prepared differently.
