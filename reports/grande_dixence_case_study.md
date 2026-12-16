# Grande Dixence – case study

## Publicly documented system

- **reservoir**: Lac des Dix
- **reservoir_volume_m3**: 400.0e6 (source: Alpiq asset page; Grande Dixence SA brochures)
- **dam_height_m**: 285 (source: Alpiq asset page)
- **topographic_catchment_km2**: 46.3 (source: Alpiq asset page; Grande Dixence 'Ibex Trail' brochure)
- **total_collection_area_km2**: 420 (source: Grande Dixence SA technical documentation (EN))
- **glacier_cover_of_collection_area**: about half (technical documentation) vs. two-thirds (grande-dixence.ch homepage) – Sources disagree; the model uses the glacier inventory instead of either statement.
- **n_glaciers**: 35 (source: Grande Dixence SA technical documentation)
- **n_water_intakes**: 75 (source: Grande Dixence SA technical documentation)
- **headrace_tunnels_km**: 100 (source: Grande Dixence SA technical documentation)
- **pumping stations**:
  - Z'Mutt: altitude_m=1972, fed_by=['Gorner glacier', 'Bis glacier', 'Schali glacier'] (source: grande-dixence.ch pumping stations page)
  - Stafel: altitude_m=2180, fed_by=["Z'Mutt glacier"], annual_volume_m3=70.0e6 (source: grande-dixence.ch pumping stations page)
  - Ferpècle: altitude_m=1896, fed_by=['Ferpècle glacier', 'Mont Miné glacier'], annual_volume_m3=60.0e6, max_discharge_m3s=8.4, capacity_mw=21.3 (source: grande-dixence.ch; Alpiq asset page)
  - Arolla: altitude_m=2009, fed_by=['water pumped from Ferpècle', 'Tsidjiore Nouve glacier', 'Bertol glacier'], max_discharge_m3s=12.6, capacity_mw=48.6 (source: grande-dixence.ch; Alpiq asset page)
  - Cleuson:  (source: Grande Dixence SA technical documentation (listed as 5th pumping station))
- **power_plants**: ['Fionnay', 'Nendaz', 'Bieudron', 'Chandoline']

## Data availability

- Polygon of the hydraulic collection area (75 intakes) – required for a quantitative inflow model
- Intake-level or pumping-station discharge/energy time series
- Lac des Dix storage time series (only aggregated in BFE region 'Wallis')

## Approach

Physically constrained estimate: build elevation-band hypsometry for the glaciers named above from the Swiss Glacier Inventory and swisstopo DEM (requires the `geo` extra and the inventory download), run Model B with parameters transferred from calibrated, nearby glacierised CAMELS-CH catchments, and report the source composition as a range (behavioural ensemble). Results are labelled `estimated`; no plant-level observation exists to validate them, except the published annual pumping volumes (Stafel ~70 Mio m³, Ferpècle ~60 Mio m³), which are used as order-of-magnitude plausibility checks.


## Results

> **No result available.** Step `grande-dixence`: not run.

