import pytest
import os
import sys
import asyncio
from logic_engine.agent_config import AgentConfig
from scripts.agents.state_diagram_builder import StateDiagramBuilder

# Ensure project root is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

@pytest.mark.asyncio
async def test_fsm_links_states_by_prerequisites():
    llm = AgentConfig.get_llm("reasoning")
    builder = StateDiagramBuilder(llm)
    
    rules = [
        {
            "id": "AUTH-1",
            "condition": "User provides valid credentials",
            "enforcement_point": "login.php",
            "sink": "Authenticated State",
            "confidence": 1.0,
            "prerequisites": []
        },
        {
            "id": "CSRF-1",
            "condition": "User attempts password change",
            "enforcement_point": "vulnerabilities/csrf/source/low.php",
            "sink": "Sensitive Database Update",
            "confidence": 1.0,
            "prerequisites": ["AUTH-1"]
        }
    ]
    
    print("\n[*] Building FSM from rules with prerequisites...")
    fsm = await builder.build(rules, "test_target")
    
    print(f"[+] FSM states: {fsm['states']}")
    print(f"[+] FSM transitions:")
    for t in fsm['transitions']:
        print(f"  - {t['from']} -> {t['to']} (Guard: {t['guard']})")
        
    # We expect a transition from an Authenticated state to a Target state
    found_sequence = False
    for t in fsm['transitions']:
        if "Authenticated" in t['from'] and t['guard'] == "CSRF-1":
            found_sequence = True
            
    # Or more generally: look for a path where AUTH-1 is first, then CSRF-1
    # For now, just check if the guard CSRF-1 is attached to a transition from a state other than initial
    has_chained_transition = any(t['from'] != "[*]" and "CSRF-1" in t['guard'] for t in fsm['transitions'])
    
    assert has_chained_transition, "FSM did not correctly chain states based on prerequisites"
