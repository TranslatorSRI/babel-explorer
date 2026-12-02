"""Time the recursive cross-reference query against a local Concord.parquet.

Runs ``BabelXRefs._get_curie_xrefs_recursive()``, the query behind ``xrefs --recurse``
and ``test_get_curie_xrefs_expanded_includes_original``, and reports its wall time,
peak memory and peak DuckDB spill. It needs no network and does not touch
``data/test``, so it compares DuckDB versions in about a minute each instead of a full
integration run, which downloads Concord.parquet again every time.

Choose the DuckDB version with ``uv run --with``, one version at a time, on an
otherwise idle machine (each run sizes its memory limit at 80% of physical RAM)::

    uv run --with 'duckdb==1.5.6' python scripts/time_recursive_query.py \\
        data/duckdb/Concord.parquet MONDO:0004979
    uv run --with 'duckdb==2.0.1' python scripts/time_recursive_query.py \\
        data/duckdb/Concord.parquet MONDO:0004979

Any ``babel-explorer xrefs`` run downloads Concord.parquet into
``<BABEL_LOCAL_DIR>/duckdb/`` (default ``data/duckdb/``); that copy is the one to pass.

Spill files go to a fresh ``duckdb-spill/`` inside ``--spill-root`` (by default a new
temporary directory beside the Parquet file), which is deleted afterwards. Exits 1 if
the query fails, for instance with DuckDB's ``OutOfMemoryException``.
"""

import argparse
import os
import resource
import shutil
import sys
import tempfile
import threading
import time

import duckdb

from babel_explorer.core.babel_xrefs import BabelXRefs


class LocalDownloader:
    """The two members of ``BabelDownloader`` that the recursive query uses."""

    def __init__(self, concord_parquet: str, local_path: str):
        self.concord_parquet = concord_parquet
        self.local_path = local_path

    def get_downloaded_file(self, dirpath: str) -> str:
        return self.concord_parquet


def directory_size(path: str) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass  # DuckDB deleted it between listing and stat.
    return total


def peak_rss_bytes() -> int:
    # ru_maxrss is in bytes on macOS and in kilobytes on Linux.
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return rss if sys.platform == "darwin" else rss * 1024


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("concord_parquet", help="path to a local Concord.parquet")
    parser.add_argument("curies", nargs="+", help="CURIEs to expand from")
    parser.add_argument(
        "--spill-root",
        help="directory to create duckdb-spill/ in (default: a temporary directory "
        "beside the Parquet file)",
    )
    args = parser.parse_args()

    spill_root = args.spill_root or tempfile.mkdtemp(
        prefix="time-recursive-query-",
        dir=os.path.dirname(os.path.abspath(args.concord_parquet)),
    )
    spill_dir = os.path.join(spill_root, "duckdb-spill")

    peak_spill = 0
    done = threading.Event()

    def sample_spill():
        nonlocal peak_spill
        while not done.wait(1):
            peak_spill = max(peak_spill, directory_size(spill_dir))

    print(f"duckdb {duckdb.__version__}, CURIEs: {' '.join(args.curies)}", flush=True)
    sampler = threading.Thread(target=sample_spill, daemon=True)
    sampler.start()
    start = time.monotonic()
    failure = None
    try:
        xrefs = BabelXRefs(
            LocalDownloader(args.concord_parquet, spill_root)
        )._get_curie_xrefs_recursive(args.curies)
    except duckdb.Error as e:
        failure = e
    elapsed = time.monotonic() - start
    done.set()
    sampler.join()
    peak_spill = max(peak_spill, directory_size(spill_dir))
    shutil.rmtree(spill_dir, ignore_errors=True)
    if not args.spill_root:
        shutil.rmtree(spill_root, ignore_errors=True)

    if failure is not None:
        print(f"FAILED: {type(failure).__name__}: {failure}")
    else:
        print(f"result: {len(xrefs)} cross-references")
    print(f"wall time: {elapsed:.1f} s")
    print(f"peak memory (RSS): {peak_rss_bytes() / 2**30:.1f} GiB")
    print(f"peak spill: {peak_spill / 2**30:.2f} GiB (sampled every second)")
    return 1 if failure is not None else 0


if __name__ == "__main__":
    sys.exit(main())
