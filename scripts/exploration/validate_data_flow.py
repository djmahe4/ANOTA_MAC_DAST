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
    
    codebase = CodebaseMemoryClient(project_name=target_name, root_path=repo_path)
    llm = AgentConfig.get_llm("reasoning")
    
    agent = DataFlowAgent(codebase, llm)
    
    print("\n[>] Testing authbypass flow...")
    result = await agent.map_challenge_flow("vulnerabilities/authbypass")
    
    print(json.dumps(result, indent=2))

if __name__ == "__main__":
    asyncio.run(validate_data_flow())
