import pytest
import os
import sys
import asyncio
from interface.php_xdebug.runner import PHPRunner
from logic_engine.agents.validator import ValidatorAgent

# Ensure project root is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

@pytest.mark.asyncio
async def test_real_world_validation_csrf():
    php_runner = PHPRunner()
    validator = ValidatorAgent()
    
    # Start server
    php_runner.start_server(repo_root="eval/dvwa")
    
    try:
        # Mock hypothesis for CSRF low
        hypothesis = {
            "target_action": "/vulnerabilities/csrf/index.php",
            "method": "GET",
            "mutations": {
                "GET": {
                    "password_new": "newpassword",
                    "password_conf": "newpassword",
                    "Change": "Change"
                }
            }
        }
        
        print("\n[*] Executing real attack on CSRF low...")
        # We need to bypass login first. 
        # For this test, we simulate that the setup agent has already run or use session injection.
        # But wait! We refactored instrument.php to support deep injection!
        
        # Inject "disable_authentication" via ENV
        env_context = {"DISABLE_AUTHENTICATION": "true", "security": "low"}
        
        telemetry, _ = await php_runner.run(
            hypothesis["target_action"],
            params=hypothesis["mutations"],
            use_http=True,
            repo_root=os.path.abspath("eval/dvwa"),
            env=env_context
        )
        
        print(f"[+] Received telemetry with {len(telemetry.get('coverage', {}))} coverage nodes")
        
        # Validate result
        verdict = await validator.validate(hypothesis, telemetry)
        print(f"[+] Verdict: {verdict['verdict']} (Confidence: {verdict['confidence']})")
        
        # We expect a valid finding because low.php has no CSRF protection
        assert verdict['confidence'] > 0.5
        
    finally:
        php_runner.stop_server()
