import pytest
from unittest.mock import patch
import logic_engine

@pytest.mark.asyncio
async def test_patch_agent_config():
    print(f"DEBUG: logic_engine file: {logic_engine.__file__}")
    with patch("logic_engine.orchestrator.AgentConfig") as MockAgentConfig:
        MockAgentConfig.get_llm.return_value = "mocked_llm"
        from logic_engine.orchestrator import AgentOrchestrator
        orchestrator = AgentOrchestrator()
        assert orchestrator.llm == "mocked_llm"
