#!/usr/bin/env python3
"""
MAC-DAST Orchestrator Pipeline Runner (V2 - Iterative & Robust)
--------------------------------------------------------------
Refactored for autonomous entrypoint traversal, deep data flow mapping,
and real telemetry-driven validation.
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
from interface.php_xdebug.runner import PHPRunner

# Pipeline agents
from scripts.agents.business_rule_extractor import BusinessRuleExtractor
from scripts.agents.state_diagram_builder import StateDiagramBuilder
from scripts.agents.entrypoint_discovery import EntrypointDiscovery
from scripts.agents.data_flow_agent import DataFlowAgent
from scripts.agents.vault_writer import VaultWriter


async def run_pipeline(repo_path: str):
    print(f"[*] Repository path: {repo_path}")
    parts = repo_path.split("/")[1:]
    target_name = "-".join(parts)
    vault_root = f"Vault/{target_name}"
    print(f"[*] Vault root: {vault_root}")
    print(f"[*] Starting MAC-DAST mapping pipeline for target: {target_name}")

    # 1. Initialize Codebase Memory Client & Discovery
    print("\n[+] Step 1: Initializing & discovering entrypoints...")
    codebase = CodebaseMemoryClient(project_name=target_name, root_path=repo_path)
    discovery = EntrypointDiscovery(codebase)
    challenges = await discovery.find_all("vulnerabilities")
    print(f"[+] Discovered {len(challenges)} logical challenges.")

    # 2. Setup LLMs
    reasoning_llm = AgentConfig.get_llm("reasoning")
    coder_llm = AgentConfig.get_llm("coder")
    
    # 4. Global Infra Discovery
    print("\n[+] Step 2: Mapping global infrastructure (AUTH/SESSION/DB)...")
    extractor = BusinessRuleExtractor(codebase_client=codebase, llm=reasoning_llm)
    global_rules = await extractor.extract(f"{target_name}/infra", category_path="dvwa/includes")
    print(f"[+] Extracted {len(global_rules)} global infrastructure rules.")

    # 4.5 REAL SIMULATION WARM-UP (Initialize DB Tables)
    print("\n[+] Step 2.5: Warming up application environment (Initializing DB)...")
    php_runner = PHPRunner()
    php_runner.start_server(repo_path)
    
    # We need to bypass CSRF on setup.php
    print("  [>] Fetching setup.php to extract CSRF token...")
    init_res, init_cookies = await php_runner.run("setup.php", use_http=True, repo_root=repo_path)
    
    import re
    # More robust match for user_token field
    token_match = re.search(r"user_token['\"].*?value=['\"]([a-f0-9]+)['\"]", init_res.get("http_body", ""))
    if not token_match:
        # Try reversed order
        token_match = re.search(r"value=['\"]([a-f0-9]+)['\"].*?user_token", init_res.get("http_body", ""))
    
    user_token = token_match.group(1) if token_match else ""
    
    if user_token:
        print(f"  [+] Extracted user_token: {user_token[:8]}...")
        print("  [>] Triggering database creation with token...")
        setup_res, _ = await php_runner.run(
            "setup.php", 
            params={"POST": {"create_db": "Create / Reset Database", "user_token": user_token}},
            use_http=True,
            repo_root=repo_path,
            session=init_cookies
        )
        if "Database has been created" in setup_res.get("http_body", ""):
            print("  [+] Database tables initialized successfully.")
        else:
            print(f"  [!] Database initialization might have failed (Status {setup_res.get('http_status')}).")
    else:
        print("  [!] Failed to extract user_token from setup.php. DB might be uninitialized.")
        # print(f"  [DEBUG] Body: {init_res.get('http_body')[:500]}")

    # 5. Iterative Challenge Processing

    print("\n[+] Step 3: Iterative Challenge Analysis...")
    flow_agent = DataFlowAgent(codebase, reasoning_llm)
    all_findings = []
    
    # Process all discovered challenges for a full realistic scan
    target_challenges = challenges
    
    for challenge in target_challenges:
        print(f"\n  [>] Analyzing Challenge: {challenge['name']} ({challenge['path']})")
        
        # A. Map Data Flow
        flow_data = await flow_agent.map_challenge_flow(f"vulnerabilities/{challenge['name']}")
        print(f"    - Identified {len(flow_data.get('flows', []))} data flow paths.")
        
        # B. Extract Challenge Rules
        challenge_rules = await extractor.extract(f"{target_name}/{challenge['name']}", 
                                               category_path=f"vulnerabilities/{challenge['name']}")
        
        # C. Synthesize FSM for this specific challenge
        print(f"    - Synthesizing state machine for {challenge['name']}...")
        fsm_builder = StateDiagramBuilder(llm=reasoning_llm)
        combined_rules = global_rules + challenge_rules
        fsm = await fsm_builder.build(combined_rules, f"{target_name}-{challenge['name']}")
        
        # D. Real Telemetry Validation
        print(f"    - Validating identified data flows...")
        php_runner = PHPRunner()
        abs_repo = os.path.abspath(repo_path)
        
        flows = flow_data.get("flows", [])
        if not flows:
            # Fallback to index.php if no flows identified
            flows = [{"target_script": challenge['path'], "http_method": "GET", "payload_type": "form-data"}]

        for flow in flows[:2]: # Limit to top 2 flows for efficiency
            flow_script = flow.get("target_script") or challenge['path']
            # If the LLM returned just 'change_user_details.php' without the folder path, prepend it
            if "/" not in flow_script and flow_script != challenge['path']:
                flow_script = f"vulnerabilities/{challenge['name']}/{flow_script}"
                
            target_script = flow_script
            method = flow.get("http_method") or "GET"
            p_type = flow.get("payload_type") or "form-data"
            
            print(f"     [>] Testing Flow: {flow.get('id')} ({method} {target_script}, Type: {p_type})")
            
            # Solve prerequisites: Inject required state
            injected_env = {
                "DISABLE_AUTHENTICATION": "true", 
                "security": "low",
                "DBMS": "MySQL"
            }
            
            # Construct payload
            params = {}
            if method.upper() == "POST":
                if p_type == "JSON":
                    # Mock a generic JSON payload for IDOR/Bypass tests
                    params = {"POST": json.dumps({"id": "1", "user": "admin", "first_name": "MAC", "surname": "DAST"})}
                else:
                    # Mock a generic form payload
                    params = {"POST": {"submit": "1", "id": "1", "username": "admin", "password": "password"}}
            
            real_trace, _ = await php_runner.run(
                target_script,
                use_http=True,
                repo_root=abs_repo,
                env=injected_env,
                params=params
            )
            
            validator = ValidatorAgent()
            hypothesis = {
                "vulnerability_type": flow.get("vulnerability_type", "Business Logic Abuse"),
                "target_action": target_script,
                "method": method,
                "description": f"Abuse {challenge['name']} logic via {flow.get('id')}.",
                "expected_outcome": "Reach logical sink."
            }
            
            verdict = await validator.validate(hypothesis, real_trace)
            print(f"     [+] Verdict: {verdict.get('verdict')} (Confidence: {verdict.get('confidence')})")
            
            all_findings.append({
                "challenge": challenge['name'],
                "flow_id": flow.get("id"),
                "target": target_script,
                "rules": challenge_rules,
                "fsm": fsm,
                "verdict": verdict,
                "trace": real_trace
            })

    # 5. Persist to Vault
    print("\n[+] Step 4: Persisting findings to Vault...")
    writer = VaultWriter(vault_root=vault_root)
    
    for finding in all_findings:
        # Resolve the specific flow data for this finding
        flow = next((f for f in flow_data.get("flows", []) if f.get("id") == finding.get("flow_id")), None)
        
        writer.write_finding(
            f"{target_name}-{finding['challenge']}-{finding['flow_id']}", 
            finding['rules'], 
            finding['verdict'],
            flow=flow,
            trace=finding.get("trace")
        )
    
    # Save the global FSM for the repo
    writer.write_state_diagram(target_name, fsm)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True)
    args = parser.parse_args()
    asyncio.run(run_pipeline(os.path.abspath(args.repo)))

if __name__ == "__main__":
    main()
