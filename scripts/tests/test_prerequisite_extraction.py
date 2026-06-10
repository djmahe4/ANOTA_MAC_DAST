import pytest
import os
import sys
import asyncio
from interface.memory.codebase import CodebaseMemoryClient
from logic_engine.agent_config import AgentConfig
from scripts.agents.business_rule_extractor import BusinessRuleExtractor

# Ensure project root is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

@pytest.mark.asyncio
async def test_csrf_rule_has_auth_prerequisite():
    client = CodebaseMemoryClient(project_name="home-kali-Desktop-mac-blm-dast-eval-dvwa")
    llm = AgentConfig.get_llm("reasoning")
    extractor = BusinessRuleExtractor(client, llm)
    
    print("\n[*] Extracting rules for CSRF...")
    rules = await extractor.extract("home-kali-Desktop-mac-blm-dast-eval-dvwa/csrf", category_path="vulnerabilities/csrf")
    
    print(f"[+] Extracted {len(rules)} rules:")
    found_prereq = False
    for r in rules:
        print(f"  - [{r['id']}] {r['condition']}")
        print(f"    Prereqs: {r['prerequisites']}")
        if r['prerequisites'] and any("AUTH" in str(p).upper() for p in r['prerequisites']):
            found_prereq = True
            
    assert found_prereq, "No AUTH prerequisite found in extracted rules"
