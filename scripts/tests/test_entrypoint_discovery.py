import pytest
import os
import sys
import asyncio
from interface.memory.codebase import CodebaseMemoryClient

# Ensure project root is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

@pytest.mark.asyncio
async def test_discover_all_dvwa_challenges():
    from scripts.agents.entrypoint_discovery import EntrypointDiscovery
    client = CodebaseMemoryClient(project_name="home-kali-Desktop-mac-blm-dast-eval-dvwa")
    discovery = EntrypointDiscovery(client)
    challenges = await discovery.find_all("vulnerabilities")
    
    print(f"\n[+] Discovered {len(challenges)} challenges:")
    for c in challenges:
        print(f"  - {c['name']} at {c['path']}")
        
    # Should find at least 15 directories (brute, csrf, sqli, etc.)
    assert len(challenges) >= 15
    assert any("csrf" in c['path'] for c in challenges)
    assert any("sqli" in c['path'] for c in challenges)
