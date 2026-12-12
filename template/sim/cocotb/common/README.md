Shared simulator policy, cocotb Make adapter, case discovery and waveform archiving. Add protocol-independent reusable components here.

For module, chip and FPGA cocotb suites, `make check-cases` statically validates
`cases/test_*.py` without importing test modules or requiring cocotb. Each file
must contain exactly one top-level async `@cocotb.test`/`@cocotb.test()` or one
`register_group(globals(), "name")` entry in `test_fault_<name>.py`. Syntax
errors, missing entries, duplicate entries, and invalid group names fail the
check. `make list-cases` validates and lists names; `test`, `test-case`, `wave`,
`wave-case` and `cov` validate before running or deleting generated artifacts.
These checks establish the entry-point contract only, not functional behavior.

The pyuvm template uses decorated classes, so its existing file discovery is
kept separate; the cocotb AST check does not validate pyuvm classes.
