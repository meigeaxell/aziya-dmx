# Project Instructions

## Codebase Exploration

- Before exploring unfamiliar parts of the codebase, use SigMap MCP `query_context` to identify relevant files.
- Use `get_lines` to inspect specific line ranges returned by `query_context`.
- Prefer targeted code inspection over reading entire files.
- Do not repeat searches or reread code that has already been inspected unless the task requires it.
- Read complete files only when necessary to understand dependencies or safely implement changes.
- Use SigMap results as navigation aids, not as a substitute for verifying actual source code.

## Efficient Workflow

- Avoid spawning additional agents unless parallel work provides a clear benefit.
- Avoid unnecessary terminal commands and redundant file reads.
- Prefer concise command output using RTK.
- Do not modify unrelated files.
- Preserve the existing architecture and coding conventions.
- Verify changes with relevant tests and checks.

## Implementation

- Inspect the existing implementation before modifying it.
- Make the smallest complete change that solves the task.
- Do not introduce new dependencies without a clear need.
- Report which files were changed and which checks were performed.
