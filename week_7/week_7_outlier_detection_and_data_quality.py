'''
Week 7 - Outlier Detection and Data Quality (Sold Dataset)

Input:   sold_engineered.csv  (Week 6 output: cleaned sold data + engineered features)
Outputs: sold_flagged.csv     (ALL records kept, with outlier / invalid flag columns)
         sold_filtered.csv    (clean analysis dataset: flagged records left out)
         week_7_before_after_comparison.md      (Written comparison) 

Extreme values (a $50M estate, a 17-million sq ft typo, a listing that sat
for 12,000 days) can distort market averages and trends. To correctly filter, I used two steps:

  Step 1 - Business rules: values that are always invalid
           (e.g. ClosePrice <= 0). These records are always excluded.

  Step 2 - IQR outlier flags on the key numeric fields
           (ClosePrice, LivingArea, DaysOnMarket).

Then the IQR cut-offs are checked against percentiles, to see how
aggressive each one is before deciding which flags to filter on.

Records are flagged, never deleted. The full flagged dataset and a separate
filtered dataset are both saved, so the raw records are always preserved.

'''
# %%
import pandas as pd
from pathlib import Path

# %%
# Folder this script is saved in (IDX Exchange), no matter where Python starts
BASE_DIR = Path(__file__).resolve().parent
INPUT_CSV = BASE_DIR / "sold_engineered.csv"   # run Week 6 first to create this
FLAGGED_CSV = BASE_DIR / "sold_flagged.csv"
FILTERED_CSV = BASE_DIR / "sold_filtered.csv"
COMPARISON_MD = BASE_DIR / "week_7_before_after_comparison.md"

# The handbook's IQR multiplier: anything beyond 1.5 x IQR from Q1/Q3 is an outlier
IQR_MULTIPLIER = 1.5


def section(title):
    """Print a clear header so each part of the report is easy to find."""
    print("\n" + "=" * 70)
    print(title)
    print("=" * 70)


# %%
# ---------------------------------------------------------------------
# 1. Load the Week 6 engineered dataset
# ---------------------------------------------------------------------
# sold_engineered.csv already has every Week 6 feature (price ratio, price
# per sq ft, YrMo, contract timing, school districts), so nothing is rebuilt.
section("1. LOAD DATA")
if not INPUT_CSV.exists():
    raise FileNotFoundError(f"{INPUT_CSV.name} not found. Run "
                            "week_6_feature_engineering_market_metrics.py first.")
sold = pd.read_csv(INPUT_CSV, low_memory=False)
start_rows = len(sold)
print(f"Loaded {INPUT_CSV.name}: {start_rows:,} rows x {sold.shape[1]} columns")

# CSV files don't remember data types, so convert the dates back to datetime
DATE_COLS = ["CloseDate", "PurchaseContractDate", "ListingContractDate", "ContractStatusChangeDate"]
for col in DATE_COLS:
    sold[col] = pd.to_datetime(sold[col], errors="coerce")

# Confirm the Week 6 features this script relies on are there
WEEK_6_COLS = ["price_p_sq_ft", "close_to_original_list_ratio", "close_yrmo"]
missing = [col for col in WEEK_6_COLS if col not in sold.columns]
if missing:
    raise KeyError(f"{INPUT_CSV.name} is missing Week 6 columns {missing}. Re-run Week 6.")
print("Week 6 features found:", ", ".join(WEEK_6_COLS))

# The three key fields the deliverable asks to filter on
KEY_FIELDS = ["ClosePrice", "LivingArea", "DaysOnMarket"]
# Week 6 metrics that are flagged too (for Tableau), but not used to filter
EXTRA_FIELDS = ["price_p_sq_ft", "close_to_original_list_ratio"]
ALL_FIELDS = KEY_FIELDS + EXTRA_FIELDS

print("\nKey fields before any flagging:")
print(sold[ALL_FIELDS].describe(percentiles=[0.01, 0.25, 0.50, 0.75, 0.99])
      .T.to_string(float_format="{:,.2f}".format))

# %%
# ---------------------------------------------------------------------
# 2. Step 1 - Business rules (always invalid)
# ---------------------------------------------------------------------
# These values are impossible for a real sale, whatever the statistics say,
# so they are always excluded from the analysis dataset.
#   - ClosePrice <= 0:  a sale has to have a price
#   - LivingArea <= 0:  a home has to have some living space
#   - DaysOnMarket < 0: a home can't be on the market for negative days
#   - close_to_original_list_ratio outside 0.3 - 3.0: selling for under 30%
#     or over 300% of the first asking price is almost always a typo in
#     OriginalListPrice (e.g. $1 or an extra zero), not a real sale
# Missing values are NOT flagged as invalid; comparisons with NaN are False,
# so those rows stay in.
section("2. Step 1 - BUSINESS RULES (always invalid)")

RATIO_MIN, RATIO_MAX = 0.3, 3.0

sold["invalid_close_price_flag"] = sold["ClosePrice"] <= 0
sold["invalid_living_area_flag"] = sold["LivingArea"] <= 0
sold["invalid_days_on_market_flag"] = sold["DaysOnMarket"] < 0
sold["invalid_price_ratio_flag"] = (
    (sold["close_to_original_list_ratio"] < RATIO_MIN)
    | (sold["close_to_original_list_ratio"] > RATIO_MAX)
)

INVALID_FLAGS = ["invalid_close_price_flag", "invalid_living_area_flag",
                 "invalid_days_on_market_flag", "invalid_price_ratio_flag"]

# One summary flag: True if ANY business rule failed
sold["invalid_record_flag"] = sold[INVALID_FLAGS].any(axis=1)

invalid_report = pd.DataFrame({
    "FlaggedRows": sold[INVALID_FLAGS + ["invalid_record_flag"]].sum(),
    "Percent": (sold[INVALID_FLAGS + ["invalid_record_flag"]].mean() * 100).round(3),
})
print(invalid_report.to_string())

# Show a few of the typo'd ratios so the rule is easy to sanity-check
print("\nSample records failing the price ratio rule:")
print(sold.loc[sold["invalid_price_ratio_flag"],
               ["ListingKey", "OriginalListPrice", "ClosePrice", "close_to_original_list_ratio"]]
      .head().to_string(index=False))

# %%
# ---------------------------------------------------------------------
# 3. Step 2 - IQR outlier flags
# ---------------------------------------------------------------------
# Handbook method:
#   Q1 = 25th percentile, Q3 = 75th percentile, IQR = Q3 - Q1
#   lower = Q1 - 1.5 * IQR,  upper = Q3 + 1.5 * IQR
# Anything outside [lower, upper] gets an outlier flag. Bounds are
# calculated only on valid values (Step 1 rows are left out), so a typo
# can't stretch the range. Missing values are not flagged.
section("3. Step 2 - IQR OUTLIER FLAGS")


def iqr_bounds(series):
    """Return Q1, Q3, IQR, and the lower / upper outlier bounds."""
    q1 = series.quantile(0.25)
    q3 = series.quantile(0.75)
    iqr = q3 - q1
    return q1, q3, iqr, q1 - IQR_MULTIPLIER * iqr, q3 + IQR_MULTIPLIER * iqr


valid = sold[~sold["invalid_record_flag"]]
bounds_rows = []

for col in ALL_FIELDS:
    q1, q3, iqr, lower, upper = iqr_bounds(valid[col].dropna())
    flag_col = f"{col}_outlier_flag"
    sold[flag_col] = (sold[col] < lower) | (sold[col] > upper)
    bounds_rows.append({
        "field": col,
        "Q1": q1, "Q3": q3, "IQR": iqr,
        "lower_bound": lower, "upper_bound": upper,
        "flagged_low": int((sold[col] < lower).sum()),
        "flagged_high": int((sold[col] > upper).sum()),
        "pct_flagged": sold[flag_col].mean() * 100,
    })

bounds = pd.DataFrame(bounds_rows).set_index("field")
print(bounds.to_string(float_format="{:,.3f}".format))

KEY_OUTLIER_FLAGS = [f"{col}_outlier_flag" for col in KEY_FIELDS]
EXTRA_OUTLIER_FLAGS = [f"{col}_outlier_flag" for col in EXTRA_FIELDS]

# One summary flag for the three key fields (this one drives the filter)
sold["key_field_outlier_flag"] = sold[KEY_OUTLIER_FLAGS].any(axis=1)
print(f"\nRows flagged on at least one key field (ClosePrice / LivingArea / DaysOnMarket): "
      f"{sold['key_field_outlier_flag'].sum():,} ({sold['key_field_outlier_flag'].mean():.1%})")

# Notes on the results:
# - Every lower bound for ClosePrice, LivingArea and DaysOnMarket is below 0,
#   so with these right-skewed fields IQR only ever flags the HIGH end.
# - close_to_original_list_ratio is tightly packed around 1.0, so its IQR
#   range is narrow and it flags both very low and very high ratios.

# %%
# ---------------------------------------------------------------------
# 4. Checking the IQR cut-offs against percentiles
# ---------------------------------------------------------------------
# The handbook says to use percentiles alongside IQR to guide decisions.
# For each field: what percentile does the IQR upper bound land on, and how
# does it compare to the 1st / 99th percentile? An upper bound around the
# 99th percentile is a gentle cut; one around the 90th percentile is
# aggressive and removes some legitimate (e.g. luxury) sales.
section("4. CHECKING THE IQR CUT-OFFS AGAINST PERCENTILES")

pct_rows = []
for col in ALL_FIELDS:
    values = valid[col].dropna()
    lower = bounds.loc[col, "lower_bound"]
    upper = bounds.loc[col, "upper_bound"]
    pct_rows.append({
        "field": col,
        "p1": values.quantile(0.01),
        "p99": values.quantile(0.99),
        "iqr_lower": lower,
        "iqr_upper": upper,
        # Share of valid values at or below each bound = the bound's percentile
        "lower_bound_pctile": (values < lower).mean() * 100,
        "upper_bound_pctile": (values <= upper).mean() * 100,
    })

percentiles = pd.DataFrame(pct_rows).set_index("field")
print(percentiles.to_string(float_format="{:,.2f}".format))

# Decision, based on the table above:
# - The three key fields are filtered with IQR, as the deliverable asks.
#   The ClosePrice upper bound lands near the 92nd-93rd percentile, so this
#   also removes real luxury sales. That's fine for "typical market"
#   medians, and why sold_flagged.csv keeps every record for luxury-segment
#   analysis.
# - price_p_sq_ft and close_to_original_list_ratio are FLAGGED but not used
#   to filter. The ratio's IQR range (~0.86-1.12) would drop about 1 in 10
#   real sales (bidding wars, price cuts) that the market dashboards need.
#   Its true typos are already removed by the Tier 1 business rule.
print("\nFilter on: Step 1 business rules + IQR on ClosePrice, LivingArea, DaysOnMarket")
print("Flag only: IQR on price_p_sq_ft and close_to_original_list_ratio")

# %%
# ---------------------------------------------------------------------
# 5. Build the filtered analysis dataset
# ---------------------------------------------------------------------
# exclude_from_analysis = invalid (Step 1) OR an outlier on a key field.
# Nothing is deleted from the flagged dataset; the filtered dataset is
# simply the rows where exclude_from_analysis is False.
section("5. BUILD FILTERED ANALYSIS DATASET")

sold["exclude_from_analysis"] = sold["invalid_record_flag"] | sold["key_field_outlier_flag"]
sold_filtered = sold[~sold["exclude_from_analysis"]].copy()

print(f"Flagged (full) dataset:  {len(sold):,} rows")
print(f"Filtered dataset:        {len(sold_filtered):,} rows")
print(f"Excluded from analysis:  {sold['exclude_from_analysis'].sum():,} rows "
      f"({sold['exclude_from_analysis'].mean():.1%})")

# Why records were excluded (one record can have more than one reason)
reasons = pd.DataFrame({
    "ExcludedRows": sold[["invalid_record_flag"] + KEY_OUTLIER_FLAGS].sum(),
    "Percent": (sold[["invalid_record_flag"] + KEY_OUTLIER_FLAGS].mean() * 100).round(2),
})
print("\nReasons for exclusion (rows can have more than one):")
print(reasons.to_string())

# Sample output: confirm the flag columns are filled in correctly
print("\nSample flagged records:")
print(sold.loc[sold["exclude_from_analysis"],
               ["ListingKey", "ClosePrice", "LivingArea", "DaysOnMarket"]
               + KEY_OUTLIER_FLAGS + ["exclude_from_analysis"]]
      .head().to_string(index=False))

# %%
# ---------------------------------------------------------------------
# 6. Before vs. after comparison (size and medians)
# ---------------------------------------------------------------------
# Medians AND means are shown. Medians barely move because they already
# resist outliers; means move a lot, which shows how much a few extreme
# records were distorting averages (Tableau's "Average days on market"
# dashboard uses averages).
section("6. BEFORE vs. AFTER COMPARISON")

COMPARE_FIELDS = ALL_FIELDS
compare = pd.DataFrame({
    "median_before": sold[COMPARE_FIELDS].median(),
    "median_after": sold_filtered[COMPARE_FIELDS].median(),
    "mean_before": sold[COMPARE_FIELDS].mean(),
    "mean_after": sold_filtered[COMPARE_FIELDS].mean(),
})
compare["median_change_pct"] = (compare["median_after"] / compare["median_before"] - 1) * 100
compare["mean_change_pct"] = (compare["mean_after"] / compare["mean_before"] - 1) * 100

print(f"Rows: {len(sold):,} before -> {len(sold_filtered):,} after "
      f"({len(sold) - len(sold_filtered):,} excluded, {sold['exclude_from_analysis'].mean():.1%})\n")
print(compare.to_string(float_format="{:,.2f}".format))

# Median close price by property sub type, before vs. after (top 6 sub types)
top_subtypes = sold["PropertySubType"].value_counts().head(6).index
subtype_compare = pd.DataFrame({
    "sales_before": sold.groupby("PropertySubType")["ListingKey"].count(),
    "sales_after": sold_filtered.groupby("PropertySubType")["ListingKey"].count(),
    "median_price_before": sold.groupby("PropertySubType")["ClosePrice"].median(),
    "median_price_after": sold_filtered.groupby("PropertySubType")["ClosePrice"].median(),
}).loc[top_subtypes]
print("\nMedian close price by PropertySubType (top 6 by sales):")
print(subtype_compare.to_string(float_format="{:,.0f}".format))

# %%
# --- Written comparison (saved as Markdown) ----------------------------
# Every number below comes from the tables above, so the write-up always
# matches the data the script was run on.


def money(x):
    return f"-${abs(x):,.0f}" if x < 0 else f"${x:,.0f}"


def ordinal(n):
    """93 -> '93rd', 95 -> '95th', 91 -> '91st'."""
    n = int(round(n))
    suffix = "th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def fmt(field, x):
    """Format a value the way it reads best for its field."""
    if field in ("ClosePrice", "price_p_sq_ft"):
        return money(x)
    if field == "close_to_original_list_ratio":
        return f"{x:.3f}"
    return f"{x:,.1f}"


excluded = len(sold) - len(sold_filtered)
cp, la, dom = compare.loc["ClosePrice"], compare.loc["LivingArea"], compare.loc["DaysOnMarket"]

lines = [
    "# Week 7 - Before vs. After Outlier Filtering (Sold Dataset)",
    "",
    "## Dataset size",
    "",
    f"- Before filtering: **{len(sold):,}** sold records (`sold_flagged.csv` keeps all of them).",
    f"- After filtering: **{len(sold_filtered):,}** records (`sold_filtered.csv`).",
    f"- Excluded: **{excluded:,}** records ({excluded / len(sold):.1%}): "
    f"{int(sold['invalid_record_flag'].sum()):,} failed a business rule, "
    f"{int(sold['key_field_outlier_flag'].sum()):,} were IQR outliers on at least one key field "
    "(a record can be both).",
    "",
    "## IQR bounds used",
    "",
    "| Field | Lower bound | Upper bound | Records flagged | Upper bound's percentile |",
    "|---|---|---|---|---|",
]
for col in ALL_FIELDS:
    b = bounds.loc[col]
    lines.append(f"| {col} | {fmt(col, b['lower_bound'])} | {fmt(col, b['upper_bound'])} | "
                 f"{int(b['flagged_low'] + b['flagged_high']):,} ({b['pct_flagged']:.1f}%) | "
                 f"{percentiles.loc[col, 'upper_bound_pctile']:.1f} |")

lines += [
    "",
    "## Medians and means, before vs. after",
    "",
    "| Field | Median before | Median after | Change | Mean before | Mean after | Change |",
    "|---|---|---|---|---|---|---|",
]
for col in COMPARE_FIELDS:
    r = compare.loc[col]
    lines.append(f"| {col} | {fmt(col, r['median_before'])} | {fmt(col, r['median_after'])} | "
                 f"{r['median_change_pct']:+.1f}% | {fmt(col, r['mean_before'])} | "
                 f"{fmt(col, r['mean_after'])} | {r['mean_change_pct']:+.1f}% |")

lines += [
    "",
    "## What changed and why",
    "",
    f"- **Medians moved modestly.** The median close price went from {money(cp['median_before'])} "
    f"to {money(cp['median_after'])} ({cp['median_change_pct']:+.1f}%), and median days on market from "
    f"{dom['median_before']:.0f} to {dom['median_after']:.0f}. Medians already resist extreme values, "
    "so the typical home looks about the same.",
    f"- **Means moved a lot.** The mean close price fell from {money(cp['mean_before'])} to "
    f"{money(cp['mean_after'])} ({cp['mean_change_pct']:+.1f}%), and the mean living area from "
    f"{la['mean_before']:,.0f} to {la['mean_after']:,.0f} sq ft ({la['mean_change_pct']:+.1f}%). "
    "A small number of extreme records (luxury estates, typo'd sizes, listings on the market for "
    "years) were pulling the averages far away from the typical sale. Any dashboard built on averages "
    "(e.g. average days on market) should use the filtered dataset.",
    "- **IQR only trims the high end here.** ClosePrice, LivingArea and DaysOnMarket are right-skewed, "
    "so their lower bounds are below zero and only unusually high values get flagged. Very low values "
    "that are clearly impossible are handled by the business rules instead.",
    f"- **The ClosePrice cut is aggressive.** Its upper bound ({money(bounds.loc['ClosePrice', 'upper_bound'])}) "
    f"sits at about the {ordinal(percentiles.loc['ClosePrice', 'upper_bound_pctile'])} percentile, so it also "
    "removes real high-end sales, not just errors. That's right for measuring the typical market, but "
    "luxury-segment analysis should start from `sold_flagged.csv` instead.",
    "- **Price per sq ft and close-to-list ratio are flagged, not filtered.** The ratio's IQR range is "
    "narrow and would drop real bidding-war and price-cut sales; its obvious typos (under 0.3 or over 3.0) "
    "are already removed by a business rule. Both flags stay in the data so Tableau can filter on them "
    "if needed.",
    "",
]

COMPARISON_MD.write_text("\n".join(lines))
print(f"\nWritten comparison saved to {COMPARISON_MD.name}")

# %%
# ---------------------------------------------------------------------
# 7. Save outputs
# ---------------------------------------------------------------------
section("7. SAVE OUTPUTS")

FLAG_COLS = (INVALID_FLAGS + ["invalid_record_flag"] + KEY_OUTLIER_FLAGS
             + EXTRA_OUTLIER_FLAGS + ["key_field_outlier_flag", "exclude_from_analysis"])
print("New flag columns:")
print(sold[FLAG_COLS].sum().to_string())

sold.to_csv(FLAGGED_CSV, index=False)
print(f"\nSaved {FLAGGED_CSV.name}: {len(sold):,} rows x {sold.shape[1]} columns (all records + flags)")

sold_filtered.to_csv(FILTERED_CSV, index=False)
print(f"Saved {FILTERED_CSV.name}: {len(sold_filtered):,} rows x {sold_filtered.shape[1]} columns "
      "(analysis-ready)")

