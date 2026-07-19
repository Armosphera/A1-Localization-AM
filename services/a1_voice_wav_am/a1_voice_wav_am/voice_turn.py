"""Run one explicitly synthetic WAV.am -> A1 Agent -> WAV.am voice turn."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

from a1_agent import A1Agent, AgentContext
from a1_agent.gateway_client import GatewayClient

from .client import MAX_AUDIO_BYTES, WavAmClient
from .contract import WavAmError, WavAmSettings
from .pipeline import A1WavVoicePipeline
from .private_files import read_bounded_regular, write_private_new


def _positive(value: str, code: str) -> int:
    if not value.isdecimal() or int(value) <= 0:
        raise WavAmError(code)
    return int(value)


def _context(arguments: argparse.Namespace) -> AgentContext:
    actor = str(arguments.actor_id or os.environ.get("A1_AGENT_ACTOR_ID", ""))
    company = str(arguments.company_id or os.environ.get("A1_AGENT_COMPANY_ID", ""))
    return AgentContext(
        actor_id=_positive(actor, "actor_id_invalid"),
        company_id=_positive(company, "company_id_invalid"),
        role=arguments.role,
        channel=arguments.channel,
    )


def run_voice_turn(
    *,
    input_path: Path,
    output_path: Path,
    voice_id: str,
    context: AgentContext,
    settings: WavAmSettings,
    gateway_socket: Path | None,
    timeout_seconds: float,
) -> dict[str, Any]:
    audio = read_bounded_regular(input_path, maximum_bytes=MAX_AUDIO_BYTES, code="synthetic_audio_invalid")
    speech = WavAmClient.from_settings(settings, timeout_seconds=timeout_seconds)
    agent = A1Agent(GatewayClient(socket_path=gateway_socket, timeout=timeout_seconds))
    turn = A1WavVoicePipeline(speech=speech, agent=agent).handle_turn(
        audio,
        context=context,
        voice_id=voice_id,
        classification="synthetic",
    )
    write_private_new(output_path, turn.audio, code="voice_output_write_failed")
    observation = turn.observation()
    observation["artifacts"]["audio_output_path"] = str(output_path)
    observation["next_actions"] = [
        "Listen to the synthetic output and record Eastern Armenian naturalness, pronunciation, and latency evidence."
    ]
    return observation


def _error(code: str) -> dict[str, Any]:
    return {
        "status": "error",
        "summary": "The synthetic WAV.am voice turn did not complete.",
        "next_actions": ["Run the WAV preflight and verify the local A1 Copilot Unix gateway."],
        "artifacts": {"provider": "wav.am"},
        "error": {
            "code": code,
            "root_cause_hint": "The WAV contract/token, synthetic approval, private file, provider, or local gateway failed.",
            "safe_retry": "Correct the preflight or gateway failure and retry the same synthetic fixture once.",
            "stop_condition": "Stop before using real customer audio or bypassing a provider, identity, or policy gate.",
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--voice-id", required=True)
    parser.add_argument("--actor-id")
    parser.add_argument("--company-id")
    parser.add_argument("--role", choices=("viewer", "owner"), default=os.environ.get("A1_AGENT_ROLE", "viewer"))
    parser.add_argument("--channel", choices=("odoo", "telegram", "whatsapp"), default="odoo")
    parser.add_argument("--gateway-socket", type=Path)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--confirm-synthetic", action="store_true", required=True)
    arguments = parser.parse_args(argv)
    try:
        result = run_voice_turn(
            input_path=arguments.input,
            output_path=arguments.output,
            voice_id=arguments.voice_id,
            context=_context(arguments),
            settings=WavAmSettings.from_env(),
            gateway_socket=arguments.gateway_socket,
            timeout_seconds=arguments.timeout,
        )
    except (OSError, ValueError) as exc:
        result = _error(str(exc) or exc.__class__.__name__)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] in {"success", "warning"} else 2


if __name__ == "__main__":
    raise SystemExit(main())
