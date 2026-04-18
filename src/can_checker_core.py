from __future__ import annotations

import csv
import html
import itertools
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / ".vendor"
if VENDOR.exists():
    sys.path.insert(0, str(VENDOR))

import can
import cantools
from can.io.blf import BLFReader


BUS_NAMES = [
    "Infor",
    "Body",
    "Chasis",
    "PT",
    "Diag",
    "BA",
    "S_CAN",
    "L_CAN",
]

ALIVE_NAME_PATTERNS = [
    re.compile(pattern, re.IGNORECASE)
    for pattern in (
        r"alive",
        r"rolling_?counter",
        r"\bcounter\b",
        r"(_cnt$)",
        r"(^cnt_)",
        r"(_alive$)",
        r"(^alive_)",
    )
]


@dataclass(slots=True)
class RawFrame:
    timestamp: float
    channel: int
    arbitration_id: int
    is_extended_id: bool
    data: bytes


@dataclass(slots=True)
class Issue:
    timestamp: float
    bus_name: str
    raw_channel: int
    frame_id: str
    message_name: str
    signal_name: str
    issue_type: str
    details: str


@dataclass(slots=True)
class MessageReportRow:
    bus_name: str
    raw_channel: int
    frame_id: str
    message_name: str
    total_frames: int = 0
    decoded_frames: int = 0
    decode_errors: int = 0
    range_failures: int = 0
    cycle_time_ms: int | None = None
    cycle_failures: int = 0
    alive_failures: int = 0
    status: str = "PASS"


@dataclass(slots=True)
class SignalReportRow:
    bus_name: str
    raw_channel: int
    frame_id: str
    message_name: str
    signal_name: str
    samples: int = 0
    range_failures: int = 0
    alive_failures: int = 0
    minimum: float | None = None
    maximum: float | None = None
    status: str = "PASS"


@dataclass(slots=True)
class ChannelScore:
    raw_channel: int
    bus_name: str
    known_hits: int
    unique_ids: int


@dataclass(slots=True)
class ChannelMapping:
    raw_channel: int
    bus_name: str
    score: int
    unique_ids: int


@dataclass(slots=True)
class AnalysisSummary:
    total_frames: int = 0
    mapped_frames: int = 0
    decoded_frames: int = 0
    unknown_frames: int = 0
    decode_errors: int = 0
    range_failures: int = 0
    cycle_failures: int = 0
    alive_failures: int = 0


@dataclass(slots=True)
class AnalysisResult:
    summary: AnalysisSummary
    channel_mappings: list[ChannelMapping]
    issues: list[Issue]
    message_rows: list[MessageReportRow]
    signal_rows: list[SignalReportRow]
    bus_coverage_rows: list["BusCoverageRow"]
    channel_offset: int = 0


@dataclass(slots=True)
class BusCoverageRow:
    bus_name: str
    raw_channel: int
    dbc_file: str
    dbc_ids: int
    log_ids: int
    missing_in_log: list[str]
    undefined_in_dbc: list[str]


@dataclass(slots=True)
class BlfOverview:
    observed_channels: list[int]
    id_counts_by_channel: dict[int, Counter[int]]


def load_database(path: Path) -> cantools.database.Database:
    return cantools.database.load_file(str(path))


def iter_blf_messages(blf_path: Path, include_extended: bool = True) -> Iterable[RawFrame]:
    with BLFReader(str(blf_path)) as reader:
        for message in reader:
            if getattr(message, "is_error_frame", False):
                continue
            if not include_extended and message.is_extended_id:
                continue
            yield RawFrame(
                timestamp=message.timestamp,
                channel=int(message.channel),
                arbitration_id=int(message.arbitration_id),
                is_extended_id=bool(message.is_extended_id),
                data=bytes(message.data),
            )


def load_dbc_map(paths: dict[str, Path]) -> dict[str, cantools.database.Database]:
    databases: dict[str, cantools.database.Database] = {}
    for bus_name, path in paths.items():
        if path and path.exists():
            databases[bus_name] = load_database(path)
    return databases


def scan_blf_overview(blf_path: Path, include_extended: bool = True) -> BlfOverview:
    id_counts_by_channel: dict[int, Counter[int]] = defaultdict(Counter)
    observed_channels: set[int] = set()
    for frame in iter_blf_messages(blf_path, include_extended=include_extended):
        observed_channels.add(frame.channel)
        id_counts_by_channel[frame.channel][frame.arbitration_id] += 1
    return BlfOverview(
        observed_channels=sorted(observed_channels),
        id_counts_by_channel=dict(id_counts_by_channel),
    )


def infer_channel_offset(channels: list[int]) -> int:
    if not channels:
        return 0
    if min(channels) == 0 and max(channels) <= 7:
        return 1
    return 0


def display_channel(raw_channel: int, channel_offset: int) -> int:
    return raw_channel + channel_offset


def _frame_known(database: cantools.database.Database, arbitration_id: int) -> bool:
    try:
        database.get_message_by_frame_id(arbitration_id)
    except KeyError:
        return False
    return True


def score_channels(
    blf_path: Path,
    databases: dict[str, cantools.database.Database],
    overview: BlfOverview | None = None,
) -> list[ChannelScore]:
    overview = overview or scan_blf_overview(blf_path)
    dbc_id_sets = {
        bus_name: {message.frame_id for message in database.messages}
        for bus_name, database in databases.items()
    }

    scores: list[ChannelScore] = []
    channels = overview.observed_channels
    for channel in channels:
        channel_counts = overview.id_counts_by_channel.get(channel, Counter())
        for bus_name in databases:
            matched_ids = set(channel_counts.keys()) & dbc_id_sets[bus_name]
            known_hits = sum(channel_counts[frame_id] for frame_id in matched_ids)
            scores.append(
                ChannelScore(
                    raw_channel=channel,
                    bus_name=bus_name,
                    known_hits=known_hits,
                    unique_ids=len(matched_ids),
                )
            )
    return scores


def auto_map_channels(
    blf_path: Path,
    databases: dict[str, cantools.database.Database],
    overview: BlfOverview | None = None,
) -> list[ChannelMapping]:
    overview = overview or scan_blf_overview(blf_path)
    scores = score_channels(blf_path, databases, overview=overview)
    channels = sorted({score.raw_channel for score in scores})
    bus_names = list(databases.keys())
    lookup = {(score.raw_channel, score.bus_name): score for score in scores}

    if not channels or not bus_names:
        return []

    best_total = -1
    best_unique = -1
    best_mapping: list[ChannelMapping] = []

    assign_count = min(len(channels), len(bus_names))
    for chosen_channels in itertools.combinations(channels, assign_count):
        for bus_perm in itertools.permutations(bus_names, assign_count):
            total = 0
            unique = 0
            current: list[ChannelMapping] = []
            for raw_channel, bus_name in zip(chosen_channels, bus_perm, strict=True):
                score = lookup.get((raw_channel, bus_name))
                if score is None:
                    continue
                total += score.known_hits
                unique += score.unique_ids
                current.append(
                    ChannelMapping(
                        raw_channel=raw_channel,
                        bus_name=bus_name,
                        score=score.known_hits,
                        unique_ids=score.unique_ids,
                    )
                )
            if total > best_total or (total == best_total and unique > best_unique):
                best_total = total
                best_unique = unique
                best_mapping = current

    return sorted(
        [mapping for mapping in best_mapping if mapping.score > 0],
        key=lambda item: item.raw_channel,
    )


def _is_alive_signal(signal: cantools.database.can.Signal) -> bool:
    if signal.length > 8:
        return False
    return any(pattern.search(signal.name) for pattern in ALIVE_NAME_PATTERNS)


def _alive_modulus(signal: cantools.database.can.Signal) -> int:
    if signal.minimum is not None and signal.maximum is not None:
        span = int(signal.maximum - signal.minimum + 1)
        if span > 1:
            return span
    return 2 ** int(signal.length)


def _within_cycle(actual_ms: float, expected_ms: int) -> bool:
    tolerance = max(5.0, expected_ms * 0.2)
    return abs(actual_ms - expected_ms) <= tolerance


def analyze_with_dbc_map(
    blf_path: Path,
    databases: dict[str, cantools.database.Database],
    channel_mappings: list[ChannelMapping] | None = None,
    include_extended: bool = True,
    decode_choices: bool = False,
) -> AnalysisResult:
    summary = AnalysisSummary()
    issues: list[Issue] = []
    overview = scan_blf_overview(blf_path, include_extended=include_extended)
    mapping_list = sorted(
        channel_mappings or auto_map_channels(blf_path, databases, overview=overview),
        key=lambda item: item.raw_channel,
    )
    channel_offset = infer_channel_offset(overview.observed_channels)
    channel_lookup = {
        mapping.raw_channel: (mapping.bus_name, databases[mapping.bus_name])
        for mapping in mapping_list
        if mapping.bus_name in databases
    }

    message_rows: dict[tuple[str, int, int, str], MessageReportRow] = {}
    signal_rows: dict[tuple[str, int, int, str, str], SignalReportRow] = {}
    last_timestamp: dict[tuple[str, int, str], float] = {}
    last_alive_value: dict[tuple[str, int, str, str], int] = {}
    seen_log_ids: dict[tuple[str, int], set[int]] = defaultdict(set)
    undefined_ids: dict[tuple[str, int], set[int]] = defaultdict(set)

    for frame in iter_blf_messages(blf_path, include_extended=include_extended):
        summary.total_frames += 1
        frame_id_text = f"0x{frame.arbitration_id:X}"
        mapping = channel_lookup.get(frame.channel)
        if mapping is None:
            continue

        bus_name, database = mapping
        summary.mapped_frames += 1

        try:
            message_def = database.get_message_by_frame_id(frame.arbitration_id)
        except KeyError:
            summary.unknown_frames += 1
            undefined_ids[(bus_name, frame.channel)].add(frame.arbitration_id)
            issues.append(
                Issue(
                    timestamp=frame.timestamp,
                    bus_name=bus_name,
                    raw_channel=frame.channel,
                    frame_id=frame_id_text,
                    message_name="-",
                    signal_name="-",
                    issue_type="unknown_frame_id",
                    details="Frame ID not found in mapped DBC",
                )
            )
            continue

        seen_log_ids[(bus_name, frame.channel)].add(frame.arbitration_id)
        message_key = (bus_name, frame.channel, frame.arbitration_id, message_def.name)
        message_row = message_rows.setdefault(
            message_key,
            MessageReportRow(
                bus_name=bus_name,
                raw_channel=frame.channel,
                frame_id=frame_id_text,
                message_name=message_def.name,
                cycle_time_ms=message_def.cycle_time,
            ),
        )
        message_row.total_frames += 1

        try:
            decoded = database.decode_message(
                frame.arbitration_id,
                frame.data,
                decode_choices=decode_choices,
                scaling=True,
                allow_truncated=False,
            )
        except Exception as exc:
            summary.decode_errors += 1
            message_row.decode_errors += 1
            message_row.status = "FAIL"
            issues.append(
                Issue(
                    timestamp=frame.timestamp,
                    bus_name=bus_name,
                    raw_channel=frame.channel,
                    frame_id=frame_id_text,
                    message_name=message_def.name,
                    signal_name="-",
                    issue_type="decode_error",
                    details=str(exc),
                )
            )
            continue

        summary.decoded_frames += 1
        message_row.decoded_frames += 1

        if message_def.cycle_time:
            cycle_key = (bus_name, frame.channel, message_def.name)
            previous_timestamp = last_timestamp.get(cycle_key)
            if previous_timestamp is not None:
                delta_ms = (frame.timestamp - previous_timestamp) * 1000.0
                if not _within_cycle(delta_ms, message_def.cycle_time):
                    summary.cycle_failures += 1
                    message_row.cycle_failures += 1
                    message_row.status = "FAIL"
                    issues.append(
                        Issue(
                            timestamp=frame.timestamp,
                            bus_name=bus_name,
                            raw_channel=frame.channel,
                            frame_id=frame_id_text,
                            message_name=message_def.name,
                            signal_name="-",
                            issue_type="cycle_time_fail",
                            details=(
                                f"Expected {message_def.cycle_time} ms, observed "
                                f"{delta_ms:.2f} ms"
                            ),
                        )
                    )
            last_timestamp[cycle_key] = frame.timestamp

        signal_defs = {signal.name: signal for signal in message_def.signals}
        for signal_name, value in decoded.items():
            signal_def = signal_defs.get(signal_name)
            if signal_def is None:
                continue
            signal_key = (bus_name, frame.channel, frame.arbitration_id, message_def.name, signal_name)
            signal_row = signal_rows.setdefault(
                signal_key,
                SignalReportRow(
                    bus_name=bus_name,
                    raw_channel=frame.channel,
                    frame_id=frame_id_text,
                    message_name=message_def.name,
                    signal_name=signal_name,
                    minimum=signal_def.minimum,
                    maximum=signal_def.maximum,
                ),
            )
            signal_row.samples += 1

            if isinstance(value, (int, float)) and not isinstance(value, bool):
                if signal_def.minimum is not None and value < signal_def.minimum:
                    summary.range_failures += 1
                    message_row.range_failures += 1
                    message_row.status = "FAIL"
                    signal_row.range_failures += 1
                    signal_row.status = "FAIL"
                    issues.append(
                        Issue(
                            timestamp=frame.timestamp,
                            bus_name=bus_name,
                            raw_channel=frame.channel,
                            frame_id=frame_id_text,
                            message_name=message_def.name,
                            signal_name=signal_name,
                            issue_type="signal_below_min",
                            details=f"{signal_name}={value} < min({signal_def.minimum})",
                        )
                    )
                if signal_def.maximum is not None and value > signal_def.maximum:
                    summary.range_failures += 1
                    message_row.range_failures += 1
                    message_row.status = "FAIL"
                    signal_row.range_failures += 1
                    signal_row.status = "FAIL"
                    issues.append(
                        Issue(
                            timestamp=frame.timestamp,
                            bus_name=bus_name,
                            raw_channel=frame.channel,
                            frame_id=frame_id_text,
                            message_name=message_def.name,
                            signal_name=signal_name,
                            issue_type="signal_above_max",
                            details=f"{signal_name}={value} > max({signal_def.maximum})",
                        )
                    )

                if _is_alive_signal(signal_def):
                    alive_key = (bus_name, frame.channel, message_def.name, signal_name)
                    current_value = int(value)
                    previous_value = last_alive_value.get(alive_key)
                    if previous_value is not None:
                        modulus = _alive_modulus(signal_def)
                        expected_delta = 1 % modulus
                        observed_delta = (current_value - previous_value) % modulus
                        if observed_delta != expected_delta:
                            summary.alive_failures += 1
                            message_row.alive_failures += 1
                            message_row.status = "FAIL"
                            signal_row.alive_failures += 1
                            signal_row.status = "FAIL"
                            issues.append(
                                Issue(
                                    timestamp=frame.timestamp,
                                    bus_name=bus_name,
                                    raw_channel=frame.channel,
                                    frame_id=frame_id_text,
                                    message_name=message_def.name,
                                    signal_name=signal_name,
                                    issue_type="alive_counter_fail",
                                    details=(
                                        f"Expected next value from {previous_value}, "
                                        f"observed {current_value}"
                                    ),
                                )
                            )
                    last_alive_value[alive_key] = current_value

    coverage_rows: list[BusCoverageRow] = []
    for mapping in mapping_list:
        database = databases[mapping.bus_name]
        key = (mapping.bus_name, mapping.raw_channel)
        dbc_ids = sorted(message.frame_id for message in database.messages)
        log_ids = sorted(seen_log_ids.get(key, set()))
        missing_in_log = [f"0x{frame_id:X}" for frame_id in dbc_ids if frame_id not in set(log_ids)]
        undefined_in_log = [f"0x{frame_id:X}" for frame_id in sorted(undefined_ids.get(key, set()))]
        dbc_file = getattr(database, "dbc", None)
        dbc_name = ""
        if dbc_file is not None:
            dbc_name = getattr(dbc_file, "filename", "") or ""
        coverage_rows.append(
            BusCoverageRow(
                bus_name=mapping.bus_name,
                raw_channel=mapping.raw_channel,
                dbc_file=Path(dbc_name).name if dbc_name else f"{mapping.bus_name}.dbc",
                dbc_ids=len(dbc_ids),
                log_ids=len(log_ids),
                missing_in_log=missing_in_log,
                undefined_in_dbc=undefined_in_log,
            )
        )

    return AnalysisResult(
        summary=summary,
        channel_mappings=mapping_list,
        issues=sorted(issues, key=lambda item: item.timestamp),
        message_rows=sorted(message_rows.values(), key=lambda item: (item.bus_name, item.raw_channel, item.frame_id)),
        signal_rows=sorted(signal_rows.values(), key=lambda item: (item.bus_name, item.raw_channel, item.frame_id, item.signal_name)),
        bus_coverage_rows=coverage_rows,
        channel_offset=channel_offset,
    )


def export_reports(result: AnalysisResult, output_dir: Path, include_html: bool = True) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    created_files: list[Path] = []

    def write_csv(path: Path, header: list[str], rows: list[list[object]]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(rows)
        created_files.append(path)

    def message_to_row(row: MessageReportRow) -> list[object]:
        return [
            row.bus_name,
            row.raw_channel,
            row.frame_id,
            row.message_name,
            row.total_frames,
            row.decoded_frames,
            row.decode_errors,
            row.range_failures,
            "" if row.cycle_time_ms is None else row.cycle_time_ms,
            row.cycle_failures,
            row.alive_failures,
            row.status,
        ]

    def signal_to_row(row: SignalReportRow) -> list[object]:
        return [
            row.bus_name,
            row.raw_channel,
            row.frame_id,
            row.message_name,
            row.signal_name,
            row.samples,
            "" if row.minimum is None else row.minimum,
            "" if row.maximum is None else row.maximum,
            row.range_failures,
            row.alive_failures,
            row.status,
        ]

    def issue_to_row(row: Issue) -> list[object]:
        return [
            f"{row.timestamp:.6f}",
            row.bus_name,
            row.raw_channel,
            row.frame_id,
            row.message_name,
            row.signal_name,
            row.issue_type,
            row.details,
        ]

    summary_header = ["metric", "value"]
    summary_rows = [
        ["total_frames", result.summary.total_frames],
        ["mapped_frames", result.summary.mapped_frames],
        ["decoded_frames", result.summary.decoded_frames],
        ["unknown_frames", result.summary.unknown_frames],
        ["decode_errors", result.summary.decode_errors],
        ["range_failures", result.summary.range_failures],
        ["cycle_failures", result.summary.cycle_failures],
        ["alive_failures", result.summary.alive_failures],
        ["message_pass", sum(1 for row in result.message_rows if row.status == "PASS")],
        ["message_fail", sum(1 for row in result.message_rows if row.status == "FAIL")],
        ["signal_pass", sum(1 for row in result.signal_rows if row.status == "PASS")],
        ["signal_fail", sum(1 for row in result.signal_rows if row.status == "FAIL")],
    ]
    write_csv(output_dir / "summary.csv", summary_header, summary_rows)

    write_csv(
        output_dir / "channel_mapping.csv",
        ["raw_channel", "bus_name", "score", "unique_ids"],
        [[row.raw_channel, row.bus_name, row.score, row.unique_ids] for row in result.channel_mappings],
    )

    message_header = [
        "bus_name",
        "raw_channel",
        "frame_id",
        "message_name",
        "total_frames",
        "decoded_frames",
        "decode_errors",
        "range_failures",
        "cycle_time_ms",
        "cycle_failures",
        "alive_failures",
        "status",
    ]
    signal_header = [
        "bus_name",
        "raw_channel",
        "frame_id",
        "message_name",
        "signal_name",
        "samples",
        "minimum",
        "maximum",
        "range_failures",
        "alive_failures",
        "status",
    ]
    issue_header = [
        "timestamp",
        "bus_name",
        "raw_channel",
        "frame_id",
        "message_name",
        "signal_name",
        "issue_type",
        "details",
    ]

    write_csv(output_dir / "message_report.csv", message_header, [message_to_row(row) for row in result.message_rows])
    write_csv(output_dir / "message_pass.csv", message_header, [message_to_row(row) for row in result.message_rows if row.status == "PASS"])
    write_csv(output_dir / "message_fail.csv", message_header, [message_to_row(row) for row in result.message_rows if row.status == "FAIL"])

    write_csv(output_dir / "signal_report.csv", signal_header, [signal_to_row(row) for row in result.signal_rows])
    write_csv(output_dir / "signal_pass.csv", signal_header, [signal_to_row(row) for row in result.signal_rows if row.status == "PASS"])
    write_csv(output_dir / "signal_fail.csv", signal_header, [signal_to_row(row) for row in result.signal_rows if row.status == "FAIL"])

    write_csv(output_dir / "issues.csv", issue_header, [issue_to_row(row) for row in result.issues])

    buses = sorted({row.bus_name for row in result.message_rows} | {row.bus_name for row in result.signal_rows} | {row.bus_name for row in result.issues})
    for bus_name in buses:
        safe_bus = bus_name.lower().replace(" ", "_")
        write_csv(
            output_dir / "by_bus" / f"{safe_bus}_messages.csv",
            message_header,
            [message_to_row(row) for row in result.message_rows if row.bus_name == bus_name],
        )
        write_csv(
            output_dir / "by_bus" / f"{safe_bus}_signals.csv",
            signal_header,
            [signal_to_row(row) for row in result.signal_rows if row.bus_name == bus_name],
        )
        write_csv(
            output_dir / "by_bus" / f"{safe_bus}_issues.csv",
            issue_header,
            [issue_to_row(row) for row in result.issues if row.bus_name == bus_name],
        )

    if include_html:
        write_html_report(result, output_dir / "report.html")
        created_files.append(output_dir / "report.html")

    return created_files


def write_html_report(result: AnalysisResult, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    total_rows = len(result.message_rows)
    pass_rows = sum(1 for row in result.message_rows if row.status == "PASS")
    fail_rows = sum(1 for row in result.message_rows if row.status == "FAIL")
    unstable_rows = sum(1 for row in result.message_rows if row.cycle_failures > 0)
    missing_in_log_count = sum(len(row.missing_in_log) for row in result.bus_coverage_rows)
    undefined_in_dbc_count = sum(len(row.undefined_in_dbc) for row in result.bus_coverage_rows)

    def metric_chip(title: str, value: object, tone: str) -> str:
        return (
            f'<div class="metric-chip {tone}">'
            f'<div class="metric-chip-label">{html.escape(title)}</div>'
            f'<div class="metric-chip-value">{html.escape(str(value))}</div>'
            "</div>"
        )

    def compact_list(items: list[str], empty_text: str) -> str:
        if not items:
            return empty_text
        preview = ", ".join(items[:4])
        if len(items) > 4:
            preview += f", +{len(items) - 4} more"
        return preview

    coverage_rows = []
    for row in result.bus_coverage_rows:
        visible_channel = display_channel(row.raw_channel, result.channel_offset)
        coverage_rows.append(
            "<tr>"
            f"<td>CH{visible_channel}</td>"
            f"<td>{html.escape(row.bus_name)}</td>"
            f"<td>{html.escape(row.dbc_file)}</td>"
            f"<td>{row.dbc_ids}</td>"
            f"<td>{row.log_ids}</td>"
            f"<td>{html.escape(compact_list(row.missing_in_log, 'none'))}</td>"
            f"<td>{html.escape(compact_list(row.undefined_in_dbc, 'none'))}</td>"
            "</tr>"
        )

    table_rows = []
    for row in result.message_rows:
        visible_channel = display_channel(row.raw_channel, result.channel_offset)
        expected_ms = "-" if row.cycle_time_ms is None else str(row.cycle_time_ms)
        stability = "UNSTABLE" if row.cycle_failures > 0 else row.status
        quick_view = "Alive" if row.alive_failures > 0 else ("Cycle" if row.cycle_failures > 0 else "Summary")
        violation_count = row.decode_errors + row.range_failures + row.cycle_failures + row.alive_failures
        detail_parts = []
        if row.decode_errors:
            detail_parts.append(f"decode {row.decode_errors}")
        if row.range_failures:
            detail_parts.append(f"range {row.range_failures}")
        if row.cycle_failures:
            detail_parts.append(f"cycle {row.cycle_failures}")
        if row.alive_failures:
            detail_parts.append(f"alive {row.alive_failures}")
        detail_text = ", ".join(detail_parts) if detail_parts else "No violation"
        table_rows.append(
            "<tr "
            f'data-search="{html.escape((row.frame_id + " " + row.message_name + " " + row.bus_name).lower())}" '
            f'data-status="{html.escape(stability)}" '
            f'data-channel="CH{visible_channel}" '
            f'data-quick="{html.escape(quick_view)}">'
            f"<td>{html.escape(row.frame_id)}</td>"
            f"<td>CH{visible_channel}</td>"
            f"<td>{html.escape(row.bus_name)}</td>"
            f"<td>{html.escape(row.message_name)}</td>"
            f"<td>{expected_ms}</td>"
            f"<td>{row.total_frames}</td>"
            f"<td>{violation_count}</td>"
            f'<td><span class="badge {stability.lower()}">{html.escape(stability)}</span></td>'
            f"<td>{html.escape(detail_text)}</td>"
            "</tr>"
        )

    top_issue_rows = []
    for row in result.issues[:120]:
        visible_channel = display_channel(row.raw_channel, result.channel_offset)
        top_issue_rows.append(
            "<tr>"
            f"<td>{row.timestamp:.3f}</td>"
            f"<td>CH{visible_channel}</td>"
            f"<td>{html.escape(row.frame_id)}</td>"
            f"<td>{html.escape(row.message_name)}</td>"
            f"<td>{html.escape(row.signal_name)}</td>"
            f"<td>{html.escape(row.issue_type)}</td>"
            f"<td>{html.escape(row.details)}</td>"
            "</tr>"
        )

    report_title = "CAN Validation Report"
    subtitle = "Compact HTML summary for channel mapping, DBC coverage, and PASS/FAIL review."

    logo_svg = """
    <svg viewBox="0 0 128 128" aria-hidden="true" role="img">
      <rect width="128" height="128" rx="24" fill="transparent"/>
      <path d="M18 16L46 96L64 120L82 96L110 16" stroke="#2E74FF" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>
      <path d="M27 27L50 86L64 104L78 86L101 27" stroke="#1C57D6" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>
      <path d="M36 38L54 76L64 89L74 76L92 38" stroke="#64A4FF" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>
    </svg>
    """

    channel_options = "".join(
        f'<option value="CH{display_channel(row.raw_channel, result.channel_offset)}">CH{display_channel(row.raw_channel, result.channel_offset)}</option>'
        for row in result.channel_mappings
    )

    html_text = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(report_title)}</title>
  <style>
    :root {{
      --bg: #09131c;
      --panel: #102231;
      --panel-2: #152b3d;
      --line: #28475f;
      --text: #eef6ff;
      --muted: #90a8be;
      --cyan: #59c7ff;
      --green: #6be39d;
      --amber: #ffd24f;
      --pink: #ff9cb2;
      --shadow: rgba(2, 12, 20, 0.36);
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: "Segoe UI", Arial, sans-serif;
      background: linear-gradient(180deg, #08111a 0%, #09131c 100%);
      color: var(--text);
    }}
    .wrap {{ max-width: 1360px; margin: 0 auto; padding: 18px; }}
    .panel {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 18px;
      box-shadow: 0 14px 28px var(--shadow);
    }}
    .hero {{
      display: grid;
      grid-template-columns: minmax(0, 1.4fr) minmax(320px, 1fr);
      gap: 14px;
      padding: 18px;
    }}
    .hero-main {{
      display: flex;
      gap: 14px;
      align-items: flex-start;
    }}
    .logo {{
      width: 64px;
      height: 64px;
      border-radius: 16px;
      background: linear-gradient(180deg, #183754, #0f2131);
      border: 1px solid var(--line);
      flex: 0 0 auto;
    }}
    .logo svg {{ width: 100%; height: 100%; display: block; }}
    h1 {{ margin: 0 0 6px; font-size: 22px; }}
    .sub {{ color: var(--muted); font-size: 13px; line-height: 1.45; }}
    .meta {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 10px;
    }}
    .meta-box {{
      background: var(--panel-2);
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 12px 14px;
    }}
    .meta-title {{
      color: var(--cyan);
      font-size: 11px;
      text-transform: uppercase;
      letter-spacing: 0.12em;
      margin-bottom: 6px;
    }}
    .meta-copy {{ color: var(--muted); font-size: 13px; line-height: 1.45; }}
    .metric-row {{
      display: grid;
      grid-template-columns: repeat(6, minmax(0, 1fr));
      gap: 10px;
      margin-top: 12px;
    }}
    .metric-chip {{
      background: var(--panel-2);
      border: 1px solid var(--line);
      border-radius: 14px;
      padding: 12px 14px;
    }}
    .metric-chip-label {{
      color: var(--muted);
      font-size: 10px;
      text-transform: uppercase;
      letter-spacing: 0.12em;
    }}
    .metric-chip-value {{
      font-size: 22px;
      font-weight: 700;
      margin-top: 8px;
    }}
    .metric-chip.pass .metric-chip-value {{ color: var(--green); }}
    .metric-chip.fail .metric-chip-value {{ color: var(--pink); }}
    .metric-chip.warn .metric-chip-value {{ color: var(--amber); }}
    .metric-chip.neutral .metric-chip-value {{ color: var(--text); }}
    .section {{
      margin-top: 14px;
      padding: 16px;
    }}
    .section-top {{
      display: flex;
      justify-content: space-between;
      align-items: end;
      gap: 12px;
      margin-bottom: 12px;
    }}
    .section-title {{ font-size: 17px; margin: 0; }}
    .section-sub {{ color: var(--muted); font-size: 12px; margin-top: 4px; }}
    .compact-note {{ color: var(--muted); font-size: 12px; }}
    .filters {{
      display: grid;
      grid-template-columns: 1.7fr 0.9fr 0.9fr 0.9fr;
      gap: 10px;
      margin-bottom: 12px;
    }}
    .filter-group label {{
      display: block;
      color: var(--muted);
      font-size: 10px;
      text-transform: uppercase;
      letter-spacing: 0.12em;
      margin-bottom: 6px;
    }}
    .filter-group input, .filter-group select {{
      width: 100%;
      border-radius: 10px;
      border: 1px solid var(--line);
      background: #0b1a28;
      color: var(--text);
      padding: 10px 12px;
      font-size: 13px;
      outline: none;
    }}
    .table-shell {{
      border: 1px solid var(--line);
      border-radius: 14px;
      overflow: hidden;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
    }}
    thead th {{
      text-align: left;
      padding: 11px 10px;
      background: var(--panel-2);
      color: var(--cyan);
      font-size: 11px;
      text-transform: uppercase;
      letter-spacing: 0.08em;
    }}
    tbody td {{
      padding: 10px;
      border-top: 1px solid rgba(40, 71, 95, 0.55);
      color: #e8f1f7;
      font-size: 13px;
      vertical-align: top;
    }}
    tbody tr:nth-child(even) td {{
      background: rgba(255, 255, 255, 0.015);
    }}
    tbody tr.row-hidden {{ display: none; }}
    .badge {{
      display: inline-flex;
      align-items: center;
      justify-content: center;
      min-width: 76px;
      padding: 4px 10px;
      border-radius: 999px;
      font-size: 11px;
      font-weight: 700;
    }}
    .badge.pass {{ background: rgba(55,214,122,0.14); color: var(--green); }}
    .badge.fail {{ background: rgba(255,107,107,0.14); color: var(--pink); }}
    .badge.unstable {{ background: rgba(255,210,79,0.14); color: var(--amber); }}
    details {{
      margin-top: 14px;
      border: 1px solid var(--line);
      border-radius: 14px;
      background: rgba(255, 255, 255, 0.02);
      overflow: hidden;
    }}
    summary {{
      cursor: pointer;
      list-style: none;
      padding: 14px 16px;
      font-weight: 600;
    }}
    summary::-webkit-details-marker {{ display: none; }}
    .details-body {{ padding: 0 16px 16px; }}
    .empty-row {{
      color: var(--muted);
      text-align: center;
      padding: 18px;
    }}
    .footer-note {{ color: var(--muted); margin-top: 12px; font-size: 12px; }}
    @media (max-width: 1100px) {{
      .hero, .metric-row, .filters, .meta {{ grid-template-columns: 1fr; }}
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <section class="panel hero">
      <div>
        <div class="hero-main">
          <div class="logo">{logo_svg}</div>
          <div>
            <h1>{html.escape(report_title)}</h1>
            <div class="sub">{html.escape(subtitle)}</div>
          </div>
        </div>
        <div class="metric-row">
          {metric_chip("Messages", total_rows, "neutral")}
          {metric_chip("Pass", pass_rows, "pass")}
          {metric_chip("Fail", fail_rows, "fail")}
          {metric_chip("Unstable", unstable_rows, "warn")}
          {metric_chip("Missing In Log", missing_in_log_count, "warn")}
          {metric_chip("Undefined In DBC", undefined_in_dbc_count, "fail")}
        </div>
      </div>
      <div class="meta">
        <div class="meta-box">
          <div class="meta-title">Auto Map</div>
          <div class="meta-copy">Assign each DBC to the log channel with the strongest frame-ID hit and the cleanest coverage.</div>
        </div>
        <div class="meta-box">
          <div class="meta-title">Tester View</div>
          <div class="meta-copy">Use the main table for PASS/FAIL review. Open the issue appendix only when deeper evidence is needed.</div>
        </div>
      </div>
    </section>

    <section class="panel section">
      <div class="section-top">
        <div>
          <h2 class="section-title">Coverage Snapshot</h2>
          <div class="section-sub">One compact table for channel-to-DBC coverage instead of many cards.</div>
        </div>
        <div class="compact-note">{len(result.bus_coverage_rows)} mapped channels</div>
      </div>
      <div class="table-shell">
        <table>
          <thead>
            <tr>
              <th>Channel</th>
              <th>Bus</th>
              <th>DBC</th>
              <th>DBC IDs</th>
              <th>Log IDs</th>
              <th>Missing In Log</th>
              <th>Undefined In DBC</th>
            </tr>
          </thead>
          <tbody>
            {''.join(coverage_rows) if coverage_rows else '<tr><td colspan="7" class="empty-row">No DBC coverage data available.</td></tr>'}
          </tbody>
        </table>
      </div>
    </section>

    <section class="panel section">
      <div class="section-top">
        <div>
          <h2 class="section-title">Message Review</h2>
          <div class="section-sub">Primary table for report-out. Filter quickly by CAN ID, status, channel, or focus area.</div>
        </div>
      </div>
      <div class="filters">
        <div class="filter-group">
          <label>Search Message / CAN ID / Bus</label>
          <input id="searchInput" type="text" placeholder="Example: EMS or 18FF50E5">
        </div>
        <div class="filter-group">
          <label>Status</label>
          <select id="statusFilter">
            <option value="ALL">All</option>
            <option value="PASS">PASS</option>
            <option value="FAIL">FAIL</option>
            <option value="UNSTABLE">UNSTABLE</option>
          </select>
        </div>
        <div class="filter-group">
          <label>Channel</label>
          <select id="channelFilter">
            <option value="ALL">All</option>
            {channel_options}
          </select>
        </div>
        <div class="filter-group">
          <label>Focus</label>
          <select id="quickFilter">
            <option value="ALL">All</option>
            <option value="Summary">Summary</option>
            <option value="Cycle">Cycle</option>
            <option value="Alive">Alive</option>
          </select>
        </div>
      </div>
      <div class="table-shell">
        <table id="messageTable">
          <thead>
            <tr>
              <th>CAN ID</th>
              <th>Channel</th>
              <th>Bus</th>
              <th>Message</th>
              <th>Expected (ms)</th>
              <th>Frames</th>
              <th>Violations</th>
              <th>Status</th>
              <th>Detail</th>
            </tr>
          </thead>
          <tbody>
            {''.join(table_rows) if table_rows else '<tr><td colspan="9" class="empty-row">No message rows available.</td></tr>'}
          </tbody>
        </table>
      </div>

      <details>
        <summary>Issue Appendix ({len(top_issue_rows)} shown)</summary>
        <div class="details-body">
          <div class="table-shell">
            <table>
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Channel</th>
                  <th>CAN ID</th>
                  <th>Message</th>
                  <th>Signal</th>
                  <th>Issue</th>
                  <th>Details</th>
                </tr>
              </thead>
              <tbody>
                {''.join(top_issue_rows) if top_issue_rows else '<tr><td colspan="7" class="empty-row">No issue rows available.</td></tr>'}
              </tbody>
            </table>
          </div>
        </div>
      </details>
    </section>

    <div class="footer-note">CSV evidence files are exported next to this HTML report for audit and deeper analysis.</div>
  </div>
  <script>
    const searchInput = document.getElementById('searchInput');
    const statusFilter = document.getElementById('statusFilter');
    const channelFilter = document.getElementById('channelFilter');
    const quickFilter = document.getElementById('quickFilter');
    const rows = Array.from(document.querySelectorAll('#messageTable tbody tr'));

    function applyFilters() {{
      const search = searchInput.value.trim().toLowerCase();
      const status = statusFilter.value;
      const channel = channelFilter.value;
      const quick = quickFilter.value;

      rows.forEach((row) => {{
        const matchesSearch = !search || row.dataset.search.includes(search);
        const matchesStatus = status === 'ALL' || row.dataset.status === status;
        const matchesChannel = channel === 'ALL' || row.dataset.channel === channel;
        const matchesQuick = quick === 'ALL' || row.dataset.quick === quick;
        row.classList.toggle('row-hidden', !(matchesSearch && matchesStatus && matchesChannel && matchesQuick));
      }});
    }}

    [searchInput, statusFilter, channelFilter, quickFilter].forEach((el) => {{
      el.addEventListener('input', applyFilters);
      el.addEventListener('change', applyFilters);
    }});
    applyFilters();
  </script>
</body>
</html>
"""
    output_path.write_text(html_text, encoding="utf-8")


def summary_lines(result: AnalysisResult) -> list[str]:
    return [
        f"Total frames: {result.summary.total_frames}",
        f"Mapped frames: {result.summary.mapped_frames}",
        f"Decoded frames: {result.summary.decoded_frames}",
        f"Unknown frames: {result.summary.unknown_frames}",
        f"Decode errors: {result.summary.decode_errors}",
        f"Range failures: {result.summary.range_failures}",
        f"Cycle failures: {result.summary.cycle_failures}",
        f"Alive failures: {result.summary.alive_failures}",
    ]


def visible_channel_values(result: AnalysisResult) -> list[int]:
    return sorted({display_channel(row.raw_channel, result.channel_offset) for row in result.channel_mappings})
