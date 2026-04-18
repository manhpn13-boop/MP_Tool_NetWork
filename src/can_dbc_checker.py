from __future__ import annotations

import argparse
from pathlib import Path

from can_checker_core import (
    AnalysisResult,
    auto_map_channels,
    export_reports,
    load_dbc_map,
    summary_lines,
    analyze_with_dbc_map,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Read CAN BLF logs and validate them against one or more DBC files."
    )
    parser.add_argument("--blf", required=True, type=Path, help="Path to BLF log file.")
    parser.add_argument(
        "--dbc",
        action="append",
        nargs=2,
        metavar=("BUS_NAME", "DBC_PATH"),
        required=True,
        help="Map a bus name to a DBC file. Example: --dbc PT .\\pt.dbc",
    )
    parser.add_argument(
        "--report-dir",
        type=Path,
        help="Optional output folder for CSV reports.",
    )
    parser.add_argument(
        "--exclude-extended",
        action="store_true",
        help="Ignore extended CAN IDs during analysis.",
    )
    return parser.parse_args()


def normalize_dbc_args(entries: list[list[str]]) -> dict[str, Path]:
    return {bus_name: Path(path) for bus_name, path in entries}


def print_result(result: AnalysisResult) -> None:
    print("CAN BLF DBC CHECK SUMMARY")
    for line in summary_lines(result):
        print(line)
    print("")
    print("CHANNEL MAPPING")
    for row in result.channel_mappings:
        print(
            f"CH{row.raw_channel} -> {row.bus_name} "
            f"(score={row.score}, unique_ids={row.unique_ids})"
        )


def main() -> int:
    args = parse_args()

    if not args.blf.exists():
        raise SystemExit(f"BLF file not found: {args.blf}")

    dbc_paths = normalize_dbc_args(args.dbc)
    missing = [f"{bus_name}: {path}" for bus_name, path in dbc_paths.items() if not path.exists()]
    if missing:
        raise SystemExit("Missing DBC files:\n" + "\n".join(missing))

    databases = load_dbc_map(dbc_paths)
    mappings = auto_map_channels(args.blf, databases)
    result = analyze_with_dbc_map(
        blf_path=args.blf,
        databases=databases,
        channel_mappings=mappings,
        include_extended=not args.exclude_extended,
    )
    print_result(result)

    if args.report_dir:
        created = export_reports(result, args.report_dir)
        print("")
        print("REPORT FILES")
        for path in created:
            print(path)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
