# Observed Weaknesses and Limitations of ANOTA

This document catalogs the technical weaknesses, limitations, and operational risks identified in the ANOTA instrumentation framework and its DAST integration.

## 1. Core Framework Limitations
- **Incomplete Configuration Extraction**: ANOTA does not natively parse configuration files (`.ini`, `.toml`, `.yaml`) to extract logic boundaries or safety policies. These policies must be extracted statically by higher-level orchestrators and translated into imperative ANOTA calls.
- **Performance Impact**: Persistent eBPF/uprobe hooking introduces non-negligible performance overhead, which can distort timing-sensitive application behavior or cause throughput issues in high-load scenarios.
- **Tamper Resistance**: ANOTA lacks inherent protection against sophisticated anti-instrumentation techniques or root-level tampering within the target process's environment.

## 2. Integration Pipeline Fragility
- **Orchestration Dependency**: The accuracy of dynamic policy synthesis is strictly dependent on the accuracy of static analysis (AST/call-graph). If the `CodebaseMemoryClient` fails to map a path, the resulting ANOTA policies will be incomplete or incorrectly scoped, leading to false positives or missed vulnerabilities.
- **Maintenance Burden**: The dual-layer static-dynamic feedback loop requires continuous maintenance to keep the policy synthesis rules in sync with the rapidly evolving codebase structure and the ANOTA framework's API.

## 3. Operational Risks
- **Policy Complexity**: The manual effort to map all necessary API handles and configure precise syscall rules is high. Automating this synthesis is complex and error-prone, requiring a robust verification strategy.
- **Lack of Verification**: There is currently no mature mechanism within the ANOTA framework to ensure that a security policy applied to a target process has been successfully enforced without triggering unintended functional side effects in the application.
