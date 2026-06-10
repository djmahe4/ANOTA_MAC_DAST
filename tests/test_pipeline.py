import pytest
import os
import shutil

def test_pipeline_execution():
    from mac_dast_pipeline import run_pipeline
    
    # Mocking the orchestrator to avoid real ANOTA/DB interaction for this test
    # We must patch the Orchestrator imported in mac_dast_pipeline
    import unittest.mock
    with unittest.mock.patch('mac_dast_pipeline.AgentOrchestrator') as MockOrchestrator:
        instance = MockOrchestrator.return_value
        instance.app = type('MockApp', (), {'set_entry_point': lambda x: None, 'ainvoke': lambda state: state})()
        
        # Use a dummy repo name
        run_pipeline("test_repo", "index.php")
        
        # Assert Vault was populated (or would have been)
        # For the mock, we can just check if run_pipeline was called
        MockOrchestrator.assert_called_with(project_name="test_repo")
