"""
TDD RED: VaultWriter
Tests written BEFORE implementation. All should FAIL initially.
No LLM dependency — pure I/O logic.
"""
import os
import re
import pytest
import tempfile
from datetime import datetime

from scripts.agents.vault_writer import VaultWriter


SAMPLE_RULES = [
    {"id": "AUTH-1", "condition": "dvwaUserLoggedIn in session", "enforcement_point": "dvwaPageStartup", "sink": "index.php", "confidence": 0.95},
    {"id": "SEC-1", "condition": "security level from $_SESSION", "enforcement_point": "dvwaSecurityLevelGet", "sink": "all vuln pages", "confidence": 0.9},
]

SAMPLE_VERDICT = {
    "verdict": "Confirmed",
    "confidence": 0.87,
    "reasoning": "Security level downgrade to 'low' succeeded without re-auth.",
    "telemetry_match": 0.9,
}

SAMPLE_FSM = {
    "states": ["Unauthenticated", "Authenticated"],
    "transitions": [{"from": "Unauthenticated", "to": "Authenticated", "guard": "AUTH-1", "trigger": "POST login.php"}],
    "guards": {"AUTH-1": "session must contain dvwaUserLoggedIn"},
    "mermaid_src": "stateDiagram-v2\n  [*] --> Unauthenticated\n  Unauthenticated --> Authenticated : AUTH-1",
}

SAMPLE_MOCKS = [
    {
        "class_name": "MockSession",
        "entry_point": "login.php",
        "code": "class MockSession:\n    def __init__(self):\n        self.data = {}",
        "anota_hooks": ["ANOTA_TAINT(session, sanitization=[], Sink=[dvwaLogin])"],
    }
]


@pytest.fixture
def vault_root(tmp_path):
    """Temporary vault root with required subdirs."""
    (tmp_path / "Findings").mkdir()
    (tmp_path / "States").mkdir()
    (tmp_path / "Code").mkdir()
    return str(tmp_path)


class TestVaultWriterInit:
    def test_init_stores_vault_root(self, vault_root):
        writer = VaultWriter(vault_root=vault_root)
        assert writer.vault_root == vault_root

    def test_init_creates_subdirs_if_missing(self, tmp_path):
        """VaultWriter must create Findings/States/Code dirs if absent."""
        writer = VaultWriter(vault_root=str(tmp_path))
        assert os.path.isdir(os.path.join(str(tmp_path), "Findings"))
        assert os.path.isdir(os.path.join(str(tmp_path), "States"))
        assert os.path.isdir(os.path.join(str(tmp_path), "Code"))


class TestVaultWriterFinding:
    def test_write_finding_creates_file(self, vault_root):
        writer = VaultWriter(vault_root=vault_root)
        path = writer.write_finding("dvwa", SAMPLE_RULES, SAMPLE_VERDICT)
        assert os.path.isfile(path)

    def test_write_finding_filename_contains_target(self, vault_root):
        writer = VaultWriter(vault_root=vault_root)
        path = writer.write_finding("dvwa", SAMPLE_RULES, SAMPLE_VERDICT)
        assert "dvwa" in os.path.basename(path)

    def test_write_finding_filename_has_timestamp(self, vault_root):
        writer = VaultWriter(vault_root=vault_root)
        path = writer.write_finding("dvwa", SAMPLE_RULES, SAMPLE_VERDICT)
        # Timestamp pattern: YYYY-MM-DD
        assert re.search(r"\d{4}-\d{2}-\d{2}", os.path.basename(path))

    def test_write_finding_content_has_verdict_section(self, vault_root):
        writer = VaultWriter(vault_root=vault_root)
        path = writer.write_finding("dvwa", SAMPLE_RULES, SAMPLE_VERDICT)
        content = open(path).read()
        assert "## Verdict" in content
        assert "Confirmed" in content

    def test_write_finding_content_has_rules_section(self, vault_root):
        writer = VaultWriter(vault_root=vault_root)
        path = writer.write_finding("dvwa", SAMPLE_RULES, SAMPLE_VERDICT)
        content = open(path).read()
        assert "## Business Rules" in content
        assert "AUTH-1" in content

    def test_write_finding_is_in_findings_subdir(self, vault_root):
        writer = VaultWriter(vault_root=vault_root)
        path = writer.write_finding("dvwa", SAMPLE_RULES, SAMPLE_VERDICT)
        assert os.path.dirname(path) == os.path.join(vault_root, "Findings")


class TestVaultWriterStateDiagram:
    def test_write_state_diagram_creates_file(self, vault_root):
        writer = VaultWriter(vault_root=vault_root)
        path = writer.write_state_diagram("dvwa", SAMPLE_FSM)
        assert os.path.isfile(path)

    def test_write_state_diagram_in_states_dir(self, vault_root):
        writer = VaultWriter(vault_root=vault_root)
        path = writer.write_state_diagram("dvwa", SAMPLE_FSM)
        assert os.path.dirname(path) == os.path.join(vault_root, "States")

    def test_write_state_diagram_contains_mermaid_block(self, vault_root):
        writer = VaultWriter(vault_root=vault_root)
        path = writer.write_state_diagram("dvwa", SAMPLE_FSM)
        content = open(path).read()
        assert "```mermaid" in content
        assert "stateDiagram" in content

    def test_write_state_diagram_lists_states(self, vault_root):
        writer = VaultWriter(vault_root=vault_root)
        path = writer.write_state_diagram("dvwa", SAMPLE_FSM)
        content = open(path).read()
        assert "Unauthenticated" in content
        assert "Authenticated" in content


class TestVaultWriterMockCode:
    def test_write_mock_code_creates_py_file(self, vault_root):
        writer = VaultWriter(vault_root=vault_root)
        path = writer.write_mock_code("dvwa", SAMPLE_MOCKS)
        assert path.endswith(".py")
        assert os.path.isfile(path)

    def test_write_mock_code_in_code_dir(self, vault_root):
        writer = VaultWriter(vault_root=vault_root)
        path = writer.write_mock_code("dvwa", SAMPLE_MOCKS)
        assert os.path.dirname(path) == os.path.join(vault_root, "Code")

    def test_write_mock_code_contains_class_definition(self, vault_root):
        writer = VaultWriter(vault_root=vault_root)
        path = writer.write_mock_code("dvwa", SAMPLE_MOCKS)
        content = open(path).read()
        assert "class MockSession" in content

    def test_write_mock_code_contains_anota_hooks_as_comments(self, vault_root):
        writer = VaultWriter(vault_root=vault_root)
        path = writer.write_mock_code("dvwa", SAMPLE_MOCKS)
        content = open(path).read()
        assert "ANOTA_TAINT" in content
