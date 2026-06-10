import asyncio
import os
import sys
import json
from interface.memory.codebase import CodebaseMemoryClient
from logic_engine.agent_config import AgentConfig
from scripts.agents.business_rule_extractor import BusinessRuleExtractor

# Ensure project root is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

async def discover_global_infrastructure():
    repo_path = "/home/kali/Desktop/mac-blm-dast/eval/dvwa"
    target_name = "home-kali-Desktop-mac-blm-dast-eval-dvwa"
    
    print(f"[*] Discovering Global Infrastructure for {target_name}")
    codebase = CodebaseMemoryClient(project_name=target_name, root_path=repo_path)
    llm = AgentConfig.get_llm("reasoning")
    extractor = BusinessRuleExtractor(codebase_client=codebase, llm=llm)

    # 1. Focus on root-level and includes/ directory
    # These contain the global state management and gatekeepers
    infra_paths = ["", "dvwa/includes", "config"]
    
    infra_rules = []
    
    for path in infra_paths:
        print(f"\n[>] Extracting infrastructure rules from: {path if path else 'root'}...")
        # Use name_pattern to find files in these dirs, then search code within them
        rules = await extractor.extract(f"{target_name}/infra/{path}", category_path=path)
        print(f"  - Extracted {len(rules)} global rules.")
        infra_rules.extend(rules)

    print(f"\n[+] Total Infrastructure Rules identified: {len(infra_rules)}")
    for r in infra_rules:
        print(f"  - [{r['id']}] {r['condition']} (at {r['enforcement_point']})")
    
    return infra_rules

if __name__ == "__main__":
    asyncio.run(discover_global_infrastructure())
