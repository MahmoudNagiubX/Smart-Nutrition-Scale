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

## First complete validation comparison

The epoch 57 baseline checkpoint evaluated all 2,944 selection-validation
images in NMS-free mode at 640 pixels. The 20-food scope yielded 80.32% micro
precision, 36.36% recall and 493 accepted predictions at the selected
threshold. Its 0.25 confidence setting yielded 66.80% precision and 44.72%
recall. The 14-food scope reached 80.00% precision and 37.72% recall.

In the 20-food scope the operating threshold produced 97 false positives,
including 48 class confusions, 23 localization errors, 11 combined errors,
13 duplicates and two errors with no matching foreground. It missed 693
supported boxes. It produced at least one accepted prediction on 444 of
894 images with supported labels and on 33 of 2,050 images with unsupported
labels only. The latter is a dataset-based false-acceptance measure.

The prepared detector pilot contains 9,687 training images and the complete
2,944-image selection-validation split. Training includes 1,855 sampled
negative images whose complete annotations contain no selected class.
The original splits and dataset remain available.

The optional classifier pilot uses the reviewed cached EfficientNet-B2
weights. It trains a linear head on frozen features from annotated crops
and compares crop and full-frame performance separately. The hybrid
supervisor proceeds only if the trained classifier reaches 65% top-1
accuracy on validation crops, then measures relabeling on actual detector
boxes with the original validation set.
