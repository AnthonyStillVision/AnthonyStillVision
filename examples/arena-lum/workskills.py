"""Produce repeatable, local work products from customer-supplied files."""

import argparse
import csv
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import re


FILE_LIMIT = 256 * 1024
MAX_CSV_COLUMNS = 256


def read_source(path):
    with Path(path).open("rb") as source:
        raw = source.read(FILE_LIMIT + 1)
    if not raw or len(raw) > FILE_LIMIT or b"\0" in raw:
        raise ValueError("Use a nonempty UTF-8 text file of at most 256 KiB.")
    text = raw.decode("utf-8-sig")
    if not text:
        raise ValueError("Input contains a UTF-8 marker but no text.")
    return text, hashlib.sha256(raw).hexdigest()


def csv_cleanup(text, *, trim=False, drop_duplicates=False, key=None):
    source = csv.reader(io.StringIO(text, newline=""), strict=True)
    header = next(source, [])
    if trim:
        header = [name.strip() for name in header]
    if (not header or len(header) > MAX_CSV_COLUMNS or any(not name.strip() for name in header)
            or len(header) != len(set(header))):
        raise ValueError("CSV must have 1-256 unique, non-blank column names.")
    if key is not None and key not in header:
        raise ValueError("The selected key column is absent from the CSV header.")
    key_index = header.index(key) if key is not None else None

    output = io.StringIO(newline="")
    writer = csv.writer(output, lineterminator="\r\n")
    writer.writerow(header)
    seen, frequencies = set(), Counter()
    input_rows = output_rows = duplicates = trimmed_cells = blank_keys = 0

    for row in source:
        if len(row) != len(header):
            raise ValueError(f"CSV record ending on line {source.line_num} has the wrong number of fields.")
        input_rows += 1
        if trim:
            normalized = [cell.strip() for cell in row]
            trimmed_cells += sum(old != new for old, new in zip(row, normalized))
            row = normalized
        row_key = tuple(row)
        duplicate = row_key in seen
        duplicates += duplicate
        seen.add(row_key)
        if drop_duplicates and duplicate:
            continue
        if key_index is not None:
            value = row[key_index]
            if value:
                frequencies[value] += 1
            else:
                blank_keys += 1
        writer.writerow(row)
        output_rows += 1

    return output.getvalue(), {
        "input_rows": input_rows,
        "output_rows": output_rows,
        "duplicate_rows_seen": duplicates,
        "duplicate_rows_removed": input_rows - output_rows,
        "trimmed_cells": trimmed_cells,
        "blank_output_keys": blank_keys if key_index is not None else None,
        "nonunique_output_keys": sum(count > 1 for count in frequencies.values()) if key_index is not None else None,
    }


def document_qa(text, maximum):
    """Report reproducible plain-text issues without quoting source text."""
    lines = text.splitlines()
    findings = []
    totals = Counter()

    def add(number, rule):
        totals[rule] += 1
        if len(findings) < 250:
            findings.append({"line": number, "rule": rule})

    previous = None
    for number, line in enumerate(lines, start=1):
        if len(line) > maximum:
            add(number, "line_length")
        if re.search(r"\b(?:TODO|FIXME|TBD)\b", line):
            add(number, "placeholder")
        if line.strip() and line == previous:
            add(number, "adjacent_duplicate")
        if "\t" in line:
            add(number, "tab_character")
        previous = line
    if not text.endswith(("\n", "\r")):
        add(len(lines), "missing_final_line_break")
    return {
        "lines_scanned": len(lines),
        "max_line_length": maximum,
        "total_findings": sum(totals.values()),
        "counts_by_rule": dict(totals),
        "findings": findings,
        "findings_truncated": sum(totals.values()) > len(findings),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    cleanup = commands.add_parser("csv-cleanup", help="Normalize CSV and reconcile every affected row")
    cleanup.add_argument("--trim", action="store_true")
    cleanup.add_argument("--drop-exact-duplicates", action="store_true")
    cleanup.add_argument("--key", help="Audit blank and duplicate keys among output rows")
    document = commands.add_parser("document-qa", help="Create a line-level plain-text QA report")
    document.add_argument("--max-line", type=int, default=120)
    for command in (cleanup, document):
        command.add_argument("input")
        command.add_argument("--output", required=True)
    args = parser.parse_args(argv)

    try:
        source, source_hash = read_source(args.input)
        if args.command == "csv-cleanup":
            artifact, results = csv_cleanup(
                source, trim=args.trim, drop_duplicates=args.drop_exact_duplicates, key=args.key,
            )
        else:
            if not 20 <= args.max_line <= 1000:
                raise ValueError("Use a maximum line length of 20-1,000 characters.")
            results = document_qa(source, args.max_line)
            artifact = json.dumps({"source_sha256": source_hash, **results}, indent=2) + "\n"
        data = artifact.encode("utf-8")
        if len(data) > FILE_LIMIT:
            raise ValueError("Output exceeds the 256 KiB order limit. Split the input into smaller jobs.")
        with Path(args.output).open("xb") as output:
            output.write(data)
        print(json.dumps({
            "output": args.output, "source_sha256": source_hash,
            "output_sha256": hashlib.sha256(data).hexdigest(), **results,
        }, indent=2))
    except (OSError, ValueError, csv.Error) as exc:
        parser.exit(1, f"{exc}\n")
