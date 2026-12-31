# Domain Model

> **Purpose:** Shared glossary of business terms for this codebase.
> AI agents and developers: use these definitions to interpret domain vocabulary
> consistently. Do not infer term meanings from code structure alone.
> Update this file as part of any PR that introduces a new domain concept.

## How to read this model

Each entry has five fields:

- **Term** — canonical name (local language / English where both are used)
- **Definition** — what the business concept is (not what the code does)
- **Owned by** — repo(s) that define or primarily own this concept
- **Relations** — structural relationships to other terms, as typed links:
  `contains`, `identified by`, `divided by`, `implemented as`,
  `produced by`, `consumed by`
- **Confused with** — terms easily mistaken for this one (omitted if none)

Pinta is a single repository with several components (`lib`, `db`, `processing`,
`dags`, `backend`, `qgis_plugin`, `e2e`); "Owned by" names those components.
All identifiers in the code are English. Confirmed Finnish terms are given in the
**Term** field as `Finnish / English`; entries without one have no confirmed Finnish term.

---

## Terms

### Production area

| Field | Value |
| --- | --- |
| **Term** | Tuotantoalue / Production area (`management.production_area`) |
| **Definition** | A region covered by a new laser-scanning delivery, for which a reference terrain model is built and reviewed |
| **Owned by** | `db` |
| **Relations** | contains: [[Point cloud tile]] · divided by: [[Processing status]] · implemented as: [[Job database]] (via `database_name`) · identified by: UUID `id` |
| **Confused with** | [[Job database]] — the production area is the business unit, the job database is its per-area workspace |

### Point cloud tile

| Field | Value |
| --- | --- |
| **Term** | Point cloud tile (`management.point_cloud_tile`) |
| **Definition** | One LAS/LAZ laser-scanning file with its 2D bounding box, belonging to a production area |
| **Owned by** | `db`, `processing` |
| **Relations** | identified by: [[TM35 map sheet code]] (file naming `<sheet>_<index>`) · consumed by: [[Reference DEM]] |
| **Confused with** | [[Raster tile]] — a raster block on the global grid · [[TM35 map sheet code]] — a 1000 m map-sheet cell |

### Raster tile

| Field | Value |
| --- | --- |
| **Term** | Rasteritiili / Raster tile |
| **Definition** | A fixed-size block of raster pixels stored as one row of a PostGIS raster table, aligned to the global tile grid |
| **Owned by** | `processing`, `db` |
| **Relations** | contains: pixels of one DEM table · consumed by: [[Primary DEM]], [[Reference DEM]], [[DEM preview]] |
| **Confused with** | [[Point cloud tile]] — a source file, not a raster block |

### TM35 map sheet code

| Field | Value |
| --- | --- |
| **Term** | TM35 karttalehti / TM35 map sheet code (e.g. `L4123A1_1`) |
| **Definition** | The National Land Survey map-sheet identifier of a 1000 m cell, used to locate and name point cloud files |
| **Owned by** | `processing` |
| **Relations** | consumed by: [[Point cloud tile]] (file naming and neighbour lookup) |
| **Confused with** | [[Raster tile]] — unrelated grid |

### Point cloud

| Field | Value |
| --- | --- |
| **Term** | Pistepilvi / Point cloud (laser scanning data) |
| **Definition** | New summer-season laser-scanning points from which the reference terrain model is calculated |
| **Owned by** | `processing` |
| **Relations** | contains: [[Point cloud tile]] · consumed by: [[Reference DEM]] |
| **Confused with** | [[Primary DEM]] — the national model is based on older spring scanning |

### Primary database

| Field | Value |
| --- | --- |
| **Term** | Päätietokanta / Primary database (`primary_db`) |
| **Definition** | The single central database holding the national elevation model and production area management data |
| **Owned by** | `db` |
| **Relations** | contains: [[Primary DEM]] · contains: [[Production area]] · contains: [[Point cloud tile]] |
| **Confused with** | [[Job database]] — per-production-area database |

### Job database

| Field | Value |
| --- | --- |
| **Term** | Työtietokanta / Job database (`job_db`, name prefix `job_`) |
| **Definition** | A per-production-area database, created from a template, holding reference data and the users' edits for that area |
| **Owned by** | `db`, `backend` |
| **Relations** | contains: [[Reference DEM]] · contains: [[DEM difference]] · contains: [[Difference polygon]] · contains: [[Update area suggestion]] · contains: [[Update area]] · contains: [[DEM preview]] · identified by: `production_area.database_name` |
| **Confused with** | [[Primary database]] · [[Workflow]] — "job" does not mean an Airflow job |

### Processing status

| Field | Value |
| --- | --- |
| **Term** | Processing status (`not_started`, `queued`, `started`, `completed`, `failure`) |
| **Definition** | The lifecycle state of the workflows run for a production area; shown in the UI as Pending, Queued, Started, Completed, Failed |
| **Owned by** | `db` |
| **Relations** | implemented as: `ProcessingStatus` enum on [[Production area]] |
| **Confused with** | [[Workflow]] state — an Airflow run's `success`/`failed` |

### Primary DEM

| Field | Value |
| --- | --- |
| **Term** | Korkeusmalli / Primary DEM (`dem.dem`; QGIS layer "Elevation model") |
| **Definition** | The national 2 m elevation model being maintained; updated only with accepted changes |
| **Owned by** | `db` |
| **Relations** | contains: [[Overview]] · divided by: [[Raster tile]] · produced by: [[Register]] |
| **Confused with** | [[Reference DEM]] · [[DEM preview]] — the same Python class names (`Dem`, `O2Dem`…) exist in both databases |

### Reference DEM

| Field | Value |
| --- | --- |
| **Term** | Reference DEM (`reference.dem`) |
| **Definition** | The new terrain model calculated from fresh point clouds of one production area, used as the comparison and replacement source |
| **Owned by** | `db`, `dags`, `processing` |
| **Relations** | produced by: `calculate_reference_dem` [[Workflow]] · consumed by: [[DEM difference]] · consumed by: [[Dissolve]] · contains: [[Overview]] |
| **Confused with** | [[Primary DEM]] — the existing national model · [[DEM preview]] — the blend of the two |

### DEM preview

| Field | Value |
| --- | --- |
| **Term** | Tulosmalli / DEM preview (`user_data.dem_preview`) |
| **Definition** | A job-database DEM that shows the primary DEM with the update areas' reference data blended in |
| **Owned by** | `db`, `processing` |
| **Relations** | produced by: [[Dissolve]] · consumed by: [[Register]] · contains: [[Overview]] |
| **Confused with** | [[Primary DEM]] — the preview is a working copy; it is not the national model |

### Overview

| Field | Value |
| --- | --- |
| **Term** | Overview (`o_2_`, `o_8_`, `o_128_` tables; factors 2, 8, 128) |
| **Definition** | A downsampled copy of a DEM or diff raster used only for visualization at small scales |
| **Owned by** | `db` |
| **Relations** | implemented as: separate `o_<factor>_*` tables next to each raster table |
| **Confused with** | — |

### DEM difference

| Field | Value |
| --- | --- |
| **Term** | DEM difference (`diff_gt_threshold`, `diff_lte_threshold`) |
| **Definition** | The per-pixel elevation change between the reference DEM and the primary DEM, split by the diff threshold |
| **Owned by** | `db`, `processing`, `dags` |
| **Relations** | produced by: `calculate_dem_diff` [[Workflow]] · divided by: [[Diff threshold]] · consumed by: [[Difference polygon]] · contains: [[Overview]] |
| **Confused with** | [[Difference polygon]] — vector form of the same changes |

### Diff threshold

| Field | Value |
| --- | --- |
| **Term** | Diff threshold (default 0.2 m) |
| **Definition** | The absolute elevation difference above which a change is considered significant |
| **Owned by** | `processing` |
| **Relations** | consumed by: [[DEM difference]] (splits it into `diff_gt_threshold` for > threshold and `diff_lte_threshold` for ≤ threshold) |
| **Confused with** | — |

### Difference polygon

| Field | Value |
| --- | --- |
| **Term** | Difference polygon (`reference.diff_polygon`; UI "Polygonized DEM difference") |
| **Definition** | A vectorized area of significant change, scored by energy sum and relevance score |
| **Owned by** | `db`, `processing` |
| **Relations** | produced by: vectorizing [[DEM difference]] · consumed by: [[Update area suggestion]] (clustering) |
| **Confused with** | [[Update area suggestion]] — a clustered, reviewable proposal |

### Energy

| Field | Value |
| --- | --- |
| **Term** | Energy (`energy_sum`, `energy_distribution`; UI "Energy sum", "Cluster significance") |
| **Definition** | Measure of how much elevation change an area holds; `energy_distribution` is energy per cluster area weighted by pixel area and ranks suggestions |
| **Owned by** | `processing` |
| **Relations** | produced by: clustering [[Difference polygon]]s |
| **Confused with** | `relevance_score` — a per-polygon score on [[Difference polygon]] |

### Update area suggestion

| Field | Value |
| --- | --- |
| **Term** | Muutosehdotus / Update area suggestion (`reference.update_area_suggestion`; UI "Modification area suggestions") |
| **Definition** | A machine-proposed polygon where the terrain model probably needs to change; the user may turn it into an update area |
| **Owned by** | `db`, `processing` |
| **Relations** | produced by: clustering [[Difference polygon]]s · produced by: [[Mask]] checking (`suggest_masked_update_areas`) |
| **Confused with** | [[Update area]] — user-confirmed and editable |

### Mask

| Field | Value |
| --- | --- |
| **Term** | Mask (e.g. `lake_part`, `sea_part`) |
| **Definition** | A polygon from an external source (Topographic Database) with a known fixed elevation; the DEM should model it flat |
| **Owned by** | `processing`, `lib` |
| **Relations** | consumed by: [[Update area suggestion]] generation (`suggest_masked_update_areas`) · identified by: [[Related external ids]] (as a filter) |
| **Confused with** | Raster mask or nodata |

### Update area

| Field | Value |
| --- | --- |
| **Term** | Muutosalue / Update area (`user_data.update_area`) |
| **Definition** | A polygon digitized by a user inside which the reference DEM should replace the primary DEM |
| **Owned by** | `db`, `qgis_plugin` |
| **Relations** | contains: dissolved geometry (`dissolved_geom`) · consumed by: [[Dissolve]] · consumed by: [[Register]] · divided by: [[Dirty]] · divided by: registered state (`registered_at`) |
| **Confused with** | [[Update area suggestion]] · QGIS layer "Update area (registered)" — the same table filtered by `registered_at IS NOT NULL` |

### Update area restore

| Field | Value |
| --- | --- |
| **Term** | Muutosalueen palautus / Update area restore (`user_data.update_area_restore`) |
| **Definition** | The dissolved geometry saved when an update area is deleted, so the preview can be reverted there |
| **Owned by** | `db` |
| **Relations** | produced by: deleting an [[Update area]] (trigger `save_dissolved_geom_on_delete`) · consumed by: [[Dissolve]] |
| **Confused with** | — |

### Dirty

| Field | Value |
| --- | --- |
| **Term** | Dirty (`update_area.dirty`) |
| **Definition** | Flag meaning an update area was edited after it was last dissolved, so the preview is out of date |
| **Owned by** | `db` |
| **Relations** | produced by: editing an [[Update area]] as any non-worker role (trigger) · consumed by: [[Dissolve]] |
| **Confused with** | — |

### Dissolve

| Field | Value |
| --- | --- |
| **Term** | Dissolve (`dissolve_update_areas`) |
| **Definition** | Blending the reference DEM into the DEM preview inside update areas, smoothing the seam by interpolation |
| **Owned by** | `processing`, `dags` |
| **Relations** | consumed by: [[Update area]], [[Update area restore]], [[Reference DEM]] · produced by: [[DEM preview]] · contains: [[Seam interpolation]] |
| **Confused with** | GIS "dissolve" (merging polygons) — here it is raster blending · [[Register]] |

### Seam interpolation

| Field | Value |
| --- | --- |
| **Term** | Reunojen pehmennys / Seam interpolation |
| **Definition** | Cubic interpolation over a ring outside the update area border that removes the elevation step between reference and primary data |
| **Owned by** | `processing` |
| **Relations** | consumed by: [[Dissolve]] (step of the pipeline) |
| **Confused with** | — |

### Register

| Field | Value |
| --- | --- |
| **Term** | Rekisteröinti / Register (`register_update_areas`, `registered_at`) |
| **Definition** | Final acceptance: copying the previewed changes into the primary DEM; the update area is then frozen |
| **Owned by** | `dags`, `db` |
| **Relations** | implemented as: `register_update_areas` [[Workflow]] (sets `registered_at`, freezing the [[Update area]]) |
| **Confused with** | [[Dissolve]] — which only updates the preview |

### Workflow

| Field | Value |
| --- | --- |
| **Term** | Workflow (backend/plugin) = DAG run (dags) |
| **Definition** | An orchestrated processing run, started from the QGIS plugin through the backend, with a finished event streamed back |
| **Owned by** | `dags`, `backend`, `qgis_plugin` |
| **Relations** | implemented as: Airflow DAG run (`dag_id`, `dag_run_id`) · consumed by: [[Production area]] (parameter `production_area_id`) |
| **Confused with** | [[Processing status]] · [[Job database]] |

### Related external ids

| Field | Value |
| --- | --- |
| **Term** | Related external ids (`production_area.related_external_ids`; query parameter `work_ids`) |
| **Definition** | Identifiers of external work records tied to a production area, used to filter mask sources |
| **Owned by** | `db`, `processing` |
| **Relations** | consumed by: [[Mask]] reading |
| **Confused with** | `id` — the production area's own UUID |

---

## Cross-repo terms

All terms are defined in this repository. External datasets are used as data sources.

| Term | Defined in | How it is used here |
| --- | --- | --- |
| Elevation model 2 m | National Land Survey of Finland (dataset) | Source of the [[Primary DEM]] |
| Maastotietokanta / Topographic Database | National Land Survey of Finland (dataset) | Source of the [[Mask]] polygons (`lake_part`, `sea_part`) |
| Map sheet division (TM35) | National Land Survey of Finland (dataset) | Basis of the [[TM35 map sheet code]] |

---

## Maintenance

- Add an entry when a PR introduces a domain concept not yet listed here.
- Update a definition when a PR changes how a concept is used.
- Remove entries that no longer correspond to any concept in the codebase.
- When adding or changing a term, re-run the relation-discovery check
  (Stage 1 question 7) against existing terms to keep Relations current.
- The PR author is responsible for these updates; PRs introducing new domain
  concepts are not mergeable without a domain model update.

<!-- Bootstrapped 2026-12-30. Expand as new concepts are introduced. -->
