from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys

from .audit import audit_dataset
from .contracts import DatasetContractError
from .export_yolo import estimate_yolo_export_bytes, export_yolo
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
            child.add_argument("--dry-run", action="store_true", help="validate and estimate without writing output")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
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
            estimated_bytes = estimate_yolo_export_bytes(audit.accepted, taxonomy, args.images)
            if estimated_bytes > args.disk_budget_bytes:
                raise DatasetContractError(f"disk budget too small: need approximately {estimated_bytes} bytes")
            summary["estimated_export_bytes"] = estimated_bytes
            summary["output"] = str(args.output)
            if args.dry_run:
                summary["export_status"] = "DRY_RUN"
            else:
                exported = export_yolo(
                    audit.accepted,
                    taxonomy,
                    args.images,
                    args.output,
                    disk_budget_bytes=args.disk_budget_bytes,
                    copy_images=True,
                )
                summary["export_status"] = "WRITTEN"
                summary["exported_samples"] = exported.sample_count
                summary["copied_image_bytes"] = exported.copied_bytes
                summary["manifest_sha256"] = exported.manifest_sha256
        print(json.dumps(summary, sort_keys=True, indent=2))
        return 0
    except (DatasetContractError, OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        print(f"dataset command refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
