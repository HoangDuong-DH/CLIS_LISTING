from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any


SCHEMA_VERSION = "1.0.0"
STAGE_ORDER = {
    "R0_READY": 0,
    "R1_TRUTH": 1,
    "R2_TEXT_IDENTITY": 2,
    "R3_INTENT": 3,
    "R4_AESTHETIC": 4,
    "R5_SET_EXPORT": 5,
}
SEVERITY_ORDER = {"BLOCKER": 0, "MAJOR": 1, "MINOR": 2, "WISH": 3}
ALLOWED_REMEDIES = {"HOLD", "RENDER", "FRONT_SWAP", "TYPESET", "PASS", "BACKLOG", "NOT_POSTABLE"}
HUMAN_GATE_REMEDIES = {"HOLD", "FRONT_SWAP", "TYPESET", "NOT_POSTABLE"}
REQUIRED_REASON_CODES = (
    "R0_READY.CONTRACT.MISSING_INPUTS",
    "R1.TRUTH.PRODUCT_COUNT",
    "R1.TRUTH.COMPLIANCE_CEILING",
    "R1.TRUTH.SOURCE_FIDELITY",
    "R2.TEXT_IDENTITY.TEXT_MISMATCH",
    "R3.INTENT.MISLOCKED_INTENT",
    "R4.AESTHETIC.HUMAN_REALISM",
    "R4.AESTHETIC.COMPOSITION",
    "R4.AESTHETIC.STYLE",
    "R4.AESTHETIC.TIER3_WISH",
    "R5.SET_EXPORT.ROLE_MAPPING",
    "R5.SET_EXPORT.EXPORT_READY",
)


def _load_reason_code_index(rubric: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {
        item["reason_code"]: item
        for item in rubric.get("reason_codes", [])
        if isinstance(item, dict) and "reason_code" in item
    }


def validate_rubric(rubric: dict[str, Any]) -> list[str]:
    errors: list[str] = []

    if not isinstance(rubric, dict):
        return ["rubric must be a dict"]

    if rubric.get("schema_version") != SCHEMA_VERSION:
        errors.append("schema_version must be 1.0.0")

    if rubric.get("stages") != list(STAGE_ORDER):
        errors.append("stages must match canonical stage order")

    if rubric.get("severities") != list(SEVERITY_ORDER):
        errors.append("severities must match canonical severity order")

    if rubric.get("remedies") != sorted(ALLOWED_REMEDIES):
        errors.append("remedies must match canonical fixed remedy set")

    reason_codes = rubric.get("reason_codes")
    if not isinstance(reason_codes, list):
        errors.append("reason_codes must be a list")
        return errors

    seen: set[str] = set()
    for index, item in enumerate(reason_codes):
        if not isinstance(item, dict):
            errors.append(f"reason_codes[{index}] must be a dict")
            continue

        reason_code = item.get("reason_code")
        stage = item.get("stage")
        severity = item.get("severity")
        remedy_id = item.get("remedy_id")
        root_lever = item.get("root_lever")

        if not isinstance(reason_code, str) or not reason_code.strip():
            errors.append(f"reason_codes[{index}].reason_code must be a nonempty string")
        elif reason_code in seen:
            errors.append(f"duplicate reason_code: {reason_code}")
        else:
            seen.add(reason_code)

        if stage not in STAGE_ORDER:
            errors.append(f"reason_codes[{index}].stage must be one of {list(STAGE_ORDER)}")
        if severity not in SEVERITY_ORDER:
            errors.append(f"reason_codes[{index}].severity must be one of {list(SEVERITY_ORDER)}")
        if remedy_id not in ALLOWED_REMEDIES:
            errors.append(f"reason_codes[{index}].remedy_id must be one of {sorted(ALLOWED_REMEDIES)}")
        if not isinstance(root_lever, str) or not root_lever.strip():
            errors.append(f"reason_codes[{index}].root_lever must be a nonempty string")

    for reason_code in REQUIRED_REASON_CODES:
        if reason_code not in seen:
            errors.append(f"missing required reason_code: {reason_code}")

    return errors


def validate_findings(findings: object) -> list[str]:
    errors: list[str] = []

    if not isinstance(findings, list):
        return ["findings must be a list"]

    for index, finding in enumerate(findings):
        if not isinstance(finding, dict):
            errors.append(f"findings[{index}] must be a dict")
            continue

        reason_code = finding.get("reason_code")
        if not isinstance(reason_code, str) or not reason_code.strip():
            errors.append(f"findings[{index}].reason_code must be a nonempty string")

        block_id = finding.get("block_id")
        if block_id is not None and not isinstance(block_id, str):
            errors.append(f"findings[{index}].block_id must be a string when present")

        root_lever = finding.get("root_lever")
        if root_lever is not None and not isinstance(root_lever, str):
            errors.append(f"findings[{index}].root_lever must be a string when present")

    return errors


def _closed_report(errors: list[str], rubric: dict[str, Any] | None = None) -> dict[str, Any]:
    version = rubric.get("schema_version", SCHEMA_VERSION) if isinstance(rubric, dict) else SCHEMA_VERSION
    return {
        "schema_version": version,
        "verdict": "HOLD",
        "validation_errors": list(errors),
        "ordered_reason_codes": [],
        "selected_reason_code": None,
        "selected_remedy": {
            "remedy_id": "HOLD",
            "scope": "listing",
            "block_id": None,
            "root_lever": "validation",
            "max_attempts": 2,
            "requires_human_gate": True,
        },
    }


def _pass_report(rubric: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": rubric.get("schema_version", SCHEMA_VERSION),
        "verdict": "PASS",
        "validation_errors": [],
        "ordered_reason_codes": [],
        "selected_reason_code": None,
        "selected_remedy": {
            "remedy_id": "PASS",
            "scope": "listing",
            "block_id": None,
            "root_lever": None,
            "max_attempts": 2,
            "requires_human_gate": False,
        },
    }


def _selected_remedy(item: dict[str, Any]) -> dict[str, Any]:
    remedy_id = item["remedy_id"]
    return {
        "remedy_id": remedy_id,
        "scope": item.get("scope", "block"),
        "block_id": item.get("block_id"),
        "root_lever": item["root_lever"],
        "max_attempts": 2,
        "requires_human_gate": remedy_id in HUMAN_GATE_REMEDIES,
    }


def _selected_remedy_with_attempt_cap(item: dict[str, Any], attempts: dict[str, Any]) -> dict[str, Any]:
    remedy = _selected_remedy(item)
    if remedy["remedy_id"] != "RENDER":
        return remedy

    block_id = remedy["block_id"]
    if block_id is None:
        return remedy

    attempt_count = attempts.get(block_id, 0)
    if attempt_count >= 2:
        return {
            "remedy_id": "NOT_POSTABLE",
            "scope": remedy["scope"],
            "block_id": block_id,
            "root_lever": remedy["root_lever"],
            "max_attempts": 2,
            "requires_human_gate": True,
        }

    return remedy


def route_findings(findings: list[dict], rubric: dict[str, Any], attempts: dict | None = None) -> dict[str, Any]:
    attempts = attempts or {}

    rubric_errors = validate_rubric(rubric)
    finding_errors = validate_findings(findings)
    if rubric_errors or finding_errors:
        return _closed_report(rubric_errors + finding_errors, rubric)

    reason_index = _load_reason_code_index(rubric)
    expanded: list[dict[str, Any]] = []
    for index, finding in enumerate(findings):
        definition = reason_index.get(finding["reason_code"])
        if definition is None:
            return _closed_report([f"unknown reason_code: {finding['reason_code']}"], rubric)
        merged = {
            "reason_code": definition["reason_code"],
            "stage": definition["stage"],
            "severity": definition["severity"],
            "block_id": finding.get("block_id"),
            "root_lever": definition["root_lever"],
            "remedy_id": definition["remedy_id"],
        }
        merged["finding_index"] = index
        expanded.append(merged)

    if not expanded:
        return _pass_report(rubric)

    expanded.sort(
        key=lambda item: (
            STAGE_ORDER[item["stage"]],
            SEVERITY_ORDER[item["severity"]],
            str(item.get("block_id", "")),
            item["reason_code"],
        )
    )

    selected = expanded[0]
    remedy = _selected_remedy_with_attempt_cap(selected, attempts)
    verdict = "PASS" if remedy["remedy_id"] == "BACKLOG" else remedy["remedy_id"]

    return {
        "schema_version": rubric.get("schema_version", SCHEMA_VERSION),
        "verdict": verdict,
        "validation_errors": [],
        "ordered_reason_codes": [
            {
                "reason_code": item["reason_code"],
                "stage": item["stage"],
                "severity": item["severity"],
                "block_id": item.get("block_id"),
                "root_lever": item["root_lever"],
                "remedy_id": item["remedy_id"],
            }
            for item in expanded
        ],
        "selected_reason_code": selected["reason_code"],
        "selected_remedy": remedy,
    }


def write_report(path: Path, report: dict[str, Any]) -> None:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f"{target.name}.", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, target)
    except Exception:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise


def load_json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _parse_json_arg(raw: str, label: str) -> Any:
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid {label} JSON") from exc


def validate_cli(rubric_path: Path) -> list[str]:
    rubric = load_json(rubric_path)
    return validate_rubric(rubric)


def route_cli(rubric_path: Path, findings_raw: str, attempts_raw: str | None, out_path: Path) -> int:
    rubric: dict[str, Any] | None = None
    try:
        rubric = load_json(rubric_path)
        findings = _parse_json_arg(findings_raw, "findings")
        attempts = _parse_json_arg(attempts_raw, "attempts") if attempts_raw is not None else {}
        if not isinstance(attempts, dict):
            raise ValueError("attempts must be a dict")
        report = route_findings(findings, rubric, attempts)
        write_report(out_path, report)
        return 1 if report.get("validation_errors") else 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        report = _closed_report([str(exc)], rubric)
        write_report(out_path, report)
        print(str(exc), file=sys.stderr)
        return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="qc_harness")
    subparsers = parser.add_subparsers(dest="command", required=True)
    validate_parser = subparsers.add_parser("validate")
    validate_parser.add_argument("--rubric", required=True)
    route_parser = subparsers.add_parser("route")
    route_parser.add_argument("--rubric", required=True)
    route_parser.add_argument("--findings", required=True)
    route_parser.add_argument("--attempts")
    route_parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    try:
        if args.command == "validate":
            errors = validate_cli(Path(args.rubric))
            if errors:
                print("\n".join(errors), file=sys.stderr)
                return 1
            return 0
        if args.command == "route":
            return route_cli(Path(args.rubric), args.findings, args.attempts, Path(args.out))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
