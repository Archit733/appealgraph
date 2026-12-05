"""
Phase 4: turn the facts part of each 2004-12 award into meaning numbers (embeddings), using a local model only.

Usage (from the repo root):
    python3 scripts/embed_facts.py   # -> data/reference/embeddings_nomic.npz (refuses to overwrite)

Uses nomic-embed-text through Ollama on this laptop (search.ollama_embedder refuses anything else). Only awards from
2004-12 that were split into facts and decision are embedded; the test years are never read. Only the facts part is
sent. The file holds numbers keyed by text_sha1, no text, but it stays in data/ with the rest of the data.
Prints counts only.
"""

import importlib.util
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).parents[1]
OUT = Path("data/reference/embeddings_nomic.npz")
MODEL = "nomic-embed-text"


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load(ROOT / "src" / "appealgraph" / "search.py", "search")
lc = load(ROOT / "scripts" / "leakage_checks.py", "leakage_checks")


def main():
    if OUT.exists():
        raise SystemExit(f"Stopped: {OUT} already exists, not overwriting")
    awards = lc.load()
    dev = awards[awards["group"].isin(["train", "val"]) & lc.is_split(awards)]
    embed = s.ollama_embedder(MODEL)
    t = time.time()
    vectors = np.asarray(embed(dev[s.FACTS].tolist()), dtype=np.float32)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(OUT, text_sha1=dev["text_sha1"].to_numpy(), vectors=vectors, model=MODEL)
    print(f"{OUT}: {len(dev)} awards (2004-12), {vectors.shape[1]} numbers each, in {time.time() - t:.0f} s")


if __name__ == "__main__":
    main()
