# data/

**Private. Never commit anything here except this file and the `*.dvc` receipt files.** Award text contains real names.

The data is versioned with DVC. The store is a private Google Drive folder (`AppealGraph-private/dvc-store`) shared only within the team.

## Get the data

1. Install Google Drive for desktop and add the shared folder `AppealGraph-private` to My Drive.
2. Copy the PDFs: put the 48 files from `AppealGraph-private/raw_pdfs/` into `data/raw/`. (Or re-download them with `scripts/download_books.py`.)
3. From the repo root:

```bash
pip install -r requirements-dev.txt
dvc remote add --local -d gdrive "<your Google Drive path>/My Drive/AppealGraph-private/dvc-store"
dvc pull
```

## What is here

| Path | What it is | Tracked by DVC |
|---|---|---|
| `raw/*.pdf` | The 48 original synopsis books (never edit) | **No:** kept as a plain folder, `AppealGraph-private/raw_pdfs/` (see below) |
| `awards_v3.csv` | Dataset v1: one row per award, from `scripts/parse_synopses.py` | Yes |
| `awards_v4.csv` | **Dataset v2 (current):** v1 plus checked labels, from `scripts/build_dataset_v2.py` | Yes |
| `audit/` | Hand-label sheets, local-AI labels and the shared final answers | Yes |
| `audit_sample.csv` | The 100 awards picked for the Phase 2 hand audit | No (rebuilt by the parser) |
| `text_cache/*.txt` | Text pulled from each PDF | No (rebuilt from the PDFs) |
| `pdf_urls.csv` | Book URLs found by `scripts/probe_books.py` | No (rebuilt) |

See `docs/datasheet.md` for every column and `docs/labelling_guide.md` for how labels are made.

## After changing tracked data

```bash
dvc add data/awards_v4.csv     # or whichever tracked path changed
dvc push
```

Then commit the changed `.dvc` file.

## Why the PDFs are not in DVC

DVC stores each file under a code name with no file type. The Google Drive app recognised the PDFs and added `.pdf` to their names on Google's side, so `dvc pull` could not find them. The Mac still showed the old names, so the problem only showed up on another computer. The PDFs never change and are public, so they now live as a plain folder. Labels and datasets (CSV files) were not renamed and stay in DVC.

**Don't add new binary files (PDF, images, zip, Excel) to DVC while the store goes through the Google Drive app.**
