"""Prepare and train an isolated MyFoodRepo demo detector pilot."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import socket
from types import SimpleNamespace

from training.demo_recovery import CORE, DATA, FOODS, write


def prepare(root, scope):
    classes = json.loads((DATA / "taxonomy.json").read_text())["canonical_classes"]
    selected = [index for food in scope for index, item in enumerate(classes)
                if item["display_name"] == food]
    remap = {old: new for new, old in enumerate(selected)}
    root.mkdir(parents=True, exist_ok=False)
    groups = {}
    stats = {}
    for split in ("train", "val"):
        (root / "images" / split).mkdir(parents=True)
        (root / "labels" / split).mkdir(parents=True)
        stats[split] = {"images": 0, "negative_images": 0, "boxes": [0] * len(selected)}
    with (root / "manifest.jsonl").open("x", encoding="utf-8") as manifest:
        for line in (DATA / "manifest.jsonl").read_text().splitlines():
            row = json.loads(line)
            split = row["split"]
            if split not in stats:
                continue
            group = row["group_id"]
            if groups.setdefault(group, split) != split:
                raise ValueError(f"Cross-split image group {group}")
            if row["annotation_completeness"] != "complete" or not row["annotations_reviewed"]:
                raise ValueError("Source annotation completeness is unverified")
            labels = set()
            for raw in (DATA / row["label_file"]).read_text().splitlines():
                if not raw.strip():
                    continue
                cls, *box = raw.split()
                if int(cls) not in range(len(classes)) or len(box) != 4:
                    raise ValueError("Invalid source class or coordinates")
                x, y, w, h = map(float, box)
                if not (0 < w <= 1 and 0 < h <= 1 and
                        0 <= x - w / 2 <= x + w / 2 <= 1 and
                        0 <= y - h / 2 <= y + h / 2 <= 1):
                    raise ValueError(f"Invalid box for {row['sample_id']}")
                if int(cls) in remap:
                    labels.add((remap[int(cls)], x, y, w, h))
            image = root / row["image"]
            label = root / row["label_file"]
            # Retain every validation image. Keep a reproducible 10% negative
            # sample in training to avoid overwhelming supported foreground.
            if split == "train" and not labels and int(group[:8], 16) % 10:
                continue
            os.link(DATA / row["image"], image)
            label.write_text("".join(" ".join(map(str, box)) + "\n" for box in sorted(labels)),
                             encoding="utf-8")
            stats[split]["images"] += 1
            stats[split]["negative_images"] += not labels
            for item in labels:
                stats[split]["boxes"][item[0]] += 1
            row["image"] = image.relative_to(root).as_posix()
            row["annotation_sha256"] = sha256(label.read_bytes()).hexdigest()
            row["taxonomy_version"] = f"myfoodrepo-v2.1-demo{len(selected)}-r1"
            row["verified_negative"] = not labels
            manifest.write(json.dumps(row) + "\n")
    names = [classes[index]["display_name"] for index in selected]
    (root / "data.yaml").write_text(
        f"path: {json.dumps(str(root.resolve()))}\ntrain: images/train\nval: images/val\n"
        f"names: {json.dumps(names)}\n", encoding="utf-8")
    write(root / "taxonomy.json", {"source_class_ids": selected, "names": names, "stats": stats})
    print(json.dumps(stats), flush=True)


def train(root, checkpoint, output, epochs, refine=False):
    os.environ.update(YOLO_OFFLINE="true", YOLO_AUTOINSTALL="false", YOLO_VERBOSE="false")
    def offline(*args, **kwargs):
        raise OSError("Network disabled for demo training")
    socket.socket.connect = offline
    socket.create_connection = offline
    import torch
    from ultralytics import YOLO
    from ultralytics.models.yolo.detect.train import DetectionTrainer
    from training.train import _best_metric_row, _hold_system_awake, _install_live_progress, _atomic_json

    selection = json.loads((root / "taxonomy.json").read_text())
    ids = list(range(len(selection["names"]))) if refine else selection["source_class_ids"]
    model = YOLO(str(checkpoint))
    if [model.names[index] for index in ids] != selection["names"]:
        raise ValueError("Source checkpoint does not match demo taxonomy")
    output = output.resolve()
    if output.exists():
        raise FileExistsError(output)

    class DemoTrainer(DetectionTrainer):
        def get_model(self, cfg=None, weights=None, verbose=True):
            target = super().get_model(cfg, weights, verbose)
            if weights is None:
                raise ValueError("Pilot requires existing food-trained weights")
            source_head, target_head = weights.model[-1], target.model[-1]
            remapped = 0
            with torch.no_grad():
                for branch in ("cv3", "one2one_cv3"):
                    for source, dest in zip(getattr(source_head, branch), getattr(target_head, branch), strict=True):
                        if source[-1].weight.shape[1:] != dest[-1].weight.shape[1:]:
                            raise ValueError("Incompatible classification head input width")
                        dest[-1].weight.copy_(source[-1].weight[ids])
                        dest[-1].bias.copy_(source[-1].bias[ids])
                        remapped += 1
            if remapped != 6:
                raise ValueError("Expected all six classification output layers to be remapped")
            old = weights.state_dict()
            retained = sum(value.numel() for key, value in target.state_dict().items()
                           if key in old and old[key].shape == value.shape
                           and torch.equal(value, old[key].to(value)))
            write(output / "transfer.json", {"remapped_classification_outputs": remapped,
                                              "unchanged_state_elements": retained,
                                              "source_class_ids": ids})
            return target

    progress = _install_live_progress(model, SimpleNamespace(
        output_dir=output, epochs=epochs, batch=15, image_size=640, patience=5), 0)
    release_awake = _hold_system_awake()
    try:
        model.train(trainer=DemoTrainer, data=str(root / "data.yaml"), project=str(output.parent),
                    name=output.name, exist_ok=False, epochs=epochs, patience=5, imgsz=640,
                    batch=15, workers=0, device=0, cache=False, amp=True, optimizer="MuSGD",
                    lr0=.0001 if refine else .0003, lrf=.1, cos_lr=True, warmup_epochs=1,
                    mosaic=.10 if refine else .25, close_mosaic=2,
                    hsv_h=.01, hsv_s=.4, hsv_v=.25, degrees=5, scale=.4, seed=17, plots=False)
        _atomic_json(output / "training-progress.json", {
            "status": "COMPLETED", "target_epochs": epochs,
            "completed_epochs": progress["completed_epochs"], "batch_size": 15,
            "image_size": 640, "patience": 5, "best_validation_metrics": _best_metric_row(output),
        })
    finally:
        release_awake()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--scope", choices=("20", "14"), default="20")
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--epochs", type=int, choices=range(5, 11), default=5)
    parser.add_argument("--refine", action="store_true")
    args = parser.parse_args()
    if args.checkpoint:
        if args.output is None:
            parser.error("--output is required for training")
        train(args.dataset, args.checkpoint, args.output, args.epochs, args.refine)
    else:
        prepare(args.dataset, FOODS if args.scope == "20" else CORE)


if __name__ == "__main__":
    main()
