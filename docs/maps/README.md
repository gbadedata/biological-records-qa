# Maps

Print layouts made in QGIS from `data/processed/records_qa.gpkg` and `data/processed/search_TM165445_1000m.gpkg`, following [../qgis_guide.md](../qgis_guide.md). The QGIS project is `biological-records-qa.qgz` in the repo root.

| Map | File | Shows |
|---|---|---|
| 1 | `01_taxa_per_square.png` | Number of taxa recorded in each 1 km square |
| 2 | `02_recording_effort.png` | Records per 1 km square and the share verified |
| 3 | `03_record_precision.png` | Records by grid reference precision |
| 4 | `04_review_queue.png` | Records flagged for review, by reason |
| 5 | `05_data_search.png` | The 1 km search around TM165445, inside and overlapping squares |

Each map carries its own attribution: species records from the NBN Atlas and its data providers (listed in `data/processed/attribution.csv`), the boundary from the Office for National Statistics (contains OS data © Crown copyright and database right 2024), and the basemap © OpenStreetMap contributors.
