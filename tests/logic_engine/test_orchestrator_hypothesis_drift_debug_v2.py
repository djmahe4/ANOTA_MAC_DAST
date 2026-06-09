import sys
import os

print(f"DEBUG: sys.path before insert: {sys.path}")
sys.path.insert(0, os.getcwd())
print(f"DEBUG: sys.path after insert: {sys.path}")

try:
    import logic_engine
    print(f"DEBUG: logic_engine file: {logic_engine.__file__}")
    from logic_engine.orchestrator import AgentOrchestrator
    print("Import successful")
except Exception as e:
    print(f"Import failed: {e}")
    import traceback
    traceback.print_exc()

import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

@pytest.mark.asyncio
async def test_orchestrator_preserves_original_trace_id_for_attack_gen():
    # 1. Setup
    db_path = "data/test_blm.db"
    project_name = "test_project"
    
    # We mock the entire dependencies of AgentOrchestrator to isolate the orchestrator logic
    with patch("logic_engine.orchestrator.BLMDatabase"), \
         patch("logic_engine.orchestrator.CodebaseMemoryClient"), \
         patch("logic_engine.orchestrator.MemoryController"), \
         patch("logic_engine.orchestrator.BLMGenerator") as MockGenerator, \
         patch("logic_engine.orchestrator.DiscoveryAgent") as MockDiscovery, \
         patch("logic_engine.orchestrator.AttackGenerator") as MockAttackGen, \
         patch("logic_engine.orchestrator.ValidatorAgent") as MockValidator, \
         patch("logic_engine.orchestrator.ReproGenerator") as MockRepro, \
         patch("logic_engine.orchestrator.KnowledgeAgent") as MockKnowledge, \
         patch("logic_engine.orchestrator.KnowledgeProjector"), \
         patch("logic_engine.orchestrator.AttackExecutor") as MockExecutor, \
         patch("logic_engine.orchestrator.AgentConfig.get_llm"):
         
        orchestrator = AgentOrchestrator(db_path=db_path, project_name=project_name)
         
        # Configure mocks
        # Mocking memory.get_context_for_trace to return a serializable dict
        orchestrator.memory.get_context_for_trace.return_value = {"some": "context"}
    
        # Mocking discovery_agent.get_contexts to return setup_actions
        # First call: original trace (returns setup_actions)
        # Second call: post-setup trace (returns no setup_actions)
        orchestrator.discovery_agent.get_contexts = AsyncMock(side_effect=[
            {"setup_actions": ["action1"], "contexts": [{}]}, 
            {"setup_actions": [], "contexts": [{}]}
        ])
         
        # Ensure projector.vault_root is a valid path for logging
        orchestrator.projector.vault_root = "/tmp"
         
        # Mocking generator.ingest
        orchestrator.generator.ingest = AsyncMock()
         
        # Mocking executor.php_runner.run to avoid ValueError in discovery
        orchestrator.executor.php_runner = MagicMock()
        orchestrator.executor.php_runner.host = "127.0.0.1"
        orchestrator.executor.php_runner.port = 8000
        orchestrator.executor.php_runner.run = MagicMock(return_value=({"status": "ok"}, None))
    
        # Mocking executor.execute to avoid ValueError in validate_attack
        orchestrator.executor.execute = MagicMock(return_value=({"status": "ok"}, None))
    
        # Mocking SetupAgent.execute_actions
        with patch("logic_engine.agents.setup.SetupAgent.execute_actions", new_callable=AsyncMock) as mock_execute:
            mock_execute.return_value = [{"status": "success"}]
            
            # Mocking validator.validate to be async
            orchestrator.validator.validate = AsyncMock(return_value={})

            # Mocking repro_gen.generate to be async
            orchestrator.repro_gen.generate = AsyncMock(return_value="repro_script_content")

            # Mocking knowledge_agent.synthesize to be async
            orchestrator.knowledge_agent.synthesize = AsyncMock(return_value={"title": "test", "rationale": "test", "evidence_summary": "test"})

            # Mocking attack_gen.generate to capture the trace_id
            orchestrator.attack_gen.generate = AsyncMock(return_value={"hypothesis": "test"})

            # 2. Execution
            initial_state = {
                "task": "test task",
                "trace_id": "original-trace",
                "target_script": "test_script.php",
                "context": {"active_env": {}},
                "attack_hypothesis": {},
                "execution_result": {},
                "verdict": {},
                "repro_script": "",
                "findings": [],
                "next_action": ""
            }
            
            await orchestrator.app.ainvoke(initial_state)
    
            # 3. Assertion
            # Currently, it will be called with "original-trace-post-setup"
            # We want it to be called with "original-trace"
            called_trace_id = orchestrator.attack_gen.generate.call_args[0][0]
            assert called_trace_id == "original-trace", f"Expected 'original-trace', but got '{called_trace_id}'"
