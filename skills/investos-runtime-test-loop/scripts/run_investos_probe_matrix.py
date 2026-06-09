#!/usr/bin/env python3
"""Run an InvestOS chat probe matrix and score invariant-shaped expectations."""

from __future__ import annotations

import argparse
import json
import re
import shlex
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

DB_URL = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"
SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_PROBE_SCRIPT = SCRIPT_DIR / "run_investos_chat_probe.py"

FLAG_MAP = {
    "fire_first_portfolio_setup": "--fire-first-portfolio-setup",
    "include_intro_ref": "--include-intro-ref",
    "ensure_fire_install": "--ensure-fire-install",
}
VALUE_FLAG_MAP = {
    "link_thread_id": "--link-thread-id",
    "link_source_message_id": "--link-source-message-id",
}
EXPECTATION_KEYS = {
    "forbidden_warnings",
    "max_counts",
    "min_counts",
    "must_contain",
    "must_match",
    "must_not_contain",
    "must_not_match",
    "required_events",
    "status",
    "tool_must_contain",
    "tool_must_not_contain",
}


@dataclass
class CaseResult:
    case_id: str
    result: str
    run_id: str | None
    status: str
    counts: dict[str, int]
    failures: list[str]
    warnings: list[str]
    notes: str


def run(args: list[str], *, timeout_s: int | None = None) -> str:
    try:
        result = subprocess.run(
            args,
            text=True,
            capture_output=True,
            check=False,
            timeout=timeout_s,
        )
    except subprocess.TimeoutExpired as error:
        output = "\n".join(
            value
            for value in [
                str(error.stdout or "").strip(),
                str(error.stderr or "").strip(),
            ]
            if value
        )
        raise RuntimeError(
            f"Command timed out after {timeout_s}s: {' '.join(args)}\n{output}"
        ) from error
    if result.returncode != 0:
        raise RuntimeError(
            f"Command failed: {' '.join(args)}\n{result.stderr or result.stdout}"
        )
    return result.stdout


def psql(sql: str) -> str:
    return run(
        [
            "psql",
            DB_URL,
            "-At",
            "-F",
            "\t",
            "-P",
            "pager=off",
            "-c",
            sql,
        ]
    )


def run_optional(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        text=True,
        capture_output=True,
        check=False,
    )


def sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def load_matrix(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError as error:
        raise SystemExit(f"Invalid JSON in {path}: {error}") from error
    if not isinstance(data, dict):
        raise SystemExit("Matrix file must contain a JSON object")
    if not isinstance(data.get("cases"), list) or not data["cases"]:
        raise SystemExit("Matrix file must contain a non-empty cases array")
    return data


def merged_flags(defaults: dict[str, Any], case: dict[str, Any]) -> dict[str, Any]:
    flags: dict[str, Any] = {}
    flags.update(defaults.get("flags") or {})
    flags.update(case.get("flags") or {})
    for key in list(FLAG_MAP) + list(VALUE_FLAG_MAP):
        if key in defaults:
            flags[key] = defaults[key]
        if key in case:
            flags[key] = case[key]
    return flags


def value_for(
    key: str,
    args: argparse.Namespace,
    matrix: dict[str, Any],
    defaults: dict[str, Any],
    case: dict[str, Any],
) -> Any:
    cli_value = getattr(args, key, None)
    if cli_value is not None:
        return cli_value
    if key in case:
        return case[key]
    if key in defaults:
        return defaults[key]
    return matrix.get(key)


def build_probe_command(
    args: argparse.Namespace,
    matrix: dict[str, Any],
    defaults: dict[str, Any],
    case: dict[str, Any],
) -> list[str]:
    prompt = case.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("case prompt must be a non-empty string")

    port = value_for("port", args, matrix, defaults, case)
    if port is None:
        raise ValueError("port is required via CLI, matrix, defaults, or case")

    timeout_s = value_for("timeout_s", args, matrix, defaults, case) or 180
    auth_file = value_for("auth_file", args, matrix, defaults, case)

    command = [
        sys.executable,
        str(args.probe_script),
        "--port",
        str(port),
        "--prompt",
        prompt,
        "--timeout-s",
        str(timeout_s),
    ]
    if auth_file:
        command.extend(["--auth-file", str(auth_file)])

    flags = merged_flags(defaults, case)
    for key, flag_name in FLAG_MAP.items():
        if flags.get(key):
            command.append(flag_name)
    for key, flag_name in VALUE_FLAG_MAP.items():
        if flags.get(key):
            command.extend([flag_name, str(flags[key])])

    return command


def extract_run_id(probe_output: str) -> str | None:
    match = re.search(r"^run_id=([0-9a-fA-F-]+)$", probe_output, re.MULTILINE)
    return match.group(1) if match else None


def fetch_event_rows(run_id: str, event_type: str) -> list[str]:
    output = psql(
        "select concat_ws(E'\\t', coalesce(message, ''), coalesce(data::text, '')) "
        "from agent_run_events "
        f"where run_id={sql_literal(run_id)} "
        f"and event_type={sql_literal(event_type)} order by id;"
    )
    return [line for line in output.splitlines() if line.strip()]


def fetch_all_event_rows(run_id: str) -> list[str]:
    output = psql(
        "select concat_ws(E'\\t', event_type, coalesce(message, ''), "
        "coalesce(data::text, '')) from agent_run_events "
        f"where run_id={sql_literal(run_id)} order by id;"
    )
    return [line for line in output.splitlines() if line.strip()]


def fetch_event_counts(run_id: str) -> dict[str, int]:
    output = psql(
        "select event_type, count(*) from agent_run_events "
        f"where run_id={sql_literal(run_id)} "
        "group by event_type order by event_type;"
    )
    counts: dict[str, int] = {}
    for line in output.splitlines():
        if not line.strip():
            continue
        event_type, count = line.split("\t", 1)
        counts[event_type] = int(count)
    return counts


def verify_server_cwd(args: argparse.Namespace, port: Any) -> None:
    if args.skip_server_cwd_check:
        return
    expected = Path(args.server_cwd_prefix or Path.cwd()).resolve()
    port_text = str(port)
    listener = run_optional(
        ["lsof", "-nP", f"-iTCP:{port_text}", "-sTCP:LISTEN", "-t"]
    )
    if listener.returncode != 0:
        raise RuntimeError(
            f"No listening process found on localhost port {port_text}; "
            "start the dev server from the worktree under test."
        )
    pids = [line.strip() for line in listener.stdout.splitlines() if line.strip()]
    if not pids:
        raise RuntimeError(f"No listener PID found for localhost port {port_text}")

    observed: list[str] = []
    for pid in pids:
        cwd_result = run_optional(["lsof", "-a", "-p", pid, "-d", "cwd", "-Fn"])
        cwd = ""
        for line in cwd_result.stdout.splitlines():
            if line.startswith("n"):
                cwd = line[1:]
                break
        if not cwd:
            observed.append(f"pid {pid}: <unknown cwd>")
            continue
        try:
            resolved = Path(cwd).resolve()
        except OSError:
            observed.append(f"pid {pid}: {cwd}")
            continue
        observed.append(f"pid {pid}: {resolved}")
        if resolved == expected or resolved.is_relative_to(expected):
            return

    raise RuntimeError(
        "Dev server cwd check failed for localhost port "
        f"{port_text}; expected a listener under {expected}, observed "
        + "; ".join(observed)
    )


def fetch_run_status(run_id: str) -> tuple[str, str, str]:
    output = psql(
        "select status, phase, coalesce(error::text, '') from agent_runs "
        f"where id={sql_literal(run_id)};"
    ).strip()
    if not output:
        return "", "", "run not found"
    parts = (output.split("\t") + ["", "", ""])[:3]
    return parts[0], parts[1], parts[2]


def fetch_assistant_parts(run_id: str) -> tuple[str, str, str, dict[str, int]]:
    output = psql(
        "select content::text from index_messages "
        f"where id={sql_literal(f'agent_trace_assistant_{run_id}')};"
    ).strip()
    counts = {
        "tool_calls": 0,
        "bash_calls": 0,
        "read_calls": 0,
        "help_calls": 0,
        "example_calls": 0,
        "research_calls": 0,
        "command_errors": 0,
        "text_parts": 0,
        "missing_assistant_trace": 0,
        "fallback_assistant_trace": 0,
        "compacted_assistant_trace": 0,
    }
    if not output:
        counts["missing_assistant_trace"] = 1
        return "", "", "", counts

    try:
        content = json.loads(output)
    except json.JSONDecodeError:
        return output, output, output, counts

    metadata = content.get("metadata") if isinstance(content, dict) else {}
    if isinstance(metadata, dict) and metadata.get("fallback") is True:
        counts["fallback_assistant_trace"] = 1
    if isinstance(metadata, dict) and metadata.get("compacted") is True:
        counts["compacted_assistant_trace"] = 1

    tool_chunks: list[str] = []
    full_tool_chunks: list[str] = []
    text_chunks: list[str] = []
    for part in content.get("parts", []):
        part_type = str(part.get("type") or "")
        if not part_type.startswith("tool-"):
            text = assistant_text_part(part)
            if text:
                counts["text_parts"] += 1
                text_chunks.append(text)
            continue
        counts["tool_calls"] += 1
        if part_type == "tool-bash":
            counts["bash_calls"] += 1
        if part_type == "tool-read":
            counts["read_calls"] += 1

        part_input = part.get("input") if isinstance(part.get("input"), dict) else {}
        part_state = str(part.get("state") or "")
        command = str(
            part_input.get("command")
            or part_input.get("cmd")
            or part_input.get("path")
            or ""
        )
        output_text = str(part.get("output") or "")
        error_text = str(part.get("errorText") or part.get("error") or "")
        input_combined = (
            f"{part_type}\nstate={part_state}\n"
            f"{json.dumps(part_input, sort_keys=True)}"
        )
        full_combined = (
            f"{part_type}\nstate={part_state}\n"
            f"{json.dumps(part_input, sort_keys=True)}\n{output_text}\n{error_text}"
        )
        tool_chunks.append(input_combined)
        full_tool_chunks.append(full_combined)

        if re.search(r"(^| )investos( [a-z-]+)? --help|(^| )--help", command):
            counts["help_calls"] += 1
        if "--example" in command:
            counts["example_calls"] += 1
        if re.search(r"investos (themes|research)", command):
            counts["research_calls"] += 1
        if (
            part_state == "output-error"
            or error_text
            or re.search(r"Request failed|Invalid request|Error:", output_text)
        ):
            counts["command_errors"] += 1

    return (
        "\n\n".join(tool_chunks),
        "\n\n".join(full_tool_chunks),
        "\n\n".join(text_chunks),
        counts,
    )


def fetch_assistant_parts_with_retry(
    run_id: str,
    timeout_s: int,
) -> tuple[str, str, str, dict[str, int]]:
    deadline = time.time() + timeout_s
    while True:
        tool_text, full_tool_text, assistant_text, counts = fetch_assistant_parts(
            run_id
        )
        if not counts.get("missing_assistant_trace"):
            return tool_text, full_tool_text, assistant_text, counts
        if time.time() >= deadline:
            return tool_text, full_tool_text, assistant_text, counts
        time.sleep(0.5)


def assistant_text_part(part: Any) -> str:
    if not isinstance(part, dict):
        return ""
    for key in ("text", "content", "output"):
        value = part.get(key)
        if isinstance(value, str) and value.strip():
            return value
    if part.get("type") in {"reasoning", "step-start"}:
        return ""
    return json.dumps(part, sort_keys=True)


def probe_subprocess_timeout_s(
    args: argparse.Namespace,
    matrix: dict[str, Any],
    defaults: dict[str, Any],
    case: dict[str, Any],
) -> int:
    configured = value_for("subprocess_timeout_s", args, matrix, defaults, case)
    if configured is not None:
        return int(configured)
    probe_timeout = int(value_for("timeout_s", args, matrix, defaults, case) or 180)
    return probe_timeout + max(30, probe_timeout // 4)


def assistant_trace_timeout_s(
    args: argparse.Namespace,
    matrix: dict[str, Any],
    defaults: dict[str, Any],
    case: dict[str, Any],
) -> int:
    configured = value_for("assistant_trace_timeout_s", args, matrix, defaults, case)
    if configured is None:
        return 30
    return int(configured)


def contains(text: str, needle: str) -> bool:
    return needle.casefold() in text.casefold()


def regex_found(text: str, pattern: str) -> bool:
    return re.search(pattern, text, flags=re.IGNORECASE | re.MULTILINE) is not None


def expectation_list(
    expect: dict[str, Any],
    key: str,
    failures: list[str],
) -> list[Any]:
    value = expect.get(key)
    if value is None:
        return []
    if isinstance(value, list):
        return value
    failures.append(f"expectation {key!r} must be an array")
    return []


def expectation_map(
    expect: dict[str, Any],
    key: str,
    failures: list[str],
) -> dict[str, Any]:
    value = expect.get(key)
    if value is None:
        return {}
    if isinstance(value, dict):
        return value
    failures.append(f"expectation {key!r} must be an object")
    return {}


def count_value(
    name: str,
    counts: dict[str, int],
    event_counts: dict[str, int],
) -> int | None:
    if name in counts:
        return counts[name]
    if name.endswith("_events"):
        event_name = name.removesuffix("_events")
        return event_counts.get(event_name, 0)
    if name.startswith("event:"):
        return event_counts.get(name.removeprefix("event:"), 0)
    return None


def check_patterns(
    expect: dict[str, Any],
    *,
    combined_text: str,
    tool_text: str,
    warning_text: str,
    event_counts: dict[str, int],
    counts: dict[str, int],
    status: str,
) -> tuple[list[str], list[str]]:
    failures: list[str] = []
    warnings: list[str] = []

    for key in sorted(set(expect) - EXPECTATION_KEYS):
        failures.append(f"unknown expectation key {key!r}")

    expected_status = expect.get("status", "succeeded")
    if status != expected_status:
        failures.append(f"status expected {expected_status!r}, got {status!r}")

    if counts.get("missing_assistant_trace"):
        failures.append("missing persisted assistant trace")

    if counts.get("fallback_assistant_trace"):
        failures.append("persisted assistant trace is a fallback row")

    if counts.get("compacted_assistant_trace"):
        failures.append("persisted assistant trace is compacted")

    for event_type in expectation_list(expect, "required_events", failures):
        if event_counts.get(str(event_type), 0) < 1:
            failures.append(f"missing required event {event_type!r}")

    for needle in expectation_list(expect, "must_contain", failures):
        if not contains(combined_text, str(needle)):
            failures.append(f"combined evidence missing {needle!r}")

    for needle in expectation_list(expect, "must_not_contain", failures):
        if contains(combined_text, str(needle)):
            failures.append(f"combined evidence contains forbidden {needle!r}")

    for needle in expectation_list(expect, "tool_must_contain", failures):
        if not contains(tool_text, str(needle)):
            failures.append(f"tool transcript missing {needle!r}")

    for needle in expectation_list(expect, "tool_must_not_contain", failures):
        if contains(tool_text, str(needle)):
            failures.append(f"tool transcript contains forbidden {needle!r}")

    for pattern in expectation_list(expect, "must_match", failures):
        try:
            found = regex_found(combined_text, str(pattern))
        except re.error as error:
            failures.append(f"invalid regex for 'must_match': {pattern!r}: {error}")
            continue
        if not found:
            failures.append(f"combined evidence did not match /{pattern}/")

    for pattern in expectation_list(expect, "must_not_match", failures):
        try:
            found = regex_found(combined_text, str(pattern))
        except re.error as error:
            failures.append(f"invalid regex for 'must_not_match': {pattern!r}: {error}")
            continue
        if found:
            failures.append(f"combined evidence matched forbidden /{pattern}/")

    for pattern in expectation_list(expect, "forbidden_warnings", failures):
        try:
            found = regex_found(warning_text, str(pattern))
        except re.error as error:
            failures.append(
                f"invalid regex for 'forbidden_warnings': {pattern!r}: {error}"
            )
            continue
        if found:
            failures.append(f"warning matched forbidden /{pattern}/")

    for name, max_value in expectation_map(expect, "max_counts", failures).items():
        count_name = str(name)
        actual = count_value(count_name, counts, event_counts)
        if actual is None:
            warnings.append(f"unknown max_counts key {count_name!r}")
            continue
        try:
            limit = int(max_value)
        except (TypeError, ValueError):
            failures.append(f"max_counts {count_name!r} must be an integer")
            continue
        if actual > limit:
            failures.append(f"{count_name} expected <= {limit}, got {actual}")

    for name, min_value in expectation_map(expect, "min_counts", failures).items():
        count_name = str(name)
        actual = count_value(count_name, counts, event_counts)
        if actual is None:
            warnings.append(f"unknown min_counts key {count_name!r}")
            continue
        try:
            limit = int(min_value)
        except (TypeError, ValueError):
            failures.append(f"min_counts {count_name!r} must be an integer")
            continue
        if actual < limit:
            failures.append(f"{count_name} expected >= {limit}, got {actual}")

    if not expect:
        warnings.append("no expectations configured; summary only")

    return failures, warnings


def run_case(
    args: argparse.Namespace,
    matrix: dict[str, Any],
    defaults: dict[str, Any],
    case: dict[str, Any],
) -> CaseResult:
    case_id = str(case.get("id") or f"case-{args.case_index}")
    notes = str(case.get("notes") or "")
    expect = case.get("expect") if "expect" in case else {}
    if expect is None:
        expect = {}
    if not isinstance(expect, dict):
        return CaseResult(
            case_id=case_id,
            result="fail",
            run_id=None,
            status="invalid_case",
            counts={},
            failures=["expect must be an object"],
            warnings=[],
            notes=notes,
        )

    try:
        command = build_probe_command(args, matrix, defaults, case)
        verify_server_cwd(
            args,
            value_for("port", args, matrix, defaults, case),
        )
        probe_output = run(
            command,
            timeout_s=probe_subprocess_timeout_s(args, matrix, defaults, case),
        )
    except Exception as error:
        return CaseResult(
            case_id=case_id,
            result="fail",
            run_id=None,
            status="probe_failed",
            counts={},
            failures=[str(error)],
            warnings=[],
            notes=notes,
        )

    run_id = extract_run_id(probe_output)
    if not run_id:
        return CaseResult(
            case_id=case_id,
            result="fail",
            run_id=None,
            status="missing_run_id",
            counts={},
            failures=["probe output did not include run_id=<uuid>"],
            warnings=[],
            notes=notes,
        )

    try:
        status, _phase, run_error = fetch_run_status(run_id)
        event_counts = fetch_event_counts(run_id)
        event_rows = fetch_all_event_rows(run_id)
        ui_rows = fetch_event_rows(run_id, "ui_append")
        warning_rows = fetch_event_rows(run_id, "warning")
        tool_text, full_tool_text, assistant_text, tool_counts = (
            fetch_assistant_parts_with_retry(
                run_id,
                assistant_trace_timeout_s(args, matrix, defaults, case),
            )
        )
    except Exception as error:
        return CaseResult(
            case_id=case_id,
            result="fail",
            run_id=run_id,
            status="evidence_failed",
            counts={},
            failures=[str(error)],
            warnings=[],
            notes=notes,
        )

    counts = {
        **tool_counts,
        "ui_append_events": event_counts.get("ui_append", len(ui_rows)),
        "warning_events": event_counts.get("warning", len(warning_rows)),
    }
    combined_text = "\n\n".join(
        [
            probe_output,
            status,
            run_error,
            "\n".join(event_rows),
            "\n".join(ui_rows),
            "\n".join(warning_rows),
            assistant_text,
            full_tool_text,
        ]
    )
    failures, warnings = check_patterns(
        expect,
        combined_text=combined_text,
        tool_text=tool_text,
        warning_text="\n".join(warning_rows),
        event_counts=event_counts,
        counts=counts,
        status=status,
    )
    result = "fail" if failures else "warn" if warnings else "pass"
    return CaseResult(
        case_id=case_id,
        result=result,
        run_id=run_id,
        status=status,
        counts=counts,
        failures=failures,
        warnings=warnings,
        notes=notes,
    )


def print_result_table(results: list[CaseResult]) -> None:
    print(
        "\t".join(
            [
                "case",
                "result",
                "status",
                "run_id",
                "ui",
                "warnings",
                "tools",
                "help",
                "errors",
            ]
        )
    )
    for result in results:
        print(
            "\t".join(
                [
                    result.case_id,
                    result.result,
                    result.status,
                    result.run_id or "",
                    str(result.counts.get("ui_append_events", 0)),
                    str(result.counts.get("warning_events", 0)),
                    str(result.counts.get("tool_calls", 0)),
                    str(result.counts.get("help_calls", 0)),
                    str(result.counts.get("command_errors", 0)),
                ]
            )
        )
    for result in results:
        if not result.failures and not result.warnings:
            continue
        print(f"\n[{result.case_id}] {result.result}")
        for failure in result.failures:
            print(f"FAIL: {failure}")
        for warning in result.warnings:
            print(f"WARN: {warning}")


def print_json(results: list[CaseResult]) -> None:
    print(
        json.dumps(
            [
                {
                    "case": result.case_id,
                    "result": result.result,
                    "run_id": result.run_id,
                    "status": result.status,
                    "counts": result.counts,
                    "failures": result.failures,
                    "warnings": result.warnings,
                    "notes": result.notes,
                }
                for result in results
            ],
            indent=2,
            sort_keys=True,
        )
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--case-file", required=True, type=Path)
    parser.add_argument("--port", type=int)
    parser.add_argument("--auth-file")
    parser.add_argument("--timeout-s", type=int)
    parser.add_argument("--subprocess-timeout-s", type=int)
    parser.add_argument("--assistant-trace-timeout-s", type=int)
    parser.add_argument("--probe-script", type=Path, default=DEFAULT_PROBE_SCRIPT)
    parser.add_argument(
        "--server-cwd-prefix",
        help=(
            "Expected cwd prefix for the local dev server. Defaults to the "
            "current working directory."
        ),
    )
    parser.add_argument(
        "--skip-server-cwd-check",
        action="store_true",
        help="Skip verifying that the localhost port belongs to this checkout.",
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--stop-on-fail", action="store_true")
    parser.add_argument("--allow-failures", action="store_true")
    parser.add_argument("--allow-warnings", action="store_true")
    args = parser.parse_args()

    matrix = load_matrix(args.case_file)
    defaults = matrix.get("defaults") or {}
    if not isinstance(defaults, dict):
        raise SystemExit("defaults must be an object when provided")

    if args.dry_run:
        for index, case in enumerate(matrix["cases"], start=1):
            if not isinstance(case, dict):
                raise SystemExit(f"case {index} must be an object")
            args.case_index = index
            command = build_probe_command(args, matrix, defaults, case)
            print(shlex.join(command))
        return 0

    results: list[CaseResult] = []
    for index, case in enumerate(matrix["cases"], start=1):
        if not isinstance(case, dict):
            raise SystemExit(f"case {index} must be an object")
        args.case_index = index
        result = run_case(args, matrix, defaults, case)
        results.append(result)
        if args.stop_on_fail and result.result == "fail":
            break

    if args.json:
        print_json(results)
    else:
        print_result_table(results)

    if args.allow_failures:
        return 0
    if args.allow_warnings:
        return 1 if any(result.result == "fail" for result in results) else 0
    return 1 if any(result.result != "pass" for result in results) else 0


if __name__ == "__main__":
    sys.exit(main())
