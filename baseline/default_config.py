"""Default-configuration baseline: keeps the engine's out-of-the-box options.

It runs no trial; the evaluator scores the default configuration it already
measured for the task.
"""

from __future__ import annotations

import argparse


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task", required=True)
    parser.parse_args()


if __name__ == "__main__":
    main()
