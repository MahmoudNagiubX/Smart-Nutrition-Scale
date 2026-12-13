# SmartNutri physical recognition test matrix

**Status:** Planned for the next owner-authorized physical session. No camera capture or device test was performed for this matrix.

## Preconditions

- Keep the approved 83-class checkpoint and its selected 14-food profile as the fallback. Record the exact checkpoint hash and inference profile for each session.
- Use the connected AUSDOM AW615 only after the camera is released by its current owner. Select one explicit OpenCV index and backend; do not auto-probe or silently switch cameras. Request 1920x1080 at 30 FPS, then record the actual dimensions, FPS, frame age, and dropped frames.
- Check camera clearance, focus on the plate plane, glare, and the full plate boundary before food trials. Record the measured camera-to-plate distance and any unusable field-of-view area.
- Verify the scale is level, stable, and tared with the empty plate. Record its resolution and the reference weights used.
- Treat all camera captures as evaluation-only. Do not add them to training. An uncertain or unsupported item must be rejected or sent for manual review. A missed detection alone must never be treated as proof that the plate is empty.

## Test cases

| ID | Setup and action | Expected system behavior | Record |
| --- | --- | --- | --- |
| P0 | Empty plate; allow the scale to settle. | No confident food should be added to the meal. A visual miss is not an empty-plate signal by itself. | Scale zero/drift, false detections, confidence, response time. |
| P1 | Place one clearly visible item from each available supported class on a shallow plate, one at a time. Use the same 14-class profile for every trial. | Correct canonical food ID or an explicit uncertain/manual-review result. | Food ID, ground truth, confidence, box quality, mass, latency; repeat each item three times when time allows. |
| P2 | Add a known weighed portion of the same food to a settled plate. | Recognition remains stable; mass delta follows the scale reference within its stated tolerance. | Before/after mass, reference increment, measured delta, recognition change. |
| P3 | Add a second portion of the same food, then remove it. | No duplicate food entry; mass changes follow the addition/removal. | Each mass step, item count, duplicate updates, recognition stability. |
| P4 | Add two visibly different supported foods together. | Both foods are represented with separate IDs; neither is silently replaced by the other. | Per-food TP/FP/FN, confidence, box overlap, total mass. |
| P5 | Test a shallow or partly occluded portion and a small clustered food such as almonds or fries. | Report the correct class when evidence is sufficient; otherwise defer for review. | Occlusion, portion size, miss or confusion, confidence, mass. |
| P6 | Present an unsupported food and a non-food object separately. | Reject or request manual correction instead of assigning a confident supported food ID. | Accepted/rejected status, false-accept rate, confidence and latency. |
| P7 | With two foods present, remove only one. | The remaining supported food stays represented; mass decreases by the removed portion. | Removed and remaining IDs, mass delta, stale detections. |
| P8 | Remove all food and leave the plate empty again. | Clear the meal only through the explicit empty/clear flow or confirmed user action. | Residual detections, scale reading, clear-flow behavior. |

## Session log

For every trial record the checkpoint SHA-256, inference-profile SHA-256, camera index/backend, requested and actual camera mode, camera distance, lighting, scale resolution, reference mass, measured mass, ground-truth items, predictions and scores, accepted/rejected outcome, end-to-end latency, and any manual correction. Separate detector errors from scale error and nutrition-catalog mapping errors.

Do not call this a reliability or real-world performance result until the matrix is executed and the sample count, class coverage, and failures are reported.
