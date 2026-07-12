"""
Run 6 realistic INCOIS scientist queries through the executor pipeline
and then verify each result against raw GDAC data.
"""
import sys
sys.path.insert(0, '.')

import pandas as pd
from datetime import datetime, timezone, timedelta
from core.executor import load_index, execute
from core.schema import validate_intent
from core.regions import get_bbox

print("Loading cached index...")
df = load_index()
print(f"Index: {len(df)} rows, {df['platform_number'].nunique()} distinct floats")
print()

results = {}

# ---------------------------------------------------------------------------
# Q1: How many profiles has INCOIS collected in Bay of Bengal in last 5 years?
# ---------------------------------------------------------------------------
print("=" * 70)
print("Q1: How many profiles has INCOIS collected in Bay of Bengal, last 5 years?")
print("=" * 70)
intent = validate_intent({
    'time_range': {'type': 'relative', 'value': '5y'},
    'region': 'bay_of_bengal',
    'filters': {'dac': 'incois'},
    'group_by': 'none',
    'metric': 'count_profiles',
    'compare': False
})
r1 = execute(intent, df)
print(r1)
results['Q1_profiles'] = r1['value'].iloc[0]
print()

# ---------------------------------------------------------------------------
# Q2: Which BGC parameters are measured by INCOIS floats in Indian Ocean?
# ---------------------------------------------------------------------------
print("=" * 70)
print("Q2: Which BGC parameters are measured by INCOIS floats in Indian Ocean?")
print("=" * 70)
intent = validate_intent({
    'time_range': {'type': 'relative', 'value': 'all'},
    'region': 'indian_ocean',
    'filters': {'dac': 'incois'},
    'group_by': 'parameter',
    'metric': 'count_by_parameter',
    'compare': False
})
r2 = execute(intent, df)
print(r2.to_string(index=False))
results['Q2_params'] = r2
print()

# ---------------------------------------------------------------------------
# Q3: INCOIS float deployments by year in Bay of Bengal, all time
# ---------------------------------------------------------------------------
print("=" * 70)
print("Q3: INCOIS float deployments by year in Bay of Bengal, all time")
print("=" * 70)
intent = validate_intent({
    'time_range': {'type': 'relative', 'value': 'all'},
    'region': 'bay_of_bengal',
    'filters': {'dac': 'incois'},
    'group_by': 'year',
    'metric': 'count_distinct_platforms',
    'compare': False
})
r3 = execute(intent, df)
print(r3.to_string(index=False))
results['Q3_by_year'] = r3
print()

# ---------------------------------------------------------------------------
# Q4: How many INCOIS floats have dissolved oxygen sensors in Arabian Sea?
# ---------------------------------------------------------------------------
print("=" * 70)
print("Q4: How many INCOIS floats have DOXY sensors in Arabian Sea?")
print("=" * 70)
intent = validate_intent({
    'time_range': {'type': 'relative', 'value': 'all'},
    'region': 'arabian_sea',
    'filters': {'dac': 'incois', 'has_parameter': 'DOXY'},
    'group_by': 'none',
    'metric': 'count_distinct_platforms',
    'compare': False
})
r4 = execute(intent, df)
print(r4)
results['Q4_doxy_floats'] = r4['value'].iloc[0]
print()

# ---------------------------------------------------------------------------
# Q5: Total profiles from INCOIS in Indian Ocean, last 10 years, by year
# ---------------------------------------------------------------------------
print("=" * 70)
print("Q5: INCOIS profiles in Indian Ocean, last 10 years, by year")
print("=" * 70)
intent = validate_intent({
    'time_range': {'type': 'relative', 'value': '10y'},
    'region': 'indian_ocean',
    'filters': {'dac': 'incois'},
    'group_by': 'year',
    'metric': 'count_profiles',
    'compare': False
})
r5 = execute(intent, df)
print(r5.to_string(index=False))
results['Q5_by_year'] = r5
print()

# ---------------------------------------------------------------------------
# Q6: Compare INCOIS vs other DACs, profile count, Bay of Bengal, last 3 years
# ---------------------------------------------------------------------------
print("=" * 70)
print("Q6: Compare INCOIS vs others, profiles in Bay of Bengal, last 3 years")
print("=" * 70)
intent = validate_intent({
    'time_range': {'type': 'relative', 'value': '3y'},
    'region': 'bay_of_bengal',
    'filters': {'dac': 'incois'},
    'group_by': 'dac',
    'metric': 'count_profiles',
    'compare': True
})
r6 = execute(intent, df)
print(r6)
results['Q6_compare'] = r6
print()

# ===========================================================================
# VERIFICATION: Cross-check all results against raw pandas on the same data
# ===========================================================================
print()
print("#" * 70)
print("# VERIFICATION: Direct pandas computation against the same index")
print("#" * 70)
print()

now = datetime.now(timezone.utc)
bob = get_bbox('bay_of_bengal')
arabian = get_bbox('arabian_sea')
io_box = get_bbox('indian_ocean')

# Helpers
def spatial_filter(df, bbox):
    return df[
        df['longitude'].between(bbox.lon_min, bbox.lon_max) &
        df['latitude'].between(bbox.lat_min, bbox.lat_max)
    ]

def time_filter(df, years):
    cutoff = pd.Timestamp.now() - pd.Timedelta(days=years * 365)
    return df[df['date'] >= cutoff]

def incois_filter(df):
    return df[df['institution'] == 'IN']

# V1: Profiles in BoB, INCOIS, last 5y
v1_sub = incois_filter(time_filter(spatial_filter(df, bob), 5))
v1 = len(v1_sub)
print(f"V-Q1 INCOIS profiles in BoB, last 5y:     {v1}  (app: {results['Q1_profiles']})", 
      "✓" if v1 == results['Q1_profiles'] else "✗ MISMATCH")

# V2: Parameters by INCOIS in IO
v2_sub = incois_filter(spatial_filter(df, io_box))
v2_params = (
    v2_sub['parameters'].str.split(r'\s+').explode()
    .value_counts()
)
app_params = set(results['Q2_params']['parameter'].tolist()) if 'parameter' in results['Q2_params'].columns else set()
v2_param_set = set(v2_params.index.tolist())
print(f"V-Q2 INCOIS params in IO:                  {len(v2_param_set)} params (app: {len(app_params)})",
      "✓" if v2_param_set == app_params else "✗ MISMATCH")

# V3: Floats by year in BoB, INCOIS, all time
v3_sub = incois_filter(spatial_filter(df, bob))
v3_sub_dated = v3_sub[v3_sub['date'].notna()].copy()
v3_sub_dated['year'] = v3_sub_dated['date'].dt.year
v3 = v3_sub_dated.groupby('year')['platform_number'].nunique()
app_total_3 = results['Q3_by_year']['float_count'].sum()
v3_total = v3.sum()
print(f"V-Q3 INCOIS floats in BoB by year total:   {v3_total}  (app total: {app_total_3})",
      "✓" if v3_total == app_total_3 else "✗ MISMATCH")

# V4: INCOIS floats with DOXY in Arabian Sea
v4_sub = incois_filter(spatial_filter(df, arabian))
v4_doxy = v4_sub[v4_sub['parameters'].str.contains('DOXY', case=False, na=False)]
v4 = v4_doxy['platform_number'].nunique()
print(f"V-Q4 INCOIS DOXY floats in Arabian Sea:    {v4}  (app: {results['Q4_doxy_floats']})",
      "✓" if v4 == results['Q4_doxy_floats'] else "✗ MISMATCH")

# V5: INCOIS profiles in IO, last 10y, by year (check total)
v5_sub = incois_filter(time_filter(spatial_filter(df, io_box), 10))
v5_sub_dated = v5_sub[v5_sub['date'].notna()].copy()
v5_sub_dated['year'] = v5_sub_dated['date'].dt.year
v5_total = len(v5_sub_dated)
app_total_5 = results['Q5_by_year']['profile_count'].sum()
print(f"V-Q5 INCOIS profiles in IO, last 10y:      {v5_total}  (app: {app_total_5})",
      "✓" if v5_total == app_total_5 else "✗ MISMATCH")

# V6: Compare INCOIS vs others in BoB, last 3y, profiles
v6_sub = time_filter(spatial_filter(df, bob), 3)
v6_incois = len(incois_filter(v6_sub))
v6_others = len(v6_sub[v6_sub['institution'] != 'IN'])
app_incois_6 = results['Q6_compare'].loc[results['Q6_compare']['group'] == 'IN', 'profile_count'].iloc[0]
app_others_6 = results['Q6_compare'].loc[results['Q6_compare']['group'] == 'other_dacs', 'profile_count'].iloc[0]
print(f"V-Q6 BoB 3y — INCOIS profiles:             {v6_incois}  (app: {app_incois_6})",
      "✓" if v6_incois == app_incois_6 else "✗ MISMATCH")
print(f"V-Q6 BoB 3y — Other DAC profiles:          {v6_others}  (app: {app_others_6})",
      "✓" if v6_others == app_others_6 else "✗ MISMATCH")

print()
print("=" * 70)
print("ALL VERIFICATIONS COMPLETE")
print("=" * 70)
