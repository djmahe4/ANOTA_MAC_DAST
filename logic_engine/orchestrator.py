from pandas.io.parsers import arrow_parser_wrapper
import json
import os
from typing import TypedDict, List
from langgraph.graph import StateGraph, END
from iii import register_worker, InitOptions
from logic_engine.agent_config import AgentConfig
from interface.blm.db import BLMDatabase
from interface.blm.generator import BLMGenerator
from interface.memory.codebase import CodebaseMemoryClient
from interface.memory.controller import MemoryController
from logic_engine.agents.attack_gen import AttackGenerator
from logic_engine.agents.validator import ValidatorAgent
from logic_engine.agents.executor import AttackExecutor
from logic_engine.agents.repro_gen import ReproGenerator
from logic_engine.agents.discovery import DiscoveryAgent
from logic_engine.agents.logic_model import LogicModelingAgent
from logic_engine.agents.knowledge import KnowledgeAgent
from interface.memory.projector import KnowledgeProjector
from logic_engine.agents.vuln_validation_pipeline import VulnValidationPipeline
import os
import json
from scripts.agents.business_rule_extractor import BusinessRuleExtractor
import os
from datetime import datetime
from datetime import datetime
from logic_engine.agents.setup import SetupAgent
from datetime import datetime
from datetime import datetime
import signal
import time

# Define the shared state for the graph
class AgentState(TypedDict):
    task: str
    trace_id: str
    original_trace_id: str
    target_script: str
    target_queue: List[str] # New: list of discovered entrypoints
    completed_targets: List[str] # New: list of finished targets
    context: dict
    blm: dict
    attack_hypothesis: dict
    execution_result: dict
    verdict: dict
    repro_script: str
    findings: List[str]
    next_action: str

class AgentOrchestrator:
    """
    Supervisor that manages the MAC-DAST agent swarm using LangGraph.
    Integrated with iii-engine for durable execution.
    """
    def __init__(self, project_name="anota_target", repo_path="eval/dvwa", knowledge_base_path="../Qbrain/obsidian_vault", db_path="data/blm.db"):
        self.repo_path = repo_path
        self.knowledge_base_path = knowledge_base_path
        # Read prerequisites
        self.prerequisites = {}
        if os.path.exists(os.path.join(knowledge_base_path, "rules/prerequisites.md")):
            with open(os.path.join(knowledge_base_path, "rules/prerequisites.md"), "r") as f:
                self.prerequisites = f.read()
        # Load Archetypes
        self.archetypes = ""
        if os.path.exists(os.path.join(knowledge_base_path, "rules/archetypes.md")):
            with open(os.path.join(knowledge_base_path, "rules/archetypes.md"), "r") as f:
                self.archetypes = f.read()
        # Load Hotspots
        self.hotspots = ""
        if os.path.exists(os.path.join(knowledge_base_path, "rules/hotspots.md")):
            with open(os.path.join(knowledge_base_path, "rules/hotspots.md"), "r") as f:
                self.hotspots = f.read()
        self.db = BLMDatabase(db_path)
        self.initial_state = None
        self.project_name = project_name
        self.codebase = CodebaseMemoryClient(project_name=project_name, root_path=repo_path)
        self.projector = KnowledgeProjector()
        # Ensure codebase client knows the root path if it can be inferred
        self.memory = MemoryController(self.db, self.codebase, self.projector)
        self.generator = BLMGenerator(db_path=db_path, memory_controller=self.memory)
        self.discovery_agent = DiscoveryAgent(self.memory)
        self.logic_model_agent = LogicModelingAgent(self.memory)
        self.attack_gen = AttackGenerator(self.memory)
        from logic_engine.agents.vuln_validation_pipeline import VulnValidationPipeline
        self.pipeline = VulnValidationPipeline(repo_root=repo_path)
        self.validator = ValidatorAgent()
        self.repro_gen = ReproGenerator()
        self.knowledge_agent = KnowledgeAgent()
        self.projector = KnowledgeProjector()
        self.executor = AttackExecutor(pipeline=self.pipeline)
        self.llm = AgentConfig.get_llm("reasoning")
        self._setup_graph()

    def load_behavioral_models(self):
        behavior_path = os.path.join(self.knowledge_base_path, "behaviors")
        behavioral_models = []
        if os.path.exists(behavior_path):
            for filename in os.listdir(behavior_path):
                if filename.endswith(".md"):
                    with open(os.path.join(behavior_path, filename), "r") as f:
                        behavioral_models.append({"name": filename, "content": f.read()})
        return behavioral_models

    async def static_discovery(self, state: AgentState):
        """
        Phase 1: Queries codebase-memory-mcp to extract the Business Logic Model
        and discovers ALL application entrypoints. Populates the target queue.
        """
        import os
        import json
        
        # 1. Discover all entrypoints via knowledge graph
        all_files = self.memory.codebase.search(name_pattern=".*index\\.php$", label="File", search_type="graph", limit=100)
        
        target_queue = []
        if isinstance(all_files, list):
            for f in all_files:
                path = f.get("file_path") or f.get("name")
                if path and "vulnerabilities" in path:
                    target_queue.append(path)
        
        # 4. Load behavioral models
        behavioral_models = self.load_behavioral_models()
        
        if not target_queue:
            target_queue = [m["name"] for m in behavioral_models]

        # 2. Get architecture overview for initial BLM
        architecture = self.memory.codebase.get_architecture()
        
        # 3. Extract Business Rules across all discovered targets
        from scripts.agents.business_rule_extractor import BusinessRuleExtractor
        extractor = BusinessRuleExtractor(self.codebase, self.llm)
        all_rules = []
        for target_path in target_queue:
            cat = target_path.split("/")[-2] if "/" in target_path else target_path
            rules = await extractor.extract(target_path, category_path=f"vulnerabilities/{cat}")
            all_rules.extend(rules)

        # Construct the initial static BLM with prerequisites
        blm_data = {
            "discovered_targets": target_queue,
            "business_rules": all_rules,
            "architecture": architecture,
            "behavioral_models": behavioral_models
        }
        
        # Ensure Vault directories exist
        os.makedirs("Vault/States", exist_ok=True)
        
        # Populate Vault
        vault_path = "Vault/States/business_logic_model.json"
        with open(vault_path, "w") as f:
            json.dump(blm_data, f, indent=2)
        
        # Log to SessionLog.md
        self._log_agent_turn("static_discovery", state, blm_data)
            
        return {
            "target_queue": target_queue,
            "completed_targets": [],
            "blm": blm_data,
            "next_action": "initial_telemetry_capture" 
        }

    async def initial_telemetry_capture(self, state: AgentState):
        """
        Phase 0: Ensures a baseline trace exists in the database for the current target.
        """
        
        # Initialize environment using prerequisities
        if self.prerequisites:
             print(f"[*] Initializing environment with prerequisites from: {self.knowledge_base_path}/rules/prerequisites.md")
        import os
        from datetime import datetime

        # 1. Pull next target from queue if current target is done or missing
        target_queue = state.get("target_queue", [])
        target_script = state.get("target_script")
        
        if not target_script and target_queue:
            target_script = target_queue[0]
            # Create a unique trace ID for this specific target
            # Use relative path as suffix to avoid collision
            rel_path = os.path.relpath(target_script, self.codebase.root_path).replace("/", "_")
            trace_id = f"init-trace-{rel_path}"
        else:
            trace_id = state.get("trace_id")

        if not target_script:
            return {"next_action": END}

        # Check if already ingested
        observation = self.memory.get_observation(trace_id)
        if not observation:
            print(f" [*] Trace {trace_id} not found, capturing baseline for {target_script}...")
            telemetry, _ = await self.executor.php_runner.run(
                target_script, 
                use_http=True, 
                repo_root=self.codebase.root_path
            )
            telemetry.update({
                "trace_id": trace_id,
                "timestamp": datetime.now().isoformat(),
                "source": "php"
            })
            await self.generator.ingest(telemetry, action_name=target_script)

        return {
            "target_script": target_script,
            "trace_id": trace_id,
            "original_trace_id": trace_id,
            "next_action": "analyze_trace"
        }

    def _setup_graph(self):
        workflow = StateGraph(AgentState)
        # Define Nodes
        workflow.add_node("initial_telemetry_capture", self.initial_telemetry_capture)
        workflow.add_node("static_discovery", self.static_discovery)
        workflow.add_node("analyze_trace", self.analyze_trace)
        workflow.add_node("discovery", self.discovery)
        workflow.add_node("logic_modeling", self.logic_modeling)
        workflow.add_node("generate_attack", self.generate_attack)
        workflow.add_node("validate_attack", self.validate_attack)
        workflow.add_node("promote_knowledge", self.promote_knowledge)

        # Helper for conditional routing
        def router(state):
            next_node = state.get("next_action")
            if next_node == "END" or not next_node:
                return END
            return next_node

        # Define Edges
        workflow.set_entry_point("static_discovery")
        workflow.add_conditional_edges("static_discovery", router)
        workflow.add_conditional_edges("initial_telemetry_capture", router)
        workflow.add_conditional_edges("analyze_trace", router)
        workflow.add_conditional_edges("discovery", router)
        workflow.add_conditional_edges("logic_modeling", router)
        workflow.add_conditional_edges("generate_attack", router)
        workflow.add_conditional_edges("validate_attack", router)
        workflow.add_conditional_edges("promote_knowledge", router)

        self.app = workflow.compile()


    def _log_agent_turn(self, node_name, state, output):
        """
        Logs raw agent interaction to Vault/SessionLog.md for transparency.
        """
        log_path = os.path.join(self.projector.vault_root, "SessionLog.md")
        from datetime import datetime
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        
        # Scrub large context to keep log readable
        clean_state = {k: v for k, v in state.items() if k != "context"}
        
        log_entry = f"""
### [{timestamp}] Node: {node_name}
**State (Scrubbed):**
```json
{json.dumps(clean_state, indent=2)}
```

**Output/Decision:**
```json
{json.dumps(output, indent=2)}
```
---
"""
        with open(log_path, "a") as f:
            f.write(log_entry)

    async def analyze_trace(self, state: AgentState):
        """
        Agent node: Examines a dynamic execution trace and static code hints.
        """
        try:
            trace_id = state["trace_id"]
            context = await self.memory.get_context_for_trace(trace_id)
            res = {
                "context": context,
                "next_action": "discovery"
            }
            self._log_agent_turn("analyze_trace", state, res)
            return res
        except Exception as e:
            print(f" [!] Error in analyze_trace node: {e}")
            return {
                "findings": state.get("findings", []) + [f"Analysis failed: {str(e)}"],
                "next_action": END
            }

    async def discovery(self, state: AgentState):
        """
        Agent node: Discovers execution contexts (env, globals) and required setup actions.
        """
        try:
            # Capture the original trace ID before any potential overwrites
            original_trace_id = state.get("original_trace_id")
            if not original_trace_id:
                original_trace_id = state["trace_id"]
            trace_id = state["trace_id"]
            current_trace_id = trace_id
            
            results = await self.discovery_agent.get_contexts(trace_id)
            setup_actions = results.get("setup_actions", []) if isinstance(results, dict) else []
            contexts = results.get("contexts", [{}]) if isinstance(results, dict) else results if isinstance(results, list) else [{}]
            current_trace_id = trace_id
            if setup_actions:
                print(f" [*] Discovery Agent identified setup requirements: {setup_actions}")
                from logic_engine.agents.setup import SetupAgent
                setup_agent = SetupAgent(self.codebase.root_path)
                # Use the local runner's base URL
                base_url = f"http://{self.executor.php_runner.host}:{self.executor.php_runner.port}"
                setup_results = await setup_agent.execute_actions(setup_actions, base_url=base_url)
                for sr in setup_results:
                    print(f"  -> {sr}")
                # If a setup action occurred, we MUST re-run the baseline trace and re-discover
                target_script = state.get("target_script")
                if target_script:
                    print(f" [*] Re-running baseline trace on {target_script} after setup...")
                    from datetime import datetime
                    post_setup_trace_id = trace_id + "-post-setup"
                    active_env = contexts[0] if contexts else {}
                    telemetry, _ = await self.executor.php_runner.run(target_script, params=active_env, use_http=True, repo_root=self.codebase.root_path)
                    telemetry.update({
                        "trace_id": post_setup_trace_id,
                        "timestamp": datetime.now().isoformat(),
                        "source": "php"
                    })
                    # We need BLMGenerator to ingest this new telemetry
                    await self.generator.ingest(telemetry, action_name=target_script)
                    print(f" [*] Re-running discovery on post-setup trace...")
                    post_results = await self.discovery_agent.get_contexts(post_setup_trace_id)
                    contexts = post_results.get("contexts", [{}]) if isinstance(post_results, dict) else post_results if isinstance(post_results, list) else [{}]
                    # Update the trace_id
                    current_trace_id = post_setup_trace_id
            # Update state with the first (most likely) context
            active_env = contexts[0] if contexts else {}
            
            # Project detected targets to Vault/Actions/
            if "targets" in active_env:
                for target in active_env["targets"]:
                    self.projector.materialize_action(target.replace("/", "_"), f"Discovered target path: {target}")

            # FINAL RE-RUN: Ensure we have a trace that actually reflects this active_env
            # This guarantees the AttackGenerator sees the deepest possible code path (e.g. bypassing login)
            target_script = state.get("target_script")
            if target_script:
                print(f" [*] Final baseline trace re-run with active_env to capture deep logic...")
                from datetime import datetime
                final_trace_id = current_trace_id + "-final"
                telemetry, _ = await self.executor.php_runner.run(
                    target_script, 
                    params=active_env, 
                    use_http=True, 
                    repo_root=self.codebase.root_path
                )
                telemetry.update({
                    "trace_id": final_trace_id,
                    "timestamp": datetime.now().isoformat(),
                    "source": "php"
                })
                await self.generator.ingest(telemetry, action_name=target_script)
                current_trace_id = final_trace_id
            # Create a clean copy of the context to avoid side-effects
            new_context = state["context"].copy()
            new_context["active_env"] = active_env
            res = {
                "trace_id": current_trace_id,
                "original_trace_id": original_trace_id,
                "context": new_context,
                "next_action": "logic_modeling"
            }
            self._log_agent_turn("discovery", state, res)
            return res
        except Exception as e:
            print(f" [!] Error in discovery node: {e}")
            return {
                "findings": state.get("findings", []) + [f"Discovery failed: {str(e)}"],
                "next_action": END
            }

    async def logic_modeling(self, state: AgentState):
        """
        Agent node: Builds a target-agnostic Business Logic Model.
        """
        try:
            trace_id = state["trace_id"]
            print(f" [*] Building Business Logic Model from trace ID: '{trace_id}'...")
            blm = await self.logic_model_agent.build_model(trace_id)
            print(f" [*] BLM Flow: {blm.get('logic_flow')}")
            res = {
                "blm": blm,
                "next_action": "generate_attack"
            }
            self._log_agent_turn("logic_modeling", state, res)
            return res
        except Exception as e:
            print(f" [!] Error in logic_modeling node: {e}")
            return {
                "findings": state.get("findings", []) + [f"Modeling failed: {str(e)}"],
                "next_action": END
            }

    async def generate_attack(self, state: AgentState):
        """
        Agent node: Synthesizes a logic exploit based on the BLM.
        """
        try:
            trace_id = state.get("original_trace_id", state["trace_id"])
            hypothesis = await self.attack_gen.generate(trace_id, state["task"], blm=state.get("blm"))
            res = {
                "attack_hypothesis": hypothesis,
                "next_action": "validate_attack"
            }
            self._log_agent_turn("generate_attack", state, res)
            return res
        except Exception as e:
            print(f" [!] Error in generate_attack node: {e}")
            return {
                "findings": state.get("findings", []) + [f"Generation failed: {str(e)}"],
                "next_action": END
            }

    async def validate_attack(self, state: AgentState):
        """
        Agent node: Executes the attack (including pre-steps) and reality-checks the result.
        """
        try:
            hypothesis = state["attack_hypothesis"]
            # Determine execution context from state
            env_context = state["context"].get("active_env", {})
            session = state["context"].get("session", {})
            # 1. Handle Pre-Steps (State Discovery)
            if "pre_step" in hypothesis and hypothesis["pre_step"]:
                print(f" [*] Executing Pre-Step: {hypothesis['pre_step'].get('target_action')}")
                _, session = await self.executor.execute(
                    hypothesis["pre_step"], 
                    repo_root=self.codebase.root_path,
                    env=env_context
                )
            # 2. Execute Main Attack with session and env
            execution_trace, _ = await self.executor.execute(
                hypothesis, 
                session=session, 
                repo_root=self.codebase.root_path,
                env=env_context
            )
            # 3. Validate result
            verdict = await self.validator.validate(hypothesis, execution_trace)
            repro_script = ""
            findings = list(state.get("findings", []))
            if verdict.get("verdict") == "Valid":
                findings.append(f"CRITICAL: {verdict.get('reasoning')}")
                # 3. Generate reproduction script
                repro_script = await self.repro_gen.generate(hypothesis, execution_trace, verdict)
            res = {
                "execution_result": execution_trace,
                "verdict": verdict,
                "repro_script": repro_script,
                "findings": findings,
                "next_action": "promote_knowledge"
            }
            self._log_agent_turn("validate_attack", state, res)
            return res
        except Exception as e:
            print(f" [!] Error in validate_attack node: {e}")
            return {
                "findings": state.get("findings", []) + [f"Validation failed: {str(e)}"],
                "next_action": END
            }

    async def promote_knowledge(self, state: AgentState):
        """
        Agent node: Curates confirmed finding into the Obsidian Vault and moves to next target.
        """
        try:
            verdict = state.get("verdict", {})
            if verdict.get("verdict") == "Valid":
                # 1. Synthesize human-readable rationale
                summary = await self.knowledge_agent.synthesize(
                    state["attack_hypothesis"],
                    state["execution_result"],
                    verdict
                )
                # 2. Project into Vault
                promotion_data = {
                    "id": state["trace_id"],
                    "title": summary.get("title", "Confirmed Logic Flaw"),
                    "target": state["attack_hypothesis"].get("target_action"),
                    "confidence": verdict.get("confidence"),
                    "model": AgentConfig.REASONING_MODEL,
                    "rationale": summary.get("rationale"),
                    "evidence": summary.get("evidence_summary")
                }
                self.projector.materialize_finding(promotion_data)
        except Exception as e:
            print(f" [!] Error in promote_knowledge node: {e}")
        
        # Iterative Traversal: Move to next target
        target_queue = list(state.get("target_queue", []))
        completed = list(state.get("completed_targets", []))
        
        current_target = state.get("target_script")
        if current_target in target_queue:
            target_queue.remove(current_target)
            completed.append(current_target)
            
        if target_queue:
            print(f" [*] Target {current_target} processed. {len(target_queue)} targets remaining.")
            return {
                "target_queue": target_queue,
                "completed_targets": completed,
                "target_script": None, # Reset for next capture
                "trace_id": None,
                "next_action": "initial_telemetry_capture"
            }
        else:
            print("[*] All targets processed.")
            return {"next_action": END}

# --- iii-engine Integration ---

async def process_new_trace(payload: dict) -> dict:
    """
    Durable iii-engine function triggered when a new trace is aggregated.
    """
    try:
        trace_id = payload.get("trace_id")
        if not trace_id:
            return {"status": "error", "message": "Missing trace_id"}
            
        orchestrator = AgentOrchestrator()
        
        # Run the LangGraph workflow
        initial_state = {
            "task": "Find logic flaws",
            "trace_id": trace_id,
            "original_trace_id": trace_id,
            "context": {},
            "attack_hypothesis": {},
            "findings": [],
            "next_action": ""
        }
        
        result = await orchestrator.app.ainvoke(initial_state)
        return {"status": "complete", "findings": result.get("findings", [])}
    except Exception as e:
        print(f"[!] Orchestrator error (process_trace): {e}")
        return {"status": "error", "message": str(e)}

async def consolidate_memory(payload: dict) -> dict:
    """
    Background worker to consolidate memory tiers.
    """
    try:
        orchestrator = AgentOrchestrator()
        orchestrator.memory.consolidate()
        return {"status": "consolidated"}
    except Exception as e:
        print(f"[!] Orchestrator error (consolidate): {e}")
        return {"status": "error", "message": str(e)}

def start_worker():
    """
    Starts the iii worker.
    """
    import signal
    import time
    
    worker = register_worker(
        os.environ.get("III_URL", "ws://127.0.0.1:49134"),
        InitOptions(worker_name="mac-dast-orchestrator"),
    )
    
    worker.register_function("orchestrator::process_trace", process_new_trace)
    worker.register_function("orchestrator::consolidate", consolidate_memory)
    
    # Set up graceful shutdown
    def _on_term(*_):
        print("\n[*] Shutting down MAC-DAST Orchestrator Worker...")
        worker.shutdown()
        os._exit(0)
    
    signal.signal(signal.SIGTERM, _on_term)
    signal.signal(signal.SIGINT, _on_term)

    print("[*] MAC-DAST Orchestrator Worker started.")
    
    # Keep the worker running indefinitely
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        _on_term()

if __name__ == "__main__":
    start_worker()
