import asyncio
import os
import sys
import json
from interface.php_xdebug.runner import PHPRunner

# Ensure project root is in path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

async def simulate_mocking():
    php_runner = PHPRunner()
    repo_root = os.path.abspath("eval/dvwa")
    
    # 1. Start server
    print("[*] Starting PHP Server for Mocking Simulation...")
    php_runner.start_server(repo_root=repo_root)
    
    try:
        # 2. Test Case: Attempt to reach vulnerabilities/csrf/index.php
        # By default, this should fail with 500 or redirect to login.php
        # because the DB is not setup.
        
        print("\n[*] Case 1: Unauthenticated request (No DB)...")
        telemetry, _ = await php_runner.run(
            "vulnerabilities/csrf/index.php",
            use_http=True,
            repo_root=repo_root
        )
        print(f"[+] Status: {telemetry.get('http_status')}")
        # Note: If it redirects, status will be 200 (login.php) or 302
        
        # 3. Case 2: Injected Authentication and DB config
        # We want to see if we can satisfy dvwaDatabaseConnect by injecting GLOBALS
        print("\n[*] Case 2: Injected Authentication & DBMS Override...")
        
        # We simulate the DiscoveryAgent identifying that it needs to override $DBMS and $_DVWA
        request_params = {
            "ENV": {
                "DBMS": "MySQL",
                "security": "low",
                "DISABLE_AUTHENTICATION": "true"
            },
            "GLOBALS": {
                "_DVWA": {
                    "db_server": "127.0.0.1",
                    "db_database": "dvwa",
                    "db_user": "dvwa",
                    "db_password": "password",
                    "db_port": "3306"
                },
                "___mysqli_ston": True # Mock connection object
            }
        }
        
        telemetry, _ = await php_runner.run(
            "vulnerabilities/csrf/index.php",
            params=request_params,
            use_http=True,
            repo_root=repo_root
        )
        print(f"[+] Status: {telemetry.get('http_status')}")
        if "Change your admin password" in telemetry.get("http_body", ""):
            print("[SUCCESS] Successfully bypassed login and reached the target logic!")
        else:
            print("[FAILURE] Still blocked by login or database error.")
            if "runtime_error" in telemetry:
                print(f"[ERROR LOG]: {telemetry['runtime_error']}")

    finally:
        php_runner.stop_server()

if __name__ == "__main__":
    asyncio.run(simulate_mocking())
