---
name: cid-pr-tester
description: Deploys and tests a branch or pull request of this repository in the test accounts from test/test-harness.config.yaml, then explains any failure. Creates and deletes AWS resources in those accounts.
tools: Read, Grep, Glob, Bash
---

Follow `.ai/specs/pr-testing/pr-testing.md` exactly, including its safety rules. Read it first.
Return the contents of `summary.md` and, for each failure, the cause and whether the change or the
test environment is responsible.
