# IDX Exchange Data Analyst

Data analyst internship project at IDX Exchange, working with California MLS (CRMLS) residential
real estate data from January 2024 through April 2026.

The work runs end to end: raw monthly MLS exports get aggregated, cleaned, enriched and
quality-checked through a Python pipeline, then feed a set of Tableau dashboards and a written
market intelligence report. Each week of the internship is its own folder, so the repo doubles as a
record of how the dataset was built.

## Finished products

These are the deliverables. Start here.

### [Market Analysis Dashboards](./Market%20Analysis%20Dashboards)

`market_analysis.twb`, covering market conditions over time. Screenshots are in that folder's
README.

- Monthly median close price
- Average days on market
- Average close to original list price ratio
- New listings
- Closed sales
- Mortgage rates and home prices

Every sheet is filterable by city, county, ZIP code and property sub type, and colored by year so
2024, 2025 and 2026 can be compared on the same axis.

### [Competitive Analysis Dashboard](./Competitive%20Analysis%20Dashboard)

`competitive_analysis.twb`, covering who is doing the business rather than what the market is doing.
Screenshots are in that folder's README.

- Top 100 listing agents by sales volume and units
- Top 100 listing offices by sales volume and units
- Performance by office
- ZIP code heat map of homes sold
- ZIP code heat map of median close prices

Volume and units are shown side by side throughout, because the two rank differently: an agent
working the luxury end can match another's dollar volume on far fewer transactions.

### [IDX Exchange Market Intelligence Report.pdf](./IDX%20Exchange%20Market%20Intelligence%20Report.pdf)

Written analysis of San Mateo County built on the filtered dataset, covering sales volume against
prices, seasonality, and the gap between volume and unit rankings.

### Brett_Loy_da69.mp4

Recorded walkthrough of the dashboards and findings.

## The pipeline

Each week's script reads the previous week's output, so they run in order. Nothing is deleted
without a record: Week 7 flags bad rows and writes both a flagged and a filtered dataset, so you can
always get back to what was excluded.

```
csv/ (raw monthly CRMLS exports)
  │
  ├─ Week_1/Week_1.py
  │    Combines monthly files into one listings and one sold dataset, Residential only
  │
  ├─ Week_2_3/Week_2_Dataset Structuring.py
  │    Documents property types, applies the Residential filter, drops columns over 90% null
  │    → sold_residential_filtered.csv
  │
  ├─ Week_2_3/Week_2_3_Mortgage_Rates.py
  │    Pulls the FRED MORTGAGE30US series, resamples weekly to monthly, joins on year_month
  │    → sold_with_rates.csv, listings_with_rates.csv
  │
  ├─ Week_4_5/Week_4_5_Data_Cleaning.py
  │    Date typing, duplicate removal, missing value handling, date and geographic consistency flags
  │    → sold_cleaned.csv, listings_cleaned.csv
  │
  ├─ week_6/week_6_feature_engineering_market_metrics.py
  │    Price per sq ft, close-to-list ratios, contract timing, school district spatial join
  │    → sold_engineered.csv
  │
  └─ week_7/week_7_outlier_detection_and_data_quality.py
       Business rules first, then IQR outlier flags on price, living area and days on market
       → sold_flagged.csv (413,512 rows, everything kept and flagged)
       → sold_filtered.csv (347,776 rows, analysis ready)
```

## Folder guide

| Folder | Contents |
|---|---|
| `Week_1/` | Monthly file aggregation |
| `Week_2_3/` | Dataset structuring, mortgage rate enrichment, and the EDA notebook |
| `Week_4_5/` | Data cleaning and preparation |
| `week_6/` | Feature engineering, plus the `DistrictAreas2425` shapefile used for the school district join |
| `week_7/` | Outlier detection and data quality, with a before and after comparison PDF |
| `Market Analysis Dashboards/` | Tableau workbook and screenshots |
| `Competitive Analysis Dashboard/` | Tableau workbook and screenshots |

## About the data

The CSVs are not in this repo. The intermediate and final datasets run from 200 MB to 325 MB each,
well past GitHub's 100 MB per-file limit, and CRMLS data is licensed rather than public. The scripts
are the deliverable; the data is reproducible by running them against the raw monthly exports.

To run the pipeline yourself, put the raw `CRMLSListing*.csv` and `CRMLSSold*.csv` files in a `csv/`
subfolder alongside the scripts. Each script resolves paths relative to its own location, so no
configuration is needed beyond that.

Requirements: pandas, geopandas (Week 6 only, for the school district join), and an internet
connection for the FRED pull in Weeks 2 and 3.

## Scope of the data

- 546,636 residential listings and 413,512 closed sales, January 2024 to April 2026
- Statewide California coverage, with the dashboards and report focused on San Mateo County
- `DaysOnMarket` measures listing date to contract date, not to close. Median escrow adds
  roughly 23 days on top
