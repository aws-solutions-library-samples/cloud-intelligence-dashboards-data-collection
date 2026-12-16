# Adding AI assist steering

## Overall steering guidance
Leverage the coding-standards.md and the implementation.md for overall steering that should apply to all or nearly all assets

## Module or aspect-specific steering
Any targeted steering should use an appropriate subfolder from the .ai/specs

## Reviewing and testing changes
- pr-review/pr-review.md: how to review a branch or pull request against this steering, and the report format
- pr-testing/pr-testing.md: how to deploy and test a branch or pull request in test accounts with the test harness

Claude Code uses them through the subagents in .claude/agents; Kiro through the manual steering files
.kiro/steering/pr-review.md and pr-testing.md (add them to a chat with #pr-review or #pr-testing).

## Local or experimental steering
Gitignore will exclude any files or folders under an .ai/local folder. Create that folder as needed and place any steering not intended for broader inclusion


