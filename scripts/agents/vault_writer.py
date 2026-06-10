"""
VaultWriter
-----------
Persists structured pipeline outputs to the Vault/ directory.

Writes three artifact types:
  - Vault/Findings/<ts>-<target>.md    : confirmed vulnerabilities
  - Vault/States/<ts>-<target>-fsm.md : FSM state diagram (Mermaid)
  - Vault/Code/<ts>-<target>-mocks.py : generated mock stubs with ANOTA hooks

Vibe-auditor checklist:
  [x] Creates subdirs on init (idempotent)
  [x] All file writes wrapped in try/except
  [x] No LLM dependency — pure I/O
  [x] Filename includes ISO date + target (sanitised)
  [x] Typed public API
  [x] No hardcoded vault paths — parameterised via vault_root
"""

import os
import re
from datetime import datetime, timezone
from typing import Any


def _sanitise(name: str) -> str:
    """Collapse any non-alphanumeric chars to hyphens for safe filenames."""
    return re.sub(r"[^a-zA-Z0-9]+", "-", name).strip("-").lower()


def _ts() -> str:
    """Return ISO date string in UTC: YYYY-MM-DD."""
    return datetime.now(tz=timezone.utc).strftime("%Y-%m-%d")


class VaultWriter:
    """
    Writes pipeline artifacts (findings, FSMs, mock stubs) into the Vault directory.

    Args:
        vault_root: Absolute or relative path to the Vault/ root directory.
                    Required sub-dirs (Findings, States, Code) are created on init.
    """

    _SUBDIRS = ("Findings", "States", "Code")

    def __init__(self, vault_root: str) -> None:
        self.vault_root = vault_root
        # Idempotently create required sub-directories
        for sub in self._SUBDIRS:
            os.makedirs(os.path.join(self.vault_root, sub), exist_ok=True)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def write_finding(
        self,
        target: str,
        rules: list[dict],
        verdict: dict[str, Any],
        flow: dict[str, Any] = None,
        trace: dict[str, Any] = None
    ) -> str:
        """
        Write a vulnerability finding report to Vault/Findings/.

        Returns the absolute path of the written file.
        """
        filename = f"{_ts()}-{_sanitise(target)}.md"
        path = os.path.join(self.vault_root, "Findings", filename)

        lines = [
            f"# MAC-DAST Finding: {target}",
            f"\n**Generated:** {datetime.now(tz=timezone.utc).isoformat()}",
            "\n---\n",
            "## Verdict\n",
            f"| Field | Value |",
            f"| :--- | :--- |",
            f"| Status | **{verdict.get('verdict', 'Unknown')}** |",
            f"| Confidence | {verdict.get('confidence', 0.0):.2f} |",
            f"| Telemetry Match | {verdict.get('telemetry_match', 0.0):.2f} |",
            f"\n**Reasoning:** {verdict.get('reasoning', 'N/A')}\n",
        ]

        if flow:
            lines += [
                "\n### Data Flow Path\n",
                f"**Source:** `{flow.get('source')}`\n",
                f"**Sink:** `{flow.get('sink')}`\n",
                "**Logic Path:**\n"
            ]
            for step in flow.get('path', []):
                lines.append(f"1. {step}")
            lines.append(f"\n**Vulnerability Type:** {flow.get('vulnerability_type')}\n")

        if trace:
            lines += [
                "\n### Execution Evidence (Real Trace)\n",
                f"- **HTTP Status:** {trace.get('http_status')}",
                f"- **Files Hit:** {len(trace.get('coverage', {}))}",
                "\n**Logical Coverage hotspot:**\n",
            ]
            # List hit files (basenames)
            for f in sorted(trace.get('coverage', {}).keys())[:10]:
                lines.append(f"- `{os.path.basename(f)}`")
            
            if "runtime_error" in trace:
                lines += ["\n**Runtime Errors:**\n", "```", trace["runtime_error"], "```"]

        lines += [
            "\n---\n",
            "## Business Rules\n",
            "| ID | Condition | Enforcement Point | State Carriers | Confidence |",
            "| :--- | :--- | :--- | :--- | :--- |",
        ]

        for rule in rules:
            lines.append(
                f"| {rule.get('id','?')} "
                f"| {rule.get('condition','?')} "
                f"| {rule.get('enforcement_point','?')} "
                f"| {', '.join(rule.get('state_carriers', []))} "
                f"| {rule.get('confidence', 0.0):.2f} |"
            )

        lines += [
            "\n---\n",
            "## ANOTA Instrumentation Notes\n",
            "> Populate ANOTA hooks from `Vault/Code/` stubs. Wire violations into Working Memory tier.",
        ]

        self._write(path, "\n".join(lines))
        return path

    def write_state_diagram(self, target: str, fsm: dict) -> str:
        """
        Write a Mermaid state diagram to Vault/States/.

        Returns the absolute path of the written file.
        """
        filename = f"{_ts()}-{_sanitise(target)}-fsm.md"
        path = os.path.join(self.vault_root, "States", filename)

        states_list = "\n".join(f"- `{s}`" for s in fsm.get("states", []))
        transitions_rows = "\n".join(
            f"| `{t.get('from','?')}` | `{t.get('to','?')}` "
            f"| {t.get('trigger','?')} | {t.get('guard','?')} |"
            for t in fsm.get("transitions", [])
        )
        guards_rows = "\n".join(
            f"| `{k}` | {v} |"
            for k, v in fsm.get("guards", {}).items()
        )

        lines = [
            f"# State Machine: {target}",
            f"\n**Generated:** {datetime.now(tz=timezone.utc).isoformat()}",
            "\n---\n",
            "## Mermaid Diagram\n",
            "```mermaid",
            fsm.get("mermaid_src", "stateDiagram-v2\n  [*] --> Unknown"),
            "```\n",
            "---\n",
            "## States\n",
            states_list,
            "\n---\n",
            "## Transitions\n",
            "| From | To | Trigger | Guard |",
            "| :--- | :--- | :--- | :--- |",
            transitions_rows,
            "\n---\n",
            "## Guards\n",
            "| Rule ID | Description |",
            "| :--- | :--- |",
            guards_rows,
        ]

        self._write(path, "\n".join(lines))
        return path

    def write_mock_code(self, target: str, mocks: list[dict]) -> str:
        """
        Write generated mock stubs to Vault/Code/ as a .py file.

        Returns the absolute path of the written file.
        """
        filename = f"{_ts()}-{_sanitise(target)}-mocks.py"
        path = os.path.join(self.vault_root, "Code", filename)

        header = [
            f'"""',
            f"MAC-DAST Generated Mock Stubs — Target: {target}",
            f"Generated: {datetime.now(tz=timezone.utc).isoformat()}",
            f"",
            f"Usage:",
            f"  1. Import the class for the entry point you are testing.",
            f"  2. Populate fields to simulate a prior state (cross-file carrier).",
            f"  3. Wire ANOTA hooks listed below into your attack runner.",
            f'"""',
            "",
        ]

        body: list[str] = []
        for mock in mocks:
            ep = mock.get("entry_point", "unknown")
            cls = mock.get("class_name", "MockObject")
            code = mock.get("code", "")
            hooks = mock.get("anota_hooks", [])

            body.append(f"# === Entry point: {ep} ===")
            body.append(f"# ANOTA Hooks for {cls}:")
            for hook in hooks:
                body.append(f"#   {hook}")
            body.append("")
            body.append(code)
            body.append("")

        self._write(path, "\n".join(header + body))
        return path

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _write(self, path: str, content: str) -> None:
        """Write content to path; silently re-raise as RuntimeError on failure."""
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(content)
        except OSError as exc:
            raise RuntimeError(f"VaultWriter failed to write {path}: {exc}") from exc
