import pytest
import os
import sys
import asyncio
from interface.memory.codebase import CodebaseMemoryClient

# Ensure project root is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

@pytest.mark.asyncio
async def test_trace_call_path_from_entrypoint():
    client = CodebaseMemoryClient(project_name="home-kali-Desktop-mac-blm-dast-eval-dvwa")
    
    # We'll try to trace from a known function in CSRF
    # First find functions in vulnerabilities/csrf/source/low.php (wait, it's procedural)
    # Let's trace from dvwaSecurityLevelGet which is a hotspot
    print("\n[*] Tracing call path for dvwaSecurityLevelGet...")
    res = client.trace_call_path(function_name="dvwaSecurityLevelGet", direction="both")
    
    # Check nodes in both possible schemas
    nodes = res.get('nodes', [])
    if not nodes:
        # Version with callers/callees
        nodes = res.get('callers', []) + res.get('callees', [])
    
    print(f"[+] Found {len(nodes)} nodes in call graph")
    
    assert len(nodes) > 0
    # Check if any node is in a known file or has a known name
    assert any("dvwa" in str(n).lower() for n in nodes)
