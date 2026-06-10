import os
import sys
import json
import asyncio

# Ensure project root is in python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from interface.memory.codebase import CodebaseMemoryClient
from logic_engine.agent_config import AgentConfig
from scripts.agents.business_rule_extractor import BusinessRuleExtractor

async def discover_all_challenges():
    repo_path = "/home/kali/Desktop/mac-blm-dast/eval/dvwa"
    target_name = "home-kali-Desktop-mac-blm-dast-eval-dvwa"
    
    print(f"[*] Starting All-Challenges Discovery for {target_name}")
    codebase = CodebaseMemoryClient(project_name=target_name, root_path=repo_path)
    llm = AgentConfig.get_llm("reasoning")
    extractor = BusinessRuleExtractor(codebase_client=codebase, llm=llm)

    # 1. Identify all vulnerability categories from the file system/graph
    vulnerabilities_dir = os.path.join(repo_path, "vulnerabilities")
    categories = [d for d in os.listdir(vulnerabilities_dir) if os.path.isdir(os.path.join(vulnerabilities_dir, d))]
    
    print(f"[+] Identified {len(categories)} vulnerability categories: {', '.join(categories)}")

    all_rules = []
    
    # 2. For each category, extract specific rules
    for cat in sorted(categories):
        print(f"\n[>] Processing category: {cat}...")
        try:
            # We pass the category path to the extractor
            cat_path = f"vulnerabilities/{cat}"
            rules = await extractor.extract(f"{target_name}/{cat}", category_path=cat_path)
            print(f"  - Extracted {len(rules)} rules for {cat}:")
            for r in rules:
                print(f"    * [{r['id']}] {r['condition']}")
                if r.get('prerequisites'):
                    print(f"      - Prereqs: {r['prerequisites']}")
            all_rules.extend(rules)
        except Exception as e:
            print(f"  - [!] Error processing {cat}: {e}")

    print(f"\n[+] Total rules extracted across all challenges: {len(all_rules)}")
    # Here we would build the FSM and Vault entries

if __name__ == "__main__":
    asyncio.run(discover_all_challenges())
