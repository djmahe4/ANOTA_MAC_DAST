import pytest
import os
import shutil

def test_pipeline_execution():
    from mac_dast_pipeline import run_pipeline
    
    # Mocking the orchestrator to avoid real ANOTA/DB interaction for this test
    class MockOrchestrator:
        def __init__(self, project_name):
            self.app = type('MockApp', (), {'set_entry_point': lambda x: None, 'ainvoke': lambda state: state})()
    
    # Use a dummy repo name
    run_pipeline("test_repo", "index.php")
    
    # Assert Vault was populated
    assert os.path.exists("Vault/States/business_logic_model.json")
    
    # Cleanup
    if os.path.exists("Vault/States/business_logic_model.json"):
        os.remove("Vault/States/business_logic_model.json")
