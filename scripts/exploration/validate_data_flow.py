import asyncio
import os
import sys
import json
from interface.memory.codebase import CodebaseMemoryClient
from logic_engine.agent_config import AgentConfig
from scripts.agents.data_flow_agent import DataFlowAgent

# Ensure project root is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

async def validate_data_flow():
    repo_path = "/home/kali/Desktop/mac-blm-dast/eval/dvwa"
    target_name = "home-kali-Desktop-mac-blm-dast-eval-dvwa"
    
    print(f"[*] Validating DataFlowAgent for {target_name}")
    codebase = CodebaseMemoryClient(project_name=target_name, root_path=repo_path)
    llm = AgentConfig.get_llm("reasoning")
    
    agent = DataFlowAgent(codebase, llm)
    
    # 1. Trace CSRF flow
    # Note: low.php is where the sink is, but index.php is the entrypoint
    entrypoint = "vulnerabilities/csrf/index.php"
    print(f"\n[>] Tracing flow for entrypoint: {entrypoint}")
    
    result = await agent.trace_flow(entrypoint, target_name)
    
    print(f"\n[+] Data Flow Results for {entrypoint}:")
    for flow in result["flows"]:
        print(f"  - {flow['source']} -> {flow['destination']} ({flow['type']})")
    
    # 2. Check if we found any sinks
    has_sink = any(f['type'] == "DATA_SINK" for f in result["flows"])
    print(f"\n[*] Sink identified: {'Yes' if has_sink else 'No'}")
    
    # We'll also try tracing from low.php directly since it contains the procedural logic
    entrypoint2 = "vulnerabilities/csrf/source/low.php"
    print(f"\n[>] Tracing flow for specific logic file: {entrypoint2}")
    result2 = await agent.trace_flow(entrypoint2, target_name)
    for flow in result2["flows"]:
        print(f"  - {flow['source']} -> {flow['destination']} ({flow['type']})")

if __name__ == "__main__":
    asyncio.run(validate_data_flow())
