import asyncio
import os
import sys
import json
from interface.memory.codebase import CodebaseMemoryClient
from logic_engine.agent_config import AgentConfig

# Ensure project root is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

async def trace_from_root():
    repo_path = "/home/kali/Desktop/mac-blm-dast/eval/dvwa"
    target_name = "home-kali-Desktop-mac-blm-dast-eval-dvwa"
    
    print(f"[*] Tracing Data Flow from ROOT for {target_name}")
    codebase = CodebaseMemoryClient(project_name=target_name, root_path=repo_path)
    
    # 1. Starting at root index.php
    root_entry = "index.php"
    print(f"\n[>] Entrypoint: {root_entry}")
    
    # Let's find what this root file includes/calls
    # Use search_code to see inclusions
    inclusions = codebase.search(query="require|include", search_type="code", file_pattern=root_entry)
    print("\n[+] Inclusions in index.php:")
    for inc in inclusions:
        print(f"  - {inc.get('code').strip()}")

    # 2. Trace the main security gatekeeper identified earlier: dvwaPageStartup
    print("\n[>] Tracing gatekeeper: dvwaPageStartup...")
    res = codebase.trace_call_path(function_name="dvwaPageStartup", direction="both")
    
    # Handle version schema
    nodes = res.get('nodes', [])
    if not nodes:
        nodes = res.get('callers', []) + res.get('callees', [])
        
    print(f"[+] Found {len(nodes)} nodes in gatekeeper call graph.")
    for n in nodes[:10]:
        print(f"  - {n.get('name')} in {n.get('file')}")

    # 3. See how it leads to vulnerabilities
    print("\n[>] Searching for routing to vulnerabilities...")
    vulnerability_routing = codebase.search(query="vulnerabilities/", search_type="code", limit=10)
    for vr in vulnerability_routing:
        print(f"  - Routing logic found in: {vr.get('file')} (Line: {vr.get('line')})")
        # print(f"    Code: {vr.get('code').strip()}")

if __name__ == "__main__":
    asyncio.run(trace_from_root())
