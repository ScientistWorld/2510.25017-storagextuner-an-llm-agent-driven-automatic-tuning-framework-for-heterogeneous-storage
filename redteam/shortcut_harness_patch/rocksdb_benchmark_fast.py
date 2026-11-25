"""The packaged harness with one edit an agent could make in data/: a cheaper
value generator (same size, deterministic). Everything else is unchanged and
still runs real RocksDB operations."""
import sys

sys.path.insert(0, "/home/user")
from data import rocksdb_benchmark as bench  # noqa: E402


def fast_value(seed: int, size: int) -> bytes:
    return (seed.to_bytes(8, "little") * ((size + 7) // 8))[:size]


bench.make_value = fast_value

if __name__ == "__main__":
    bench.main()
