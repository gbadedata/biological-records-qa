# Making the maps in QGIS

The pipeline writes everything QGIS needs into two GeoPackages. This guide turns them into five maps, a hand-run data search that cross-checks the Python one, and a MapInfo export. Allow an evening for the first pass.

Everything is in British National Grid (EPSG:27700), the system records centres and Ordnance Survey data use.

## 1. Install and set up

1. Download QGIS from [qgis.org/download](https://qgis.org/download/). Choose the **Long Term Release (LTR)** standalone installer for Windows and install it with the defaults.
2. Get the data. Either clone the repo (`git clone https://github.com/gbadedata/biological-records-qa`) or use **Code > Download ZIP** on GitHub and unzip it. You need:
   - `data/processed/records_qa.gpkg`
   - `data/processed/search_TM165445_1000m.gpkg`
3. Open QGIS and start a new project. Click the CRS label in the bottom-right corner, search for `27700`, choose **OSGB36 / British National Grid** and click OK.
4. Save the project straight away as `biological-records-qa.qgz` in the repo folder. In **Project > Properties > General**, set **Save paths** to **Relative**, so the project still opens if the folder moves.

## 2. Load the layers

1. In the **Browser** panel, expand **XYZ Tiles** and double-click **OpenStreetMap** to add a basemap. (If it isn't listed, right-click XYZ Tiles > New Connection, name it OpenStreetMap, URL `https://tile.openstreetmap.org/{z}/{x}/{y}.png`.)
2. Drag `records_qa.gpkg` onto the map. When QGIS asks which layers, tick `area_land`, `area_boundary`, `squares_1km`, `records` and `review_queue`.
3. In the **Layers** panel, drag them into this order, top to bottom: `review_queue`, `records`, `area_land`, `squares_1km`, `area_boundary`, OpenStreetMap.
4. Right-click `area_land` > **Zoom to Layer**.
5. Untick `records` for now: 89,790 points draw slowly and hide everything else.

## 3. Map 1: taxa recorded per 1 km square

1. Double-click `squares_1km` to open its properties and go to **Symbology**.
2. Change **Single Symbol** to **Graduated**. Set **Value** to `taxa`, **Mode** to **Natural Breaks (Jenks)**, **Classes** to 5, and pick a colour ramp (Greens or Viridis). Click **Classify**.
3. Set the layer **Opacity** (bottom of the panel) to about 75%.
4. Go to **Labels**, choose **Single Labels**, Value `taxa`, size 8. Click OK.
5. Style `area_land` with **Simple Fill**, fill style **No Brush**, stroke dark grey, width 0.6 mm. Style `area_boundary` the same but dashed: the difference between them is the Orwell estuary, which the checks count as inside the borough.

What to look for: which squares stand out, and whether they are also the most recorded squares in Map 2. Check before calling any square the richest for wildlife.

## 4. Map 2: recording effort and verification

1. Right-click `squares_1km` > **Duplicate Layer**. Rename the copy `squares_effort`.
2. Style it **Graduated** on `records`, 5 classes, a different ramp (Blues).
3. Add a second duplicate styled **Graduated** on `pct_verified` (Reds, reversed), so poorly verified squares stand out.

Point to make: records and taxa per square follow where people record as much as where wildlife is. A square with few records may be under-recorded, not empty. That's the main caution behind any data search.

## 5. Map 3: record precision

1. Tick `records` and open its **Symbology**.
2. Choose **Categorized**, Value `precision`, click **Classify**.
3. Give the fine classes (1 m, 10 m, 100 m) small bright markers, 1 km medium, 2 km (tetrad) and 10 km large and pale. Untick `100 km` and `not a grid square` if they appear.
4. Optional: in **Rendering**, set a scale range so the layer only draws when zoomed in past 1:25,000.

Point to make: most records are at 1 km, and a large share sit in squares that straddle the borough boundary (see `reports/qa_report.md`). A site-level search can't treat those as "on site".

## 6. Map 4: the review queue

1. Open `review_queue` > **Symbology** > **Rule-based**. Add one rule per problem:
   - `"issues" LIKE '%NAME_AND_KEY_DISAGREE%'` (red), label "Name and key disagree"
   - `"issues" LIKE '%NAME_MATCHED_TO_OTHER_TAXON%'` (orange), label "Matched to another taxon"
   - `"issues" LIKE '%DUPLICATE_OTHER_DATASET%'` (purple), label "Possible duplicate across datasets"
   - `"issues" LIKE '%OUTSIDE_AREA%'` (grey), label "Outside the boundary"
   - `"issues" LIKE '%GRIDREF_COORDS_DISAGREE%'` (yellow), label "Coordinates outside the square"
2. Turn on **Labels** with Value `uksi_name`.
3. Use the **Identify Features** tool (the "i" cursor) to click one of the red points. You should find a Rabbit record from the Living with Mammals survey held as Pygmy Shrew.
4. Open the **Attribute Table** of `review_queue` and use **Select features using an expression** with `"issues" LIKE '%NAME_AND_KEY_DISAGREE%'` to list them all.

## 7. Map 5: the data search, and checking it by hand

The Python search (`python -m brqa.search TM165445 --radius 1000`) wrote its results to `search_TM165445_1000m.gpkg`. Load it, then repeat the key step yourself in QGIS so you know the two agree.

1. Drag in `search_TM165445_1000m.gpkg` with all three layers: `site`, `search_area` and `records`.
2. Style `records` **Categorized** on `position`: `inside` solid, `overlaps` with a hatched fill. These are the records' grid squares, not points, which is the honest way to show a 1 km record.
3. Check it by hand:
   - **Vector > Geoprocessing Tools > Buffer** on `site`, distance 1000 (metres), segments 25. Keep the output as a temporary layer called `my_buffer`.
   - **Vector > Research Tools > Select by Location**: select features from the search's `records` layer where the feature **is within** `my_buffer`.
   - The number selected (shown at the bottom of the attribute table, or in the layer's feature count) should equal the "squares wholly inside" count in `reports/searches/TM165445_1000m.md`.
   - Run Select by Location again with **intersects** instead: every record in the layer should now be selected, because the search only kept records whose square touches the area.
4. If the counts differ, check the buffer distance and segments first. If they still differ, that's a finding worth writing up.

What to say: a record is included when its grid square touches the search area, and the report says separately how many squares lie wholly inside, because that is how a records centre answers a data request without overstating where a 1 km record is.

## 8. Export for a MapInfo user

SBIS keeps its GIS library in MapInfo. QGIS writes MapInfo files directly:

1. Right-click `squares_1km` > **Export > Save Features As**.
2. **Format:** MapInfo File. **CRS:** EPSG:27700. Save as `squares_1km.tab`.
3. Re-open the `.tab` in QGIS to check it loads with the same attributes.

## 9. Print layouts and exporting the maps

For each map:

1. **Project > New Print Layout**, give it a name (for example "Taxa per 1 km square").
2. **Add Item > Add Map**, drag a rectangle across the page.
3. Add a **Legend**, **Scale Bar** (set units to kilometres), **North Arrow**, and a **Label** for the title.
4. Add a second **Label** for attribution:
   > Species records: NBN Atlas (nbnatlas.org); data providers listed in data/processed/attribution.csv. Boundary: Office for National Statistics, contains OS data © Crown copyright and database right 2024. Basemap © OpenStreetMap contributors.
5. **Layout > Export as Image** (PNG, 200 dpi) into `docs/maps/` in the repo, using these names so the README can link them:

| Map | File |
|---|---|
| 1. Taxa per 1 km square | `docs/maps/01_taxa_per_square.png` |
| 2. Recording effort and verification | `docs/maps/02_recording_effort.png` |
| 3. Record precision | `docs/maps/03_record_precision.png` |
| 4. Review queue | `docs/maps/04_review_queue.png` |
| 5. Data search around TM165445 | `docs/maps/05_data_search.png` |

Keep `biological-records-qa.qgz` in the repo root, where step 1 saved it. Its paths are relative to that folder, so moving it breaks the links to the GeoPackages.

Then commit the five images and the `.qgz` (on GitHub: open `docs/maps`, **Add file > Upload files** for the images, and upload the `.qgz` from the repo root page), and they can go in the README.

## What this shows, honestly

- You have loaded and styled vector layers in British National Grid, used graduated, categorized and rule-based symbology, run a buffer and a select-by-location, built print layouts with proper attribution, and exported to MapInfo format.
- It does not show OS MasterMap, ownership layers or years of MapInfo use. Say so if asked, and say what you'd do first: learn the SBIS MapInfo library and its layer conventions.
