#!/usr/bin/env python3
"""Drive a local InvestOS chat request and print DB evidence for the run."""

from __future__ import annotations

import argparse
import base64
import json
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib import request

DB_URL = "postgresql://postgres:postgres@127.0.0.1:54322/postgres"


def run(args: list[str], *, input_text: str | None = None) -> str:
    result = subprocess.run(
        args,
        input=input_text,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise SystemExit(
            f"Command failed: {' '.join(args)}\n{result.stderr or result.stdout}"
        )
    return result.stdout


def psql(sql: str) -> str:
    return run(["psql", DB_URL, "-At", "-P", "pager=off", "-c", sql])


def load_token(auth_file: Path) -> str:
    data = json.loads(auth_file.read_text())
    token = data.get("accessToken")
    if not token:
        raise SystemExit(f"No accessToken in {auth_file}")
    return token


def post_json(url: str, token: str, payload: dict) -> dict:
    body = json.dumps(payload).encode()
    req = request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    with request.urlopen(req, timeout=30) as response:
        return json.loads(response.read().decode())


def post_stream(url: str, token: str, payload: dict) -> str:
    body = json.dumps(payload).encode()
    req = request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    with request.urlopen(req, timeout=None) as response:
        return response.read().decode(errors="replace")


def json_sql_literal(value: object) -> str:
    return "'" + json.dumps(value).replace("'", "''") + "'::jsonb"


def sql_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def build_fire_context_refs(include_intro_ref: bool) -> list[dict[str, str]]:
    refs = [
        {"id": "fire", "type": "investos_segment", "label": "FIRE"},
        {
            "id": "fire:first-portfolio-setup",
            "type": "investos_guidance_group",
            "label": "Set up first portfolio",
        },
        {
            "id": "fire:first-portfolio-setup:start-first-portfolio-setup",
            "type": "investos_guidance_entry",
            "label": "Set up my first portfolio",
        },
        {
            "id": "fire:workflow:first-portfolio-setup",
            "type": "investos_guidance_workflow",
            "label": "First portfolio setup",
        },
    ]
    if include_intro_ref:
        refs.append(
            {
                "id": "fire:intro:first-portfolio-setup",
                "type": "investos_guidance_intro",
                "label": "Set up my first portfolio",
            }
        )
    return refs


def ensure_profile_install(token_user_id: str) -> None:
    username = f"investos{token_user_id.replace('-', '')[:8]}"
    psql(
        """
        insert into public.user_profiles (user_id, username)
        values ({user_id}, {username})
        on conflict (user_id) do nothing;
        """.format(
            user_id=sql_literal(token_user_id),
            username=sql_literal(username),
        )
    )
    profile_id = psql(
        "select id from investos_guidance_profiles "
        "where slug='fire' and status='published' limit 1;"
    ).strip()
    if not profile_id:
        raise SystemExit("No published fire guidance profile in local DB")
    metadata = {"profileSlug": "fire", "reason": "default_fire_guidance"}
    psql(
        """
        insert into investos_guidance_profile_installations
          (user_id, profile_id, installation_source, metadata, rank, enabled, installed_by)
        values ({user_id}, {profile_id}, 'investos_login_default', {metadata}, 10, true, null)
        on conflict (user_id, profile_id) do update
        set
          installation_source = excluded.installation_source,
          metadata = excluded.metadata,
          rank = excluded.rank,
          enabled = true,
          updated_at = now();
        """.format(
            user_id=sql_literal(token_user_id),
            profile_id=sql_literal(profile_id),
            metadata=json_sql_literal(metadata),
        )
    )


def token_sub(token: str) -> str:
    payload = token.split(".")[1]
    padded = payload + "=" * (-len(payload) % 4)
    return json.loads(base64.urlsafe_b64decode(padded.encode())).get("sub", "")


def poll_run_id(conversation_id: str, timeout_s: int) -> str:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        sql = (
            "select latest_run_id from investos_chat_conversation_state "
            f"where conversation_id={sql_literal(conversation_id)};"
        )
        run_id = psql(sql).strip()
        if run_id:
            return run_id
        time.sleep(1)
    raise SystemExit("Timed out waiting for latest_run_id")


def poll_terminal_run(run_id: str, timeout_s: int) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        status = psql(
            "select status from agent_runs "
            f"where id={sql_literal(run_id)};"
        ).strip()
        if status in {"succeeded", "failed", "canceled"}:
            return
        time.sleep(1)
    raise SystemExit("Timed out waiting for terminal run status")


def link_thread_run(
    thread_id: str,
    source_message_id: str,
    user_id: str,
    run_id: str,
) -> None:
    psql(
        """
        insert into public.index_thread_tilt_runs
          (thread_id, source_message_id, requested_by, run_id)
        values ({thread_id}, {source_message_id}, {user_id}, {run_id})
        on conflict (thread_id, source_message_id) do update
        set
          requested_by = excluded.requested_by,
          run_id = excluded.run_id,
          created_at = now();
        """.format(
            thread_id=sql_literal(thread_id),
            source_message_id=sql_literal(source_message_id),
            user_id=sql_literal(user_id),
            run_id=sql_literal(run_id),
        )
    )


def post_stream_with_optional_thread_link(
    url: str,
    token: str,
    payload: dict,
    *,
    conversation_id: str,
    source_message_id: str | None,
    thread_id: str | None,
    timeout_s: int,
    user_id: str,
) -> tuple[str, str | None]:
    if not (thread_id and source_message_id):
        return post_stream(url, token, payload), None

    result: dict[str, str | BaseException] = {}

    def run_stream() -> None:
        try:
            result["stream"] = post_stream(url, token, payload)
        except BaseException as error:
            result["error"] = error

    worker = threading.Thread(target=run_stream, daemon=True)
    worker.start()
    run_id = poll_run_id(conversation_id, timeout_s)
    link_thread_run(thread_id, source_message_id, user_id, run_id)
    poll_terminal_run(run_id, timeout_s)
    worker.join(timeout=2)
    if "error" in result and not worker.is_alive():
        raise result["error"]
    return str(result.get("stream", "")), run_id


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--prompt", required=True)
    parser.add_argument(
        "--auth-file",
        default=str(Path.home() / ".config/investos/auth.json"),
    )
    parser.add_argument("--fire-first-portfolio-setup", action="store_true")
    parser.add_argument("--include-intro-ref", action="store_true")
    parser.add_argument("--ensure-fire-install", action="store_true")
    parser.add_argument(
        "--link-thread-id",
        help="Existing room thread id to link to the live chat run for room-packet probes.",
    )
    parser.add_argument(
        "--link-source-message-id",
        help="Existing source message id for the thread-run link.",
    )
    parser.add_argument("--timeout-s", type=int, default=180)
    args = parser.parse_args()

    token = load_token(Path(args.auth_file))
    user_id = token_sub(token)
    if args.ensure_fire_install:
        ensure_profile_install(user_id)

    base_url = f"http://localhost:{args.port}"
    conversation = post_json(
        f"{base_url}/api/investos/chat/conversations", token, {}
    )
    conversation_id = conversation["conversationId"]

    context_refs: list[dict[str, str]] = []
    starter_metadata = None
    capability_hint = None
    if args.fire_first_portfolio_setup:
        capability_hint = "first_portfolio_setup"
        context_refs = build_fire_context_refs(args.include_intro_ref)
        starter_metadata = {
            "entryId": "start-first-portfolio-setup",
            "entryLabel": "Set up my first portfolio",
            "groupId": "first-portfolio-setup",
            "groupLabel": "Set up first portfolio",
            "segmentId": "fire",
            "segmentLabel": "FIRE",
            "workflowId": "first-portfolio-setup",
            "workflowLabel": "First portfolio setup",
        }

    payload = {
        "id": conversation_id,
        "messages": [
            {
                "id": f"msg-{int(time.time() * 1000)}",
                "role": "user",
                "parts": [{"type": "text", "text": args.prompt}],
            }
        ],
    }
    if capability_hint:
        payload["capabilityHint"] = capability_hint
    if context_refs:
        payload["contextRefs"] = context_refs
    if starter_metadata:
        payload["starterMetadata"] = starter_metadata

    stream, linked_run_id = post_stream_with_optional_thread_link(
        f"{base_url}/api/investos/chat?conversationId={conversation_id}",
        token,
        payload,
        conversation_id=conversation_id,
        source_message_id=args.link_source_message_id,
        thread_id=args.link_thread_id,
        timeout_s=args.timeout_s,
        user_id=user_id,
    )
    run_id = linked_run_id or poll_run_id(conversation_id, args.timeout_s)
    print(f"conversation_id={conversation_id}")
    print(f"run_id={run_id}")
    if linked_run_id:
        print(f"linked_thread_id={args.link_thread_id}")
        print(f"linked_source_message_id={args.link_source_message_id}")
    print(f"stream_bytes={len(stream.encode())}")

    print("\nrun_status")
    print(
        psql(
            "select status, phase, coalesce(error::text, '') from agent_runs "
            f"where id={sql_literal(run_id)};"
        )
    )
    print("\nevents")
    print(
        psql(
            "select event_type, count(*) from agent_run_events "
            f"where run_id={sql_literal(run_id)} group by event_type order by event_type;"
        )
    )
    print("\nui_appends")
    print(
        run(
            [
                "psql",
                DB_URL,
                "-P",
                "pager=off",
                "-c",
                "select id, jsonb_pretty(data) from agent_run_events "
                f"where run_id={sql_literal(run_id)} and event_type='ui_append' order by id;",
            ]
        )
    )
    print("\nwarnings")
    print(
        run(
            [
                "psql",
                DB_URL,
                "-P",
                "pager=off",
                "-c",
                "select id, jsonb_pretty(data) from agent_run_events "
                f"where run_id={sql_literal(run_id)} and event_type='warning' order by id;",
            ]
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
