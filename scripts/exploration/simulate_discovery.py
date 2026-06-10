import asyncio
import json
import os
from interface.memory.codebase import CodebaseMemoryClient
from logic_engine.agent_config import AgentConfig
from logic_engine.agents.discovery import DiscoveryAgent
from interface.blm.db import BLMDatabase
from interface.memory.controller import MemoryController
from interface.memory.projector import KnowledgeProjector

async def simulate_discovery():
    repo_path = os.path.abspath("eval/dvwa")
    project_name = "home-kali-Desktop-mac-blm-dast-eval-dvwa"
    db_path = "data/simulation.db"
    
    # Ensure fresh DB for simulation
    if os.path.exists(db_path):
        os.remove(db_path)
    
    codebase = CodebaseMemoryClient(project_name=project_name, root_path=repo_path)
    db = BLMDatabase(db_path)
    projector = KnowledgeProjector()
    memory = MemoryController(db, codebase, projector)
    
    discovery = DiscoveryAgent(memory)
    
    # We'll simulate a trace hit on dvwa/includes/dvwaPage.inc.php
    # which we know contains the authentication logic.
    print("[*] Simulating discovery on dvwaPage.inc.php...")
    
    # We need to manually add a "static_hint" or a "trace" to the memory so the agent sees the code.
    # For simulation, we'll manually ingest a "dummy" trace that includes dvwaPage.inc.php
    with open(os.path.join(repo_path, "dvwa/includes/dvwaPage.inc.php"), "r") as f:
        code = f.read()
    
    # The DiscoveryAgent gets context for a trace_id.
    # Let's create a trace in the DB.
    trace_id = "sim-trace-1"
    cursor = db.conn.cursor()
    cursor.execute("""
        INSERT INTO observations (trace_id, timestamp, source, coverage_data, state_data, events_data)
        VALUES (?, datetime('now'), 'php', ?, ?, ?)
    """, (trace_id, json.dumps({"dvwa/includes/dvwaPage.inc.php": [1, 2, 3]}), json.dumps({"PHP_SELF": "/login.php"}), "[]"))
    db.conn.commit()

    # Now run discovery
    print("[*] Invoking Discovery Agent...")
    result = await discovery.get_contexts(trace_id)
    
    print("\n[+] Discovery Results:")
    print(json.dumps(result, indent=2))
    
    # Check if it identified _DVWA or disable_authentication
    rationale = result.get("rationale", "").lower()
    if "dvwa" in rationale or "authentication" in rationale:
        print("\n[SUCCESS] Discovery agent identified the authentication gatekeeper!")
    else:
        print("\n[FAILURE] Discovery agent missed the gatekeeper.")

if __name__ == "__main__":
    asyncio.run(simulate_discovery())
