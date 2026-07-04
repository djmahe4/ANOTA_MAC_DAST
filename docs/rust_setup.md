# Rust Setup for ANOTA Syscall Module

To build and run the syscall monitoring component of the ANOTA DAST pipeline, follow these steps:

## Prerequisites
- `rustup` must be installed.
- Access to the target codebase `ANOTA-interpreter/syscall-module/`.

## Setup Commands

1. **Install Nightly Toolchain**
   The daemon requires the nightly toolchain due to `edition2024` dependencies:

   ```bash
   rustup toolchain install nightly
   ```

2. **Build the Daemon**
   Navigate to the module directory and build the project:

   ```bash
   cd ANOTA-interpreter/syscall-module/
   cargo +nightly build
   ```

## Troubleshooting
- Ensure all submodules/vendored crates in `aya-src/` are accessible, as these are required for eBPF support.
- If you encounter compilation errors, ensure the nightly toolchain is active in the project directory using `rustup override set nightly`.
