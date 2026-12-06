# Label mapping status

**Production mapping:** pending real source files, source IDs, release terms, and class-frequency audit. No project taxonomy or target class coverage is asserted yet. The versioned template at `training/configs/taxonomy.json` is intentionally empty and marked `pending`.

Fixture-only mappings live inside tests and are isolated from production configuration. They exercise deterministic class IDs and explicit source-to-canonical mapping; they are not nutrition records, a production catalog, or evidence of source coverage.

For each future mapping, preserve source name/version and source class ID, canonical `food_id`, display name, preparation qualifiers where supported, evidence and reviewer, mapping version, and inclusion/exclusion rationale. Reject duplicate source IDs, unknown canonical targets, missing mappings, and partial samples. Do not infer brand, recipe, nutrient content, or preparation state from generic vision labels. Candidate 50–100 class coverage in the master plan remains a target pending observed data.

The final detector IDs are assigned by sorting canonical `food_id` values in a pinned taxonomy version. Changing that mapping requires a new version and a regenerated manifest/export; class IDs are not assigned from source iteration order.
