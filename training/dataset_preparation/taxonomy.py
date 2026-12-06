from __future__ import annotations

from dataclasses import dataclass

from .contracts import DatasetContractError


@dataclass(frozen=True, slots=True)
class Taxonomy:
    version: str
    status: str
    canonical_classes: dict[str, str]
    source_mappings: dict[tuple[str, str], str]

    @classmethod
    def from_dict(cls, value: object) -> "Taxonomy":
        if not isinstance(value, dict):
            raise DatasetContractError("taxonomy must be a JSON object")
        version, status = value.get("version"), value.get("status")
        if not isinstance(version, str) or not version or not isinstance(status, str) or not status:
            raise DatasetContractError("taxonomy version and status are required")
        classes: dict[str, str] = {}
        class_items = value.get("canonical_classes")
        if not isinstance(class_items, list):
            raise DatasetContractError("canonical_classes must be a list")
        names: set[str] = set()
        for item in class_items:
            if not isinstance(item, dict):
                raise DatasetContractError("canonical class entries must be objects")
            food_id, display_name = item.get("food_id"), item.get("display_name")
            if not isinstance(food_id, str) or not food_id or not isinstance(display_name, str) or not display_name:
                raise DatasetContractError("canonical food ID and display name are required")
            if food_id in classes or display_name.casefold() in names:
                raise DatasetContractError("duplicate canonical class ID or display name")
            classes[food_id] = display_name
            names.add(display_name.casefold())

        mappings: dict[tuple[str, str], str] = {}
        mapping_items = value.get("source_mappings")
        if not isinstance(mapping_items, list):
            raise DatasetContractError("source_mappings must be a list")
        for item in mapping_items:
            if not isinstance(item, dict):
                raise DatasetContractError("source mapping entries must be objects")
            source, source_id, target = item.get("source"), item.get("source_class_id"), item.get("canonical_food_id")
            if not isinstance(source, str) or not source or isinstance(source_id, bool) or not isinstance(source_id, (str, int)):
                raise DatasetContractError("source and string/integer source class ID are required")
            if not isinstance(target, str) or not target:
                raise DatasetContractError("canonical target is required")
            key = (source, str(source_id))
            if key in mappings:
                raise DatasetContractError(f"duplicate source mapping: {source}/{source_id}")
            if target not in classes:
                raise DatasetContractError(f"unknown canonical target: {target}")
            mappings[key] = target
        return cls(version, status, classes, mappings)

    @property
    def class_ids(self) -> dict[str, int]:
        return {food_id: index for index, food_id in enumerate(sorted(self.canonical_classes))}

    def map_source(self, source: str, source_class_id: int | str) -> str | None:
        return self.source_mappings.get((source, str(source_class_id)))

    def to_dict(self) -> dict[str, object]:
        return {
            "version": self.version,
            "status": self.status,
            "canonical_classes": [
                {"food_id": key, "display_name": self.canonical_classes[key]}
                for key in sorted(self.canonical_classes)
            ],
            "source_mappings": [
                {"source": source, "source_class_id": source_id, "canonical_food_id": target}
                for (source, source_id), target in sorted(self.source_mappings.items())
            ],
        }
