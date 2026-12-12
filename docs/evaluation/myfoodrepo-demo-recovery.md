# MyFoodRepo demo recovery

The first comparison uses the existing food-trained checkpoint on 20 everyday
foods and a predefined 14-food subset. Both scopes retain every selection
validation image, including images whose annotations contain only other foods.
French fries and fresh potato are separate labels. Grapes and peanuts exist in
the raw source but have no matching outputs in the 83-class checkpoint, so this
comparison uses pear and almonds. The existing canonical nutrition IDs remain
the output identifiers. The demo profile is optional and uses the normal
detector adapter.

Evaluation counts a true positive when class matches and box IoU is at least
0.50, with one detection per annotated object. The precision and recall
targets apply jointly. The operating point falls back to balanced F1 when an
80% precision point has under 30% recall. Confidence scores are used as
thresholds and should not be displayed as calibrated probabilities.

Use the existing Windows environment from the workspace root.

```powershell
& .\venv\Scripts\python.exe -B -m training.demo_recovery --checkpoint <local-best.pt> --output <new-val-output> --device cpu
& .\venv\Scripts\python.exe -B -m training.demo_pilot --dataset <new-dataset-path> --scope 20
& .\venv\Scripts\python.exe -B -m training.demo_workflow --backup <preserved-checkpoint-directory> --output <new-output> --pilot-dataset <prepared-dataset>
```

The workflow uses CUDA after other GPU training has exited. It compares both
heads at 640, tries the leading setting at 768, and runs a five-epoch specialty
pilot if the leading model misses the targets and the time budget permits.
It then saves the chosen checkpoint hash, class IDs, and thresholds before
held-out evaluation. The held-out report lists support and per-class results.
A food with zero held-out support has no independent performance estimate.

The pipeline check exercises the normal detector adapter on validation images
and the backend nutrition arithmetic with a synthetic known-value fixture.
A verified nutrition catalog and trusted physical capture require separate
evidence. The fixture is not a food nutrient reference.
