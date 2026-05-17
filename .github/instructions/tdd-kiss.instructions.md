---
applyTo: "**"
description: "TDD and KISS coding principles for all agents in this repository"
---

# Coding Principles

## TDD — Test-Driven Development

All new production code must follow the Red → Green → Refactor cycle:

1. **Red**: Write a failing test that describes the desired behavior
2. **Green**: Write the minimum code to make the test pass — nothing more
3. **Refactor**: Improve structure and readability without changing behavior; re-run tests

### Rules
- Never write production code without a failing test first
- One test per behavior — keep tests focused
- Tests must be deterministic (no randomness, no network calls in unit tests)
- Name tests descriptively: `test_should_<behavior>_when_<condition>`

## KISS — Keep It Simple, Stupid

Complexity is the enemy. Every design decision must be justified by a real, present need.

### Rules
- **One responsibility per function/class/module** — if it does two things, split it
- **No premature abstraction** — don't create an interface or base class until you have ≥2 concrete implementations
- **Flat over nested** — prefer flat structures over deeply nested ones
- **Explicit over implicit** — prefer clear, readable code over clever code
- **No speculative features** — only build what the acceptance criteria require
- **Delete dead code** — commented-out blocks and unused functions must not be committed

## Combined Workflow

```
Write test (red) → Write minimal code (green) → Refactor (keep it simple) → repeat
```

Each acceptance criterion should map to one or more tests. When all tests pass and code is
simple and readable, the implementation is complete.
