import os
import sys
import json

# Ensure project root is in python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

from interface.memory.codebase import CodebaseMemoryClient

def explore_dvwa_entrypoints():
    repo_path = "/home/kali/Desktop/mac-blm-dast/eval/dvwa"
    target_name = "home-kali-Desktop-mac-blm-dast-eval-dvwa"
    
    print(f"[*] Exploring DVWA entrypoints for project: {target_name}")
    codebase = CodebaseMemoryClient(project_name=target_name, root_path=repo_path)
    
    # 1. Get all File nodes ending in index.php
    print("\n[+] Searching for all index.php files...")
    all_files = codebase.search(name_pattern=".*index\\.php$", label="File", search_type="graph", limit=100)
    
    if not isinstance(all_files, list):
        print(f"[-] Error or no results: {all_files}")
        return

    print(f"[+] Found {len(all_files)} potential entry points:")
    for f in all_files:
        path = f.get("file_path") or f.get("name")
        print(f"  - {path}")

    # 2. Search for common logic triggers
    print("\n[+] Searching for 'switch( dvwaSecurityLevelGet() )' to find challenge entrypoints...")
    logic_triggers = codebase.search(query="dvwaSecurityLevelGet", search_type="code", limit=50)
    
    if isinstance(logic_triggers, list):
        # Deduplicate files containing the trigger
        trigger_files = sorted(list(set(t.get("file") for t in logic_triggers if t.get("file"))))
        print(f"[+] Found {len(trigger_files)} files containing security level logic:")
        for tf in trigger_files:
            print(f"  - {tf}")
    else:
        print("[-] No security level triggers found via semantic search.")

if __name__ == "__main__":
    explore_dvwa_entrypoints()
