import os
import sys
import json

# Ensure project root is in python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from interface.memory.codebase import CodebaseMemoryClient

async def explore_csrf_data_flow():
    repo_path = "/home/kali/Desktop/mac-blm-dast/eval/dvwa"
    target_name = "home-kali-Desktop-mac-blm-dast-eval-dvwa"
    
    print(f"[*] Exploring CSRF Data Flow in DVWA")
    codebase = CodebaseMemoryClient(project_name=target_name, root_path=repo_path)
    
    # 1. Trace calls from vulnerabilities/csrf/index.php
    # Wait, trace_call_path takes a function name, not a file.
    # We need to find functions defined in that file first.
    
    print("\n[+] Searching for logic in vulnerabilities/csrf/index.php...")
    res = codebase.search(query="password_new", search_type="code", limit=5)
    
    for r in res:
        print(f"  - File: {r.get('file')}, Line: {r.get('line')}")
        # print(f"    Code: {r.get('code')}")

    # 2. Get architecture hotspots
    print("\n[+] Checking hotspots in architecture...")
    arch = codebase.get_architecture()
    hotspots = arch.get("hotspots", [])
    for h in hotspots[:5]:
        print(f"  - Hotspot: {h['name']} (Fan-in: {h['fan_in']})")

if __name__ == "__main__":
    import asyncio
    asyncio.run(explore_csrf_data_flow())
