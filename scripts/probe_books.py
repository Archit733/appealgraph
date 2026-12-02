"""
Find every surviving Insurance Ombudsman synopsis book on cioins.co.in.

The awards archive page now redirects to the homepage, but the old PDF books are
still served at their original addresses. This script tries each numbered filename
and keeps only real PDFs (the site answers missing files with the homepage, not a 404).

Usage (run on your own machine; takes 5-10 minutes):
    python3 scripts/probe_books.py
Output:
    data/pdf_urls.csv  -> then run: python3 scripts/download_books.py download
"""

import csv
import time
from pathlib import Path

import requests

FOLDERS = ["mediclaim", "groupmediclaim", "overseasmediclaim"]
NAMES = [
    "Mediclaim-Book{n}.pdf", "GroupMediclaim-Book{n}.pdf", "OverseasMediclaim-Book{n}.pdf",
    "Individual Mediclaim -Gen{n}.pdf", "Individual Mediclaim-Gen{n}.pdf",
    "Group Mediclaim -Gen{n}.pdf", "Group Mediclaim-Gen{n}.pdf",
]


def main():
    s = requests.Session()
    s.headers["User-Agent"] = "Mozilla/5.0 (academic research; Plaksha University)"
    found = []
    for folder in FOLDERS:
        for pat in NAMES:
            misses = 0
            for n in range(1, 61):
                url = f"https://cioins.co.in/GIC/{folder}/" + pat.format(n=n).replace(" ", "%20")
                try:
                    r = s.get(url, stream=True, timeout=30, allow_redirects=True)
                    ok = r.status_code == 200 and r.raw.read(5).startswith(b"%PDF")
                    r.close()
                except requests.RequestException:
                    ok = False
                if ok:
                    found.append(url)
                    misses = 0
                    print("FOUND", url)
                else:
                    misses += 1
                    if misses >= 15 and n > 25:
                        break
                time.sleep(0.3)  # polite rate limit

    Path("data").mkdir(exist_ok=True)
    with open("data/pdf_urls.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["url", "dropdown_path", "looks_health"])
        for u in found:
            w.writerow([u, "probe", True])
    print(f"\n{len(found)} PDFs found -> data/pdf_urls.csv")


if __name__ == "__main__":
    main()
