from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

from .audit import audit_dataset
from .contracts import DatasetContractError
from .export_yolo import estimate_yolo_export_bytes, export_yolo
from .foodseg_parquet import estimate_foodseg103_candidate_export_bytes, export_foodseg103_candidate_data
from .foodseg_qa import audit_foodseg_candidate_export
from .myfoodrepo import read_coco
from .taxonomy import Taxonomy


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Offline local dataset audit and YOLO export")
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ("audit", "export"):
        child = subparsers.add_parser(command)
        child.add_argument("--annotations", type=Path, required=True)
        child.add_argument("--images", type=Path, required=True)
        child.add_argument("--taxonomy", type=Path, required=True)
        child.add_argument("--source", required=True)
        child.add_argument("--source-version", required=True)
        child.add_argument("--split", help="split name when absent from COCO image entries")
        child.add_argument("--split-map-file", type=Path, help="JSON object mapping source splits to train/val/test")
        child.add_argument("--complete-negatives", action="store_true", help="declare that this source fully annotates negative images")
        if command == "export":
            child.add_argument("--output", type=Path, required=True)
            child.add_argument("--disk-budget-bytes", type=int, required=True)
            child.add_argument("--hardlink-images", action="store_true", help="hard-link same-volume source images to avoid duplicating image bytes")
            child.add_argument("--dry-run", action="store_true", help="validate and estimate without writing output")
    foodseg = subparsers.add_parser(
        "foodseg-parquet-candidates",
        help="extract local FoodSeg103 Parquet data and write unreviewed mask-derived box candidates",
    )
    foodseg.add_argument("--source-root", type=Path, required=True, help="local FoodSeg103 root containing data/ and id2label.json")
    foodseg.add_argument("--output", type=Path, required=True, help="new local candidate output directory")
    foodseg.add_argument("--disk-budget-bytes", type=int, required=True)
    foodseg.add_argument("--dry-run", action="store_true", help="estimate output storage without extracting data")
    qa = subparsers.add_parser(
        "foodseg-candidate-qa",
        help="verify local FoodSeg103 candidate payloads and create a human-review packet; never writes training labels",
    )
    qa.add_argument("--dataset", type=Path, required=True, help="existing ignored FoodSeg103 candidate export")
    qa.add_argument("--output", type=Path, required=True, help="new local review-packet directory")
    qa.add_argument("--max-classes", type=int, default=12, help="classes selected by image support, in [1, 20]")
    qa.add_argument(
        "--owner-rights-confirmed",
        action="store_true",
        help="record the owner's 2026-12-10 project-use confirmation in the local QA summary",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "foodseg-candidate-qa":
            summary = audit_foodseg_candidate_export(
                args.dataset,
                args.output,
                max_classes=args.max_classes,
                owner_rights_confirmed=args.owner_rights_confirmed,
            )
            print(
                json.dumps(
                    {
                        "output": str(summary.output_dir),
                        "samples": summary.samples,
                        "verified_image_bytes": summary.verified_image_bytes,
                        "verified_mask_bytes": summary.verified_mask_bytes,
                        "class_count": summary.class_count,
                        "selected_review_samples": summary.selected_review_samples,
                        "manifest_sha256": summary.manifest_sha256,
                        "status": "LOCAL_MASK_QA_COMPLETE_MANUAL_REVIEW_REQUIRED_NOT_TRAINING_READY",
                        "training_labels_written": False,
                        "payload_downloaded": False,
                    },
                    sort_keys=True,
                    indent=2,
                )
            )
            return 0
        if args.command == "foodseg-parquet-candidates":
            estimated_bytes = estimate_foodseg103_candidate_export_bytes(args.source_root)
            if args.disk_budget_bytes <= 0:
                raise DatasetContractError("disk budget must be a positive byte count")
            if estimated_bytes > args.disk_budget_bytes:
                raise DatasetContractError(f"disk budget too small: need approximately {estimated_bytes} bytes")
            if args.dry_run:
                print(
                    json.dumps(
                        {
                            "source": "foodseg103",
                            "source_root": str(args.source_root),
                            "output": str(args.output),
                            "estimated_output_bytes": estimated_bytes,
                            "disk_budget_bytes": args.disk_budget_bytes,
                            "status": "DRY_RUN",
                            "payload_downloaded": False,
                        },
                        sort_keys=True,
                        indent=2,
                    )
                )
                return 0
            summary = export_foodseg103_candidate_data(
                args.source_root,
                args.output,
                disk_budget_bytes=args.disk_budget_bytes,
            )
            print(
                json.dumps(
                    {
                        "source": "foodseg103",
                        "output": str(summary.output_dir),
                        "train_samples": summary.train_samples,
                        "validation_samples": summary.validation_samples,
                        "estimated_output_bytes": summary.estimated_bytes,
                        "actual_output_bytes": summary.output_bytes,
                        "candidate_annotations": summary.candidate_annotations,
                        "exif_normalized_images": summary.exif_normalized_images,
                        "cross_split_exact_duplicates": summary.cross_split_exact_duplicates,
                        "candidate_manifest_sha256": summary.manifest_sha256,
                        "taxonomy_candidate_sha256": summary.taxonomy_sha256,
                        "status": "CANDIDATE_ONLY_NOT_TRAINING_READY",
                        "payload_downloaded": False,
                    },
                    sort_keys=True,
                    indent=2,
                )
            )
            return 0
        taxonomy_value = json.loads(args.taxonomy.read_text(encoding="utf-8"))
        taxonomy = Taxonomy.from_dict(taxonomy_value)
        split_map = json.loads(args.split_map_file.read_text(encoding="utf-8")) if args.split_map_file else None
        if split_map is not None and (not isinstance(split_map, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in split_map.items())):
            raise DatasetContractError("split-map file must contain a string-to-string JSON object")
        result = read_coco(
            args.annotations,
            args.images,
            taxonomy,
            source=args.source,
            source_version=args.source_version,
            split=args.split,
            split_map=split_map,
            no_annotations_are_negative=args.complete_negatives,
        )
        audit = audit_dataset(result.records, taxonomy)
        rejected_reasons = Counter(item.reason for item in result.rejected)
        rejected_reasons.update(item.code for item in audit.issues)
        summary: dict[str, object] = {
            "source": args.source,
            "source_version": args.source_version,
            "taxonomy_version": taxonomy.version,
            "accepted_samples": len(audit.accepted),
            "source_rejected_samples": len(result.rejected),
            "audit_rejected_samples": len(audit.rejected_sample_ids),
            "rejection_reasons": dict(sorted(rejected_reasons.items())),
            "class_distribution": audit.class_distribution,
            "split_distribution": audit.split_distribution,
            "duplicate_hashes": audit.duplicate_hashes,
            "cross_split_groups": audit.leakage_groups,
            "audit_scope": "explicitly supplied local files",
            "payload_downloaded": False,
        }
        if args.command == "export":
            if args.disk_budget_bytes <= 0:
                raise DatasetContractError("disk budget must be a positive byte count")
            if args.output.exists():
                raise DatasetContractError("output directory already exists")
            args.output.parent.resolve(strict=True)
            if len(audit.accepted) != len(result.records):
                raise DatasetContractError("export refused: one or more records failed dataset audit")
            estimated_bytes = estimate_yolo_export_bytes(
                audit.accepted,
                taxonomy,
                args.images,
                hardlink_images=args.hardlink_images,
            )
            if estimated_bytes > args.disk_budget_bytes:
                raise DatasetContractError(f"disk budget too small: need approximately {estimated_bytes} bytes")
            summary["estimated_export_bytes"] = estimated_bytes
            summary["output"] = str(args.output)
            summary["image_materialization"] = "hardlink" if args.hardlink_images else "copy"
            if args.dry_run:
                summary["export_status"] = "DRY_RUN"
            else:
                exported = export_yolo(
                    audit.accepted,
                    taxonomy,
                    args.images,
                    args.output,
                    disk_budget_bytes=args.disk_budget_bytes,
                    copy_images=not args.hardlink_images,
                    hardlink_images=args.hardlink_images,
                )
                summary["export_status"] = "WRITTEN"
                summary["exported_samples"] = exported.sample_count
                summary["copied_image_bytes"] = exported.copied_bytes
                summary["linked_image_bytes"] = exported.linked_image_bytes
                summary["manifest_sha256"] = exported.manifest_sha256
        print(json.dumps(summary, sort_keys=True, indent=2))
        return 0
    except (DatasetContractError, OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        print(f"dataset command refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
