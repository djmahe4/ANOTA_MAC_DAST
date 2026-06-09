import pytest
from unittest.mock import patch

@pytest.mark.asyncio
async def test_patch_agent_config():
    with patch("logic_engine.orchestrator.AgentConfig") as MockAgentConfig:
        MockAgentConfig.get_llm.return_value = "mocked_llm"
        from logic_engine.orchestrator import AgentOrchestrator
        # We need to be careful because AgentOrchestrator might have already imported AgentConfig
        # if it was imported before the patch.
        # But patch() is used here before AgentOrchestrator is used.
        # Wait, AgentOrchestrator is imported inside the test.
        orchestrator = AgentOrchestrator()
        assert orchestrator.llm == "mocked_llm"
