# ANOTA Framework Architecture

## Overview
ANOTA is a dual-space instrumentation framework designed for tracing and analyzing system calls, data flows, object accesses, and code execution across C/C++ and PHP runtimes. It combines low-overhead kernel-space monitoring with flexible userspace control.

## Dual-Space Operation
- **Kernel Space**: Utilizes eBPF programs compiled into kernel space (`syscall-tracepoint-ebpf`) to hook into Linux kernel tracepoints (e.g., `sys_enter_open`, `sys_enter_read`, `sys_enter_execve`).
- **User Space**: A daemon running in `syscall-module/` manages the configuration, controls socket communications, and logs policy violations.

## API Handles
The framework exposes four primary API handles for security enforcement:

### 1. `ANOTA_TAINT` (Object-Level Integrity)
- **Role**: Tracks propagation of tainted data from sources to sinks.
- **Mechanism**: Taints an object (and its children), propagating through operations like string concatenation.
- **Enforcement**: If a tainted object reaches a specified `Sink` without passing through a `sanitizer`, a `RuntimeError` is raised.

### 2. `ANOTA_WATCH` (Access Gating & Least Privilege)
- **Role**: Controls read (`R`), write (`W`), and execution (`X`) access on custom objects, dictionaries, attributes, or array indices.
- **Enforcement**: Raises violation errors if unauthorized operations are attempted.

### 3. `ANOTA_EXECUTION` (In-Path Logic Assertions)
- **Role**: Implements critical logic boundaries and state assertions.
- **Mechanism**: `ANOTA_EXECUTION.BLOCK(condition, msg)` halts execution via `RuntimeError` if a condition is violated mid-path.

### 4. `ANOTA_SYSCALL` (Kernel/System Boundary Gating)
- **Role**: Limits system calls from target processes by enforcing path, domain, IP, or socket protocols.
- **Enforcement**: Logs violations or halts execution dynamically via eBPF context.

## Probes
- **Language-Agnostic Monitoring**: Via syscall tracepoints (covers C/C++, PHP, etc.).
- **Language-Specific Probes**: Utilizes Uprobes for instrumenting CPython and PHP Zend Engine internals (e.g., `zend_compile_file` for PHP, function entry points for C/C++).
