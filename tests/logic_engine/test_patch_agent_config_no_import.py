import pytest
from unittest.mock import patch

@pytest.mark.asyncio
async def test_patch_agent_config():
    # Do NOT import logic_engine here, let patch do it
    with patch("logic_engine.orchestrator.AgentConfig") as MockAgentConfig:
        MockAgentConfig.get_llm.return_value = "mocked_llm"
        from logic_engine.orchestrator import AgentOrchestrator
        orchestrator = AgentOrchestrator()
        assert orchestrator.llm == "mocked_llm"
