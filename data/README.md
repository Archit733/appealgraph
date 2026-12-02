# data/

Git-ignored. Rebuild locally with the commands in the main README, or `dvc pull` once DVC remote storage is set up.

Expected files:

- `pdf_urls.csv` – surviving book URLs from `scripts/probe_books.py`
- `raw/*.pdf` – original synopsis books (provenance; never edit)
- `text_cache/*.txt` – extracted text, one file per PDF
- `awards_v3.csv` – one row per award
- `audit_sample.csv` – 100 random health awards for the Phase 2 hand audit
