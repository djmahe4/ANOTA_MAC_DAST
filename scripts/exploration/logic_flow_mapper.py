import os
import json
import sys
from typing import Dict, List, Any

# Ensure we can import modules from the parent directory
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from interface.memory.codebase import CodebaseMemoryClient

class LogicFlowMapper:
    """
    Conceptual layer that integrates the codebase semantic index (CodebaseMemoryClient)
    with ANOTA's runtime execution profiling concepts to map out business logic flows,
    state transitions, and user interactions.
    """
    def __init__(self, project_name: str, repo_path: str):
        self.repo_path = os.path.abspath(repo_path)
        self.codebase = CodebaseMemoryClient(project_name=project_name, root_path=self.repo_path)
        
    def extract_static_architecture(self) -> Dict[str, Any]:
        """
        Queries the codebase memory index to locate core business operations,
        entry points, and central functions.
        """
        print(f"[*] Querying codebase index for project: {self.codebase.project_name}")
        
        # 1. Retrieve overall architecture overview
        architecture = self.codebase.get_architecture()
        
        # 2. Extract high-centrality (high in-degree) functions representing core logic
        core_logic = self.codebase.get_core_logic()
        
        return {
            "architecture": architecture,
            "core_logic_nodes": core_logic
        }

    def trace_logic_path(self, entry_point_function: str) -> Dict[str, Any]:
        """
        Traces how data flows statically from a user interaction point (entry point)
        to downstream internal state changes.
        """
        print(f"[*] Tracing call path for entry point: {entry_point_function}")
        return self.codebase.trace_call_path(entry_point_function, direction="downstream")

    def generate_anota_instrumentation_spec(self, entry_point: str, critical_sink: str) -> Dict[str, Any]:
        """
        Conceptualizes how to place ANOTA taint tracking and policy hooks based on
        the static graph.
        
        In the ANOTA paradigm:
        - Input variables at the entry point are marked as Tainted.
        - Sanitizer functions clear the taint.
        - Critical business operations (sinks) reject tainted inputs.
        """
        # Search the static index to find paths between the entry point and the sink
        call_paths = self.codebase.search(query=f"paths from {entry_point} to {critical_sink}", search_type="graph")
        
        spec = {
            "instrumentation_target": entry_point,
            "anota_hooks": {
                "source_tainting": f"ANOTA_TAINT(input_data, sanitization=[validate_input], Sink=[{critical_sink}])",
                "execution_gate": f"ANOTA_EXECUTION.BLOCK(user.is_authenticated, msg='Unauthorized access to {critical_sink}')",
                "system_boundary": f"ANOTA_SYSCALL.READ.ALLOW(PATH='{self.repo_path}')"
            },
            "analyzed_paths": call_paths
        }
        return spec

    def map_business_states(self) -> List[Dict[str, Any]]:
        """
        Identifies key user interaction points and corresponding state changes
        by analyzing code structure patterns.
        """
        # Look for functions associated with state modification or session updates
        state_modifiers = self.codebase.search(query="session write save update db transaction", search_type="code")
        
        mapped_states = []
        if isinstance(state_modifiers, list):
            for item in state_modifiers:
                # Resolve the call path of each modifier function to see what triggers it
                func_name = item.get("name")
                if func_name:
                    triggers = self.codebase.trace_call_path(func_name, direction="upstream")
                    mapped_states.append({
                        "state_action": func_name,
                        "file": item.get("file_path"),
                        "triggered_by": triggers
                    })
        return mapped_states

if __name__ == "__main__":
    # Example execution showing how to consume the mapping layer
    mapper = LogicFlowMapper(
        project_name="home-kali-Desktop-mac-blm-dast-eval-dvwa", 
        repo_path="/home/kali/Desktop/mac-blm-dast/eval-dvwa"
    )
    print(mapper.repo_path)
    print("\n=== Extracting Application Architecture ===")
    arch = mapper.extract_static_architecture()
    print(json.dumps(arch, indent=2))
    exit(0)
    
    print("\n=== Generating Conceptual ANOTA Hook Locations ===")
    spec = mapper.generate_anota_instrumentation_spec("login_user", "db_execute")
    print(json.dumps(spec, indent=2))
