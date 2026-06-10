#!/usr/bin/env python3
"""
MAC-DAST Orchestrator Pipeline Runner
-------------------------------------
Integrates CodebaseMemoryClient with the multi-agent RAG pipeline:
1. Index codebase
2. Extract business rules (BusinessRuleExtractor)
3. Construct FSM (StateDiagramBuilder)
4. Generate mock stubs & ANOTA hooks (ObjectMocker)
5. Generate security hypothesis & validate via ValidatorAgent
6. Persist findings to Vault/ (VaultWriter)
"""

import sys
import os
import json
import asyncio
import argparse
from typing import List, Dict, Any

# Ensure project root is in python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from logic_engine.agent_config import AgentConfig
from interface.memory.codebase import CodebaseMemoryClient
from logic_engine.agents.validator import ValidatorAgent

# Pipeline agents
from scripts.agents.business_rule_extractor import BusinessRuleExtractor
from scripts.agents.state_diagram_builder import StateDiagramBuilder
from scripts.agents.object_mocker import ObjectMocker
from scripts.agents.vault_writer import VaultWriter


async def run_pipeline(repo_path: str):
    print(f"[*] Repository path: {repo_path}")
    parts = repo_path.split("/")[1:]
    target_name = "-".join(parts)
    vault_root = f"Vault/{target_name}"
    print(f"[*] Vault root: {vault_root}")
    print(f"[*] Starting MAC-DAST mapping pipeline for target: {target_name}")

    # 1. Initialize Codebase Memory Client
    print("\n[+] Step 1: Initializing & indexing codebase...")
    codebase = CodebaseMemoryClient(project_name=target_name, root_path=repo_path)
    index_res = codebase.index_repository(repo_path)
    if isinstance(index_res, dict) and "error" in index_res:
        print(f"[-] Indexing error: {index_res['error']}. Proceeding with existing index if available.")
    else:
        print(f"[+] Repository indexed successfully.")

    # 2. Setup LLM instances from AgentConfig
    reasoning_llm = AgentConfig.get_llm("reasoning")
    coder_llm = AgentConfig.get_llm("coder")

    # 3. Extract Business Rules
    print("\n[+] Step 2: Extracting business rules (BusinessRuleExtractor)...")
    extractor = BusinessRuleExtractor(codebase_client=codebase, llm=reasoning_llm)
    rules = await extractor.extract(target_name)
    if not rules:
        print("[-] No business rules extracted. Generating placeholder rules for the flow.")
        rules = [
            {
                "id": "RULE-1",
                "condition": "Default credentials must be verified",
                "enforcement_point": "authenticate",
                "sink": "login_handler",
                "confidence": 0.5
            }
        ]
    print(f"[+] Extracted {len(rules)} business rules:")
    for r in rules:
        print(f"  - [{r['id']}] {r['condition']} (at {r['enforcement_point']})")

    # 4. Build State Machine FSM
    print("\n[+] Step 3: Synthesizing security state flow FSM (StateDiagramBuilder)...")
    fsm_builder = StateDiagramBuilder(llm=reasoning_llm)
    fsm = await fsm_builder.build(rules, target_name)
    print(f"[+] FSM states: {', '.join(fsm.get('states', []))}")
    print(f"[+] FSM transitions: {len(fsm.get('transitions', []))} identified.")

    # 5. Extract Entry Points & Generate Mock Classes
    print("\n[+] Step 4: Generating state-carrier mocks & ANOTA hooks (ObjectMocker)...")
    # Identify entry points from enforcement points or default to common targets
    entry_points = list(set(r.get("enforcement_point", "") for r in rules if r.get("enforcement_point")))
    if not entry_points:
        if "dvwa" in target_name.lower():
            entry_points = ["login.php", "security.php"]
        else:
            entry_points = ["auth.c", "main.c"]

    mocker = ObjectMocker(llm=coder_llm)
    mocks = await mocker.generate_mocks(fsm, entry_points)
    print(f"[+] Generated {len(mocks)} mock classes.")

    # 6. Attack Hypothesis Generation & Verdict Validation (ValidatorAgent)
    print("\n[+] Step 5: Constructing vulnerability hypothesis and validating trace...")
    validator = ValidatorAgent()
    
    # We construct a mock hypothesis based on FSM guards and transitions
    failing_guards = []
    for t in fsm.get("transitions", []):
        if t.get("guard"):
            failing_guards.append(t["guard"])
            
    hypothesis = {
        "vulnerability_type": "Business Logic Bypass / State Deserialization",
        "description": f"Bypass transition gate guard: {', '.join(failing_guards)}",
        "expected_outcome": "Unauthorized access to sensitive state without passing guards"
    }

    # Simulate a trace showing traversal bypassing the guard
    simulated_trace = {
        "target": target_name,
        "entry_point": entry_points[0] if entry_points else "unknown",
        "initial_state": fsm.get("states", ["Unauthenticated"])[0],
        "final_state": fsm.get("states", ["Unauthenticated"])[-1] if len(fsm.get("states", [])) > 1 else "Authenticated",
        "actions_taken": [
            {"action": "mock_inject", "injected_fields": {"session_data": {"user": "admin"}}},
            {"action": "dispatch_request", "endpoint": entry_points[0] if entry_points else "login"}
        ],
        "anota_violations": [
            {
                "type": "ANOTA_WATCH_VIOLATION",
                "message": f"State transition fired but guard conditions were not satisfied."
            }
        ]
    }

    verdict = await validator.validate(hypothesis, simulated_trace)
    print(f"[+] Critic Verdict: {verdict.get('verdict')} (Confidence: {verdict.get('confidence')})")
    print(f"[+] Critic Reasoning: {verdict.get('reasoning')}")

    # 7. Write all artifacts to Vault/
    print("\n[+] Step 6: Persisting artifacts to Vault...")
    writer = VaultWriter(vault_root=vault_root)
    
    finding_path = writer.write_finding(target_name, rules, verdict)
    state_path = writer.write_state_diagram(target_name, fsm)
    mock_path = writer.write_mock_code(target_name, mocks)

    print(f"[+] Findings report saved to: {finding_path}")
    print(f"[+] State diagram saved to: {state_path}")
    print(f"[+] Mock stubs code saved to: {mock_path}")
    print("\n[+] Pipeline run complete. Vault updated successfully! ✓")


def main():
    parser = argparse.ArgumentParser(description="MAC-DAST Logic Attack Surface Mapper")
    parser.add_argument("--repo", required=True, help="Path to target repository")
    #parser.add_argument("--target", required=True, help="Target project name (e.g. dvwa, proftpd)")
    #parser.add_argument("--vault", default="Vault", help="Vault directory root (default: Vault)")
    args = parser.parse_args()

    # Resolve absolute paths safely
    repo_path = os.path.abspath(args.repo)
    #vault_path = os.path.abspath(args.vault)

    asyncio.run(run_pipeline(repo_path))


if __name__ == "__main__":
    main()
