import pytest
from logic_engine.orchestrator import AgentOrchestrator
import os

@pytest.mark.asyncio
async def test_static_discovery_populates_vault():
    # Mocking the codebase client to avoid index issues in test
    class MockCodebase:
        def get_architecture(self): return {}
        def search(self, query, search_type): return []
        
    orchestrator = AgentOrchestrator(project_name="test_project")
    orchestrator.memory.codebase = MockCodebase()
    
    # Simulate a state where we just received a repo path
    state = {"target_script": "index.php", "context": {}, "findings": []}
    
    # Run the new static_discovery node
    new_state = await orchestrator.static_discovery(state)
    
    # Assert that Vault/States or Vault/Code was written to
    assert os.path.exists("Vault/States/business_logic_model.json")
