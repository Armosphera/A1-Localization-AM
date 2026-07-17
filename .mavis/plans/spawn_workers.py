#!/usr/bin/env python3
"""
Spawn 5 parallel coder workers for A1 Suite v2 tracks.
Reads prompts from .mavis/plans/plan.yaml and spawns each via
`mavis communication send --command spawn`.
"""
import json
import subprocess
import sys
import time

import yaml

PLAN = "/Users/samvelstepanyan/Documents/Odoo Arm/.mavis/plans/plan.yaml"
PARENT = "mvs_b0a77e986dcd4950be01d1a24f1127f2"
TRACK_PREFIX = {
    "track-1-brand-translation": "[A1-V2/TRACK-1] Brand + Translation",
    "track-2-contract-coa": "[A1-V2/TRACK-2] Contract + ARLIS COA",
    "track-3-legacy-erp-mcp": "[A1-V2/TRACK-3] Legacy ERP MCP",
    "track-4-legal-rag-mcp": "[A1-V2/TRACK-4] Legal RAG MCP",
    "track-5-docs-ci": "[A1-V2/TRACK-5] Docs + CI",
}


def spawn(agent: str, prompt: str) -> dict:
    """Spawn a worker via mavis communication send."""
    payload = {
        "agent": agent,
        "prompt": prompt,
        "title": prompt.split("\n", 1)[0][:80],
    }
    content = json.dumps(payload, ensure_ascii=False)
    result = subprocess.run(
        [
            "mavis",
            "communication",
            "send",
            "--from",
            PARENT,
            "--to",
            PARENT,
            "--command",
            "spawn",
            "--content",
            content,
        ],
        capture_output=True,
        text=True,
        cwd="/Users/samvelstepanyan/Documents/Odoo Arm",
    )
    if result.returncode != 0:
        return {"error": result.stderr.strip() or result.stdout.strip()}
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        return {"raw": result.stdout}


def main():
    with open(PLAN) as f:
        plan = yaml.safe_load(f)

    tasks = [t for t in plan["tasks"] if t.get("assigned_to") == "coder"]
    print(f"Spawning {len(tasks)} parallel coder workers...")
    print()

    spawned = []
    for t in tasks:
        track_id = t["id"]
        title = TRACK_PREFIX.get(track_id, track_id)
        # Add header to prompt with track ID so worker reports back with it
        full_prompt = (
            f"You are working on {title}.\n\n"
            f"PROJECT: A1 Suite, built on Odoo Community 19 — workspace /Users/samvelstepanyan/Documents/Odoo Arm\n"
            f"BRANCH: feature/a1-suite-v2 (already checked out; commit your work here)\n"
            f"PARENT SESSION: {PARENT}\n"
            f"REPORT BACK WHEN DONE: send `mavis communication send --from <YOUR_SESSION_ID> "
            f"--to {PARENT} --command prompt --content \"<TRACK_ID> complete: <one-paragraph summary with files created, test count, deviations>\"`\n\n"
            f"PLAN YAML: {PLAN}\n\n"
            f"---\n\n"
            f"{t['prompt']}\n\n"
            f"---\n\n"
            f"FINAL REMINDERS:\n"
            f"- Do NOT push to remote.\n"
            f"- Do NOT modify files outside your coordination rule.\n"
            f"- Commit your work with a descriptive message before reporting back.\n"
            f"- Report back even if blocked — partial progress is more useful than silence.\n"
        )
        print(f"=== Spawning {track_id} ===")
        result = spawn("coder", full_prompt)
        if "error" in result:
            print(f"  ERROR: {result['error']}")
            spawned.append({"track_id": track_id, "error": result["error"]})
        elif "sessionId" in result.get("data", {}):
            sid = result["data"]["sessionId"]
            print(f"  Spawned: {sid}")
            spawned.append({"track_id": track_id, "session_id": sid})
        else:
            print(f"  Unexpected: {result}")
            spawned.append({"track_id": track_id, "raw": result})
        # small delay to avoid hammering the daemon
        time.sleep(0.5)

    print()
    print("=== Summary ===")
    print(json.dumps(spawned, indent=2))

    # Write the spawn record to a file for reference
    with open(
        "/Users/samvelstepanyan/Documents/Odoo Arm/.mavis/plans/spawned-workers.json",
        "w",
    ) as f:
        json.dump(spawned, f, indent=2)


if __name__ == "__main__":
    main()
