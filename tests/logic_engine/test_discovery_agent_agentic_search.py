import unittest
import json
import sys
from unittest.mock import MagicMock, AsyncMock

# Mock the missing module before importing the agent
mock_langchain_ollama = MagicMock()
sys.modules["langchain_ollama"] = mock_langchain_ollama

from logic_engine.agents.discovery import DiscoveryAgent

class TestDiscoveryAgentAgenticSearch(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.memory = MagicMock()
        self.agent = DiscoveryAgent(self.memory)

    async def test_discovery_agent_completes_loop_with_tool_call(self):
        # 1. SETUP
        self.memory.get_context_for_trace.return_value = {"semantic": []}
        self.memory.blm_db.conn.cursor.return_value.fetchall.return_value = []

        # 2. SIMULATE LLM FIRST CALL (Tool Call)
        # We simulate the LLM returning a tool call to the knowledge subagent.
        self.agent.llm = AsyncMock()
        self.agent.llm.ainvoke.side_effect = [
            MagicMock(content='{"tool_calls": [{"name": "ask_knowledge_subagent", "args": {"query": "config"}}] }'),
            MagicMock(content='{"contexts": [{"ENV": {"DBMS": "SQLite"}}], "setup_actions": [], "rationale": "Found via RAG"}')
        ]

        # 3. ACT
        result = await self.agent.get_contexts("dummy-trace")

        # 4. ASSERT
        # Currently, the agent will only call the LLM once and return the tool call JSON.
        # The test will fail because result["contexts"] won't exist.
        self.assertEqual(self.agent.llm.ainvoke.call_count, 2)
        self.assertEqual(result["contexts"][0]["ENV"]["DBMS"], "SQLite")
        self.assertEqual(result["rationale"], "Found via RAG")

if __name__ == "__main__":
    unittest.main()
