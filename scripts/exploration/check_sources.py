import asyncio
import os
import sys
import json
from interface.memory.codebase import CodebaseMemoryClient

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))

c = CodebaseMemoryClient(project_name='home-kali-Desktop-mac-blm-dast-eval-dvwa', root_path='eval/dvwa')

sources = []
for p in ['\\$_GET', '\\$_POST', '\\$_COOKIE', 'php://input', 'json_decode']:
    sources.extend(c.search(query=p, search_type='code', limit=10, file_pattern='vulnerabilities/authbypass'))
print('Sources:', json.dumps(sources, indent=2))
