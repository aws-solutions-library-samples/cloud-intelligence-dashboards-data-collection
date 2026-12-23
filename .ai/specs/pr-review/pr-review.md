# Pull Request Review

How to review a change to this repository, by a person or an AI assistant, and the report it produces.
The review reads the diff against the project steering; it needs no AWS credentials. To deploy and test
the change, see [pr-testing.md](../pr-testing/pr-testing.md).

---

## 1. Read the steering first

Read these before the diff, every time. The rules change; don't review from memory.

| File | What it gives the review |
|---|---|
| [coding-standards.md](../coding-standards.md) | The rules, and the §7 checklist the review walks through |
| [implementation.md](../implementation.md) | How modules run: account list, Lambda input, failure handling |
| [data-collection/MODULE_GUIDELINES.md](../../../data-collection/MODULE_GUIDELINES.md) | Where new data belongs, naming, topology, module README |
| Subfolders of `.ai/specs/` that match the change | Module- or aspect-specific steering, for example [data-exports/](../data-exports/data-exports-aggregation.md) |
| `data-collection/README-<module>.md` of a changed module | What the module claims to collect and store |

If the change establishes a new convention, the report says so and names the `.ai/specs` file it
belongs in (see `CLAUDE.md`).

## 2. Scope the diff

```bash
git fetch origin main
git diff --stat origin/main...HEAD
git diff origin/main...HEAD -- <path>
```

- Review what the branch changes (`origin/main...HEAD`, three dots), not what `main` changed since.
  Without network access, use the local `main` and say so in the report.
- For a branch still in progress, also review uncommitted and untracked files (`git diff`,
  `git status --short`) and say in **Scope** that part of the change is uncommitted.
- For a pull request: `git fetch origin pull/<n>/head:pr-<n>`, then diff `origin/main...pr-<n>`.
- Group the files: module templates (`module-*.yaml`), `deploy-*.yaml`, inline Lambda code, the common
  layer, tests, docs, release files (`version.json`, `CHANGELOG.md`).
- For a changed module, also read the unchanged parts it depends on: its state machine parameters, the
  `deploy-data-collection.yaml` wiring, and the policy in `deploy-in-linked-account.yaml` or
  `deploy-in-management-account.yaml`.

## 3. Run the checks

Run on the changed files and use the output as evidence. A tool that is not installed is noted in the
report, not skipped silently. Check `.github/workflows/` for what CI runs on every pull request: today
`utils/lint.sh`, `utils/pylint.py`, shellcheck and a secrets scan. A change that makes one of them fail
is a blocker.

| Check | Command |
|---|---|
| CloudFormation lint and security | `utils/lint.sh` lints every template in the repository (cfn-lint, cfn_nag, checkov with the project's skips). For one file: `cfn-lint <file>`, `cfn_nag_scan --input-path <file>`, `checkov --skip-download --quiet -f <file> --skip-check <the checkov_skip list in utils/lint.sh>` |
| Inline Lambda code | `python3 utils/pylint.py` (extracts `Code.ZipFile`, runs pylint and bandit with the project's disabled checks) |
| Standalone Python | `pylint --max-line-length=200 <file>`, `bandit -q <file>`. Report only messages on lines the change adds or edits; the existing test code has known warnings |
| Shell | `bash -n <file>`, `shellcheck <file>` |
| Template versions | `grep -oE 'v[0-9]+\.[0-9]+\.[0-9]+/' data-collection/deploy/deploy-data-collection.yaml \| sort \| uniq -c` (§1.9) |
| Unit tests | `pytest` on any test files the change adds or touches |

Mark a check that does not apply (no shell files, no tests) as `n/a`. Use the project's suppressions (coding-standards §3, the skip lists in `utils/lint.sh`); don't report what
they suppress. `utils/lint.sh` skips some templates that use `Fn::ForEach`; lint those with `cfn-lint` directly.

## 4. Walk the checklist

Go through coding-standards §7 item by item for every changed module. If no module changed (tests,
tooling, docs, release), skip §7 and apply the points below that fit. They also apply on top of §7.

- **Wiring both ways.** A new parameter is passed by every caller and used by the callee. A new
  `Include<Name>Module` reaches `deploy-data-read-permissions.yaml` (StackSet and management-account
  nested stack).
- **Upgrade path.** A customer updating in place: renamed resources are replaced, changed column types
  break old partitions, changed crawlers fail while running (§1.11).
- **Claims match code.** README, parameter descriptions and comments say what the code does: what is
  stored, which regions, what is skipped (§1.12, §6.6).
- **Least privilege.** Every new IAM action and resource is needed, and in the right role (§1.7).
- **Failure behaviour.** For each new API call: what happens when it is denied, throttled, not available
  in the region, or slow (§2.6, §2.7).
- **Tests.** New tables have an assertion that can fail; new collection paths run in the from-scratch
  setup (§6).
- **Repository hygiene.** No account ids, bucket names, profile names, credentials or internal links
  of the author's environment in committed files. Examples use `111111111111` and `example` names.

## 5. Classify findings

| Level | Meaning | Examples |
|---|---|---|
| **Blocker** | Must change before merge: breaks deploy or upgrade, loses or exposes data, broadens access, or breaks a rule marked must / never in the steering | wildcard S3 data access; unpaginated `list_*`; stale `TemplateURL` version; `assert len(data) >= 0`; a module dependency enforced by a condition instead of `Rules:` |
| **Questionable** | Works, but against an established pattern or with a risk the author should decide on | crawler without the schema-safe config; `array<struct>` for a variable field; raising for "not enabled"; README claim the code doesn't back |
| **Suggestion** | Optional: clarity, reuse, smaller diff | reuse an existing helper; clearer parameter description; split a long function |

- A problem the branch did not introduce, in lines it touches, is reported as a suggestion marked
  *(existing)*; it never makes the verdict Blocked. Problems in lines the branch does not touch are not reported.
- One finding per problem, at the first place it occurs; list other places in the same finding.
- Every finding names the file and line, the steering section, and a concrete fix.
- Don't report style that the linters accept, or preferences the steering does not state.
- Verify before reporting: read the surrounding code, the caller and the callee. A finding that the
  code already handles elsewhere is noise.

## 6. Report

Short enough to read in two minutes. Leave out empty sections, except Blockers. Use plain text for check
results: OK, WARN <n>, FAIL <n>, n/a, not installed.

```markdown
# Review: <branch or PR title>

**Verdict:** Blocked | Changes suggested | Ready to merge
**Scope:** <n> files: <modules / templates / tests / docs touched>
**Checks:** cfn-lint OK · cfn_nag FAIL 2 · checkov not installed · pylint OK · bandit WARN 1 · shellcheck n/a · versions OK

## Blockers
1. **<one-line problem>** — `path/file.yaml:123` (coding-standards §1.7)
   <what goes wrong, for whom, when>. Fix: <concrete change>.

## Questionable
1. **<problem>** — `path:line` (§x.y). <why it matters>. Consider: <alternative>.

## Suggestions
- `path:line` <change>.

## Steering
- <new convention this PR establishes, and the .ai/specs file it belongs in> (omit if none)

## Not checked
- <what the review could not verify, for example behaviour that needs a deploy: run pr-testing>
```

Verdict: **Blocked** with any blocker; **Changes suggested** with questionable findings only;
**Ready to merge** otherwise.
