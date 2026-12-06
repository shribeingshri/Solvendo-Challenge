# Problem B — Datasets Directory

## 1. Where to Upload Original Datasets

Upload all original Problem B datasets, input files, sample keys, and any official Solvendo format-checker scripts directly into:

```text
problemB/datasets/raw/
```

## 2. Accepted / Expected File Formats

Place the exact files distributed with the official Problem B assignment package here (such as `.csv`, `.tsv`, `.json`, `.jsonl`, `.parquet`, `.txt`, or official `.py` checker scripts, depending on the Problem B specification).

## 3. Dataset Handling Rules

- **Do not modify or overwrite original files**: Treat everything in `raw/` as read-only ground truth inputs.
- **Preserve original filenames**: Keep the exact filenames provided in the Problem B package unless there is an explicit, documented reason to rename them.
- **Keep derived data separate**: Any cleaned, normalized, or transformed intermediate datasets generated later by code belong in `problemB/datasets/processed/`, never in `raw/`.
