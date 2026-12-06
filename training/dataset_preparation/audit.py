from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path, PurePosixPath

from PIL import Image, UnidentifiedImageError

from .contracts import AuditIssue, AuditResult, DatasetContractError, NearDuplicateCandidate, SampleRecord
from .taxonomy import Taxonomy


def audit_dataset(records: list[SampleRecord] | tuple[SampleRecord, ...], taxonomy: Taxonomy) -> AuditResult:
    issues: list[AuditIssue] = []
    by_hash: dict[str, list[SampleRecord]] = defaultdict(list)
    by_group: dict[str, list[SampleRecord]] = defaultdict(list)
    by_sample_key: dict[tuple[str, str], list[SampleRecord]] = defaultdict(list)
    for record in records:
        by_hash[record.sha256].append(record)
        by_sample_key[(record.source, record.sample_id)].append(record)
        if record.group_id:
            by_group[record.group_id].append(record)

    for (source, sample_id), group in sorted(by_sample_key.items()):
        if len(group) > 1:
            for record in group:
                issues.append(AuditIssue(sample_id, "duplicate_sample_id", f"duplicate sample ID in source {source}", source))

    duplicate_hashes: dict[str, tuple[str, ...]] = {}
    for digest, group in sorted(by_hash.items()):
        if len(group) > 1:
            ids = tuple(sorted(f"{record.source}:{record.sample_id}" for record in group))
            duplicate_hashes[digest] = ids
            splits = {record.split for record in group}
            code = "cross_split_duplicate" if len(splits) > 1 else "duplicate_content"
            for record in group:
                issues.append(AuditIssue(record.sample_id, code, f"exact SHA-256 duplicate: {', '.join(ids)}", record.source))

    leakage_groups: dict[str, tuple[str, ...]] = {}
    for group_id, group in sorted(by_group.items()):
        if len({record.split for record in group}) > 1:
            ids = tuple(sorted(f"{record.source}:{record.sample_id}" for record in group))
            leakage_groups[group_id] = ids
            for record in group:
                issues.append(AuditIssue(record.sample_id, "cross_split_group", f"related group crosses splits: {group_id}", record.source))

    issues_by_sample: dict[tuple[str, str], list[AuditIssue]] = defaultdict(list)
    for issue in issues:
        if issue.source is not None:
            issues_by_sample[(issue.source, issue.sample_id)].append(issue)
    accepted: list[SampleRecord] = []
    rejected_ids: set[str] = set()
    class_distribution: Counter[str] = Counter()
    split_distribution: Counter[str] = Counter()
    for record in records:
        local: list[AuditIssue] = list(issues_by_sample.get((record.source, record.sample_id), ()))
        if record.annotation_completeness != "complete":
            local.append(AuditIssue(record.sample_id, "incomplete_annotations", record.annotation_completeness, record.source))
        if not record.annotations and not record.verified_negative:
            local.append(AuditIssue(record.sample_id, "no_annotations", "sample has no positive annotations", record.source))
        for annotation in record.annotations:
            if annotation.canonical_food_id not in taxonomy.canonical_classes:
                local.append(AuditIssue(record.sample_id, "unmapped_class", annotation.canonical_food_id, record.source))
            if taxonomy.map_source(record.source, annotation.source_class_id) != annotation.canonical_food_id:
                local.append(AuditIssue(record.sample_id, "taxonomy_mismatch", str(annotation.source_class_id), record.source))
            if not annotation.reviewed or annotation.provenance != "source_bbox":
                local.append(AuditIssue(record.sample_id, "unreviewed_box", annotation.provenance, record.source))
        if local:
            issues.extend(local)
            rejected_ids.add(f"{record.source}:{record.sample_id}")
            continue
        accepted.append(record)
        split_distribution[record.split] += 1
        class_distribution.update(annotation.canonical_food_id for annotation in record.annotations)
    return AuditResult(
        accepted=tuple(sorted(accepted, key=lambda item: (item.source, item.sample_id))),
        rejected_sample_ids=tuple(sorted(rejected_ids)),
        issues=tuple(sorted(set(issues), key=lambda item: (item.source or "", item.sample_id, item.code, item.detail))),
        class_distribution=dict(sorted(class_distribution.items())),
        split_distribution=dict(sorted(split_distribution.items())),
        duplicate_hashes=duplicate_hashes,
        leakage_groups=leakage_groups,
    )


def _dhash(image_path: Path) -> int:
    try:
        with Image.open(image_path) as image:
            pixels = list(image.convert("L").resize((9, 8), Image.Resampling.LANCZOS).tobytes())
    except (OSError, UnidentifiedImageError) as exc:
        raise DatasetContractError(f"cannot compute perceptual hash for {image_path.name}") from exc
    value = 0
    for row in range(8):
        for column in range(8):
            value = (value << 1) | int(pixels[row * 9 + column] > pixels[row * 9 + column + 1])
    return value


def near_duplicate_candidates(
    records: list[SampleRecord] | tuple[SampleRecord, ...],
    image_root: Path,
    *,
    max_hamming_distance: int = 4,
) -> tuple[NearDuplicateCandidate, ...]:
    """Return deterministic perceptual-hash pairs for manual review; never merges records."""
    if not 0 <= max_hamming_distance <= 64:
        raise DatasetContractError("dHash distance threshold must be in [0, 64]")
    if image_root.is_symlink() or (hasattr(image_root, "is_junction") and image_root.is_junction()):
        raise DatasetContractError("image root cannot be a symlink or junction")
    root = image_root.resolve(strict=True)
    # BK-tree nodes: [64-bit hash, records with that hash, children by distance].
    tree: list[object] | None = None
    pairs: dict[tuple[tuple[str, str], tuple[str, str]], int] = {}
    for record in sorted(records, key=lambda item: (item.source, item.sample_id)):
        relative = PurePosixPath(record.relative_image_path.replace("\\", "/"))
        if relative.is_absolute() or any(part in {"", ".", ".."} or ":" in part for part in relative.parts):
            raise DatasetContractError("unsafe relative path in perceptual duplicate audit")
        path = root
        for part in relative.parts:
            path = path / part
            if path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()):
                raise DatasetContractError("symlinked images cannot be perceptually audited")
        path = path.resolve(strict=True)
        try:
            path.relative_to(root)
        except ValueError as exc:
            raise DatasetContractError("image escaped perceptual audit root") from exc
        digest = _dhash(path)
        if tree is None:
            tree = [digest, [record], {}]
            continue
        node = tree
        while True:
            node_hash = int(node[0])
            distance = (node_hash ^ digest).bit_count()
            if distance <= max_hamming_distance:
                for previous in node[1]:
                    if previous.sha256 == record.sha256:
                        continue
                    pair = tuple(sorted(((previous.source, previous.sample_id), (record.source, record.sample_id))))
                    pairs[pair] = min(distance, pairs.get(pair, distance))
            if node_hash == digest:
                node[1].append(record)
                break
            children = node[2]
            if distance not in children:
                children[distance] = [digest, [record], {}]
                break
            node = children[distance]
    candidates = []
    for (first_source, first_id), (second_source, second_id), distance in sorted(
        (first, second, distance) for (first, second), distance in pairs.items()
    ):
        candidates.append(NearDuplicateCandidate(first_source, first_id, second_source, second_id, distance))
    return tuple(candidates)
