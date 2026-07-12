# Argo NL Query

Natural-language query pipeline for Indian Ocean BGC-Argo index metadata. Ask questions in English, get structured answers with auto-generated charts.

## What it does

Users ask questions like:

> "Last five years, from INCOIS, the number of floats in Bay of Bengal, and count of other DAC floats"


## Open Items

- Exact INCOIS operational bounding box (needs official coordinates)
- Column name verification once real index is loaded (institution vs institution_code)
- v2: `avg_value` metric requiring on-demand `argopy.DataFetcher` calls
- v2: Web UI frontend
