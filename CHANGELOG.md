# Changelog

All notable changes to the `typinator-cli` project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.6.2] - 2026-12-13

### Added
- **Binary `.tyset/Index` Health Audit & `--fix-binary` Gate (`strikethrough_disabled` / `stale_binary_status`)**:
  - `typinator audit` now decodes live `.tyset/Index` binary archives alongside AppleScript OSA checks to detect UI-hidden `strikeThrough=True` rules (red `X` + strikethrough, invisible to Typinator's AppleScript dictionary) and stale non-zero `status` flags (e.g. `status=200` carried over when migrating `.tyset` bundles across machines).
  - Added `typinator audit --fix-binary` (backed by `inspect_tyset_binary_health`, `patch_tyset_binary_health`, `scan_live_binary_health`, and `fix_live_binary_health`) to losslessly clear `strikeThrough` and reset stale non-zero `status` to `0` with round-trip `bplist00` verification and quiet relaunch via `launch_typinator_quietly()`.
- **Subscribed-Set `delete_rule()` Post-Write Guard**:
  - `delete_rule()` now verifies rule removal via `get_rule()` after AppleScript `delete` returns `"OK"`. For Ergonis subscribed sets (where Typinator refuses permanent deletion and marks items `strikeThrough` instead), `typinator delete` now raises an actionable error instead of falsely reporting success or writing a false entry to `mutations.jsonl`.

### Fixed
- **Human-Readable `typinator audit` Output Parity**:
  - Added terminal formatting in `typinator audit` (non-JSON mode) for `multi_tab_paste_hazard`, `reversed_tab_delay`, `malformed_nested_reference`, `strikethrough_disabled`, and `stale_binary_status` so issues are never silently hidden behind summary counts.
- **Agent Operational Rules (`SKILL.md`)**:
  - Documented Ergonis subscribed-set behavior, binary red-X auditing, OSA flush timing before quit, and `Set Assignment` exclusions for terminals/IDEs.

## [1.6.1] - 2026-11-08

### Fixed
- **Fleet Privacy & Git Hygiene**:
  - Untracked local knowledge graph artifacts (`graphify-out/`) and enforced privacy exclusion rules in `.gitignore` to pass the fleet pre-publish privacy gate.
  - Documented single leading tab & 100-char paste threshold invariant in `SKILL.md`.

## [1.6.0] - 2026-11-07

### Added
- **Pure-Python Offline `.tyset` Binary Decoder & Time Machine Version Trace (`typinator trace`, `typinator diff`, `typinator restore-rule`)**:
  - Reverse-engineered Typinator's binary obfuscation cipher (`+[Abbreviation prepareArchiveData:]` at `0x100016573` in Typinator 9.2: involutory LCG byte-stream XOR cipher seeded with `len(data) & 0xFF`) and dual `NSKeyedArchiver` (`bplist00`) + legacy `NSArchiver` (`streamtyped`) payload formats.
  - Added `typinator trace <abbr> [--set <set>] [-n <limit>] [--json]` (alias `typinator history`): walks historical Git commits in `$TYPINATOR_SYNC_REPO`, decodes `.tyset/Index` and `.tyset/X...` blobs in memory without touching running Typinator, and prints every historical version transition plus local mutation journal entries.
  - Added `typinator diff [<ref_a>] [<ref_b>] [--set <set>] [--json]`: decodes `.tyset` rules between any two Git commits or `HEAD` vs `LIVE` disk and prints human-readable rule-level diffs (`+ ADDED`, `- DELETED`, `~ MODIFIED`).
  - Added `typinator restore-rule <commit> <set> <abbr> [--dry-run] [--json]`: surgical single-rule Time Machine recovery that extracts one rule from `<commit>` and restores ONLY that rule into live Typinator via AppleScript OSA (`set_rule_expansion` or `add_rule`) with zero app restart and zero overwrite of sibling rules.
  - Added automatic **Pre-Mutation Local Journal** (`~/.config/typinator/time-machine/mutations.jsonl`) inside `add_rule`, `set_rule_expansion`, and `delete_rule`.
  - Added `--decode` flag to `typinator snapshots` and hooked `trace_changes.py summary-staged` into `typinator-sync/sync.sh` so hourly cloud backup commits to `vecyang1/typinator-sync` automatically include human-readable rule change tags (`[AI prompt: ~wc⇧, +mbb⇧]`).

## [1.5.0] - 2026-11-07

### Added
- **Git Snapshot Inspection & Safe Recovery (`typinator snapshots` & `typinator restore-snapshot`)**:
  - Integrated `typinator-cli` directly with the hourly Git backup mirror (`$TYPINATOR_SYNC_REPO`, managed by `com.vec.typinator-sync.plist`).
  - Added `typinator snapshots [-n LIMIT] [--set SET] [--json]` to inspect commit history and modified `.tyset` / `X...` external payload files.
  - Added `typinator restore-snapshot <commit> [--set SET] [--dry-run] [--json]` with checksum-based dry-run preview (`rsync -anic --no-times`) and the **SIGKILL Pre-Copy Invariant** (`killall -9 Typinator` before disk copy so Typinator's graceful shutdown `SAVE started` does not overwrite restored `.tyset` files with stale in-memory state).
  - Recovered `wc⇧` (`X3EF1387A` in `AI prompt.tyset`) from snapshot `7532d3f` (`2026-11-07 11:09:25`) while preserving morning updates to `mbb⇧` (`X7DCF4D7E`).

### Fixed
- **The CLI no longer pops Typinator's main window (T-008)**. Typinator opens its
  main window on every launch while its `Open Window at Start` preference is on,
  and `open -g -j` does not prevent that. Every launch now goes through
  `launch_typinator_quietly()`, which runs
  `open -g -j -a /Applications/Typinator.app --args "-Open Window at Start" NO`
  (a one-launch override; the saved preference is untouched).
  - `restart` relaunches quietly instead of `open -a`.
  - `restore-snapshot` relaunches quietly; a failed relaunch now shows up as
    `relaunch_error` in its result instead of being swallowed.
  - Any rule command run while Typinator is quit launches it quietly before
    calling `osascript`, so osascript never launches it with the window.
  - The "not running" error now names `typinator restart` instead of telling
    the user to launch Typinator by hand.
  - Added `tests/test_quiet_launch.py` (6 tests, with a guard that the module
    has exactly one `open` launch site) and the hand-run live check
    `scripts/live_check_silent_launch.sh` (proves the override still works on
    the installed Typinator). Evidence:
    `vault/sessions/2026-11-07-silent-cli.md`.

## [2026-10-19] - 2026-10-19

### Maintenance
- Enforce GitHub Actions quota hygiene (ubuntu-latest default, concurrency, paths-ignore) (`cef464d`)
- Enforce GitHub Actions quota hygiene (ubuntu-latest default, concurrency, paths-ignore) (`4953019`)

## [1.4.0] - 2026-10-17

### Added
- **Typinator Recovery & Restart Command (`typinator restart`)**:
  - Added `typinator restart` (with optional `-f` / `--force` and `--json` flags) to safely restart Typinator and instantly recover from frozen, hung, or event-tap stalled states.
  - Tries graceful AppleScript shutdown first, cleanly falling back to SIGTERM/SIGKILL if unresponsive.
  - Relaunches `/Applications/Typinator.app`, waits for process spawn, verifies post-startup health, and outputs rule set and active rule totals.
  - Added unit test coverage in `tests/test_typinator_cli.py` and updated `SKILL.md` and `README.md`.

## [2026-09-27] - 2026-09-27

### Added
- **SunBrowser (AdsPower) & BitBrowser Anti-Detect Compatibility Layer**:
  - Authored `~/Library/Application Support/Typinator/Application Settings/Browsers.plist` applying Chrome/Chromium native keyboard timing and paste mechanics (`directString = 0`, `backspace = yes`, `keyBeforeBS = 18`, `cocoaText = no`, `lineJump = yes`, `moveDelay = 0.2`, `pasteDelay = 0.1`, `extraRestoreDelay = 0.25`, `optimizeExpansion = "special"`) to `SunBrowser`, `BitBrowser`, `AdsPower Global`, and `比特浏览器`.
  - Solves dropped keystrokes, scrambled text, and swallowed backspaces in Chromium-based anti-detect browsers.
  - Synchronized `~/Library/Application Support/Typinator/Sets/Set Assignment` to explicitly register `SunBrowser.app`, `BitBrowser.app`, `AdsPower Global.app`, and `比特浏览器bit.app` with the full 64 browser rule sets (including `Urls(browswers)` with 661 rules, `Urls(AI)`, and `AI prompt`), achieving 100% surface parity with Google Chrome.

## [2026-09-13] - 2026-09-13


### Changed
- **Slash Command Leading Space Normalization**: Standardized all 38 AI/IDE slash command expansion triggers across `AI prompt` and `Urls(browswers)` with a leading space (` /<cmd>{delay:0.25}{tab}`) per the `gh⇧` reference convention, preventing text sticking and ensuring clean autocomplete trigger in Antigravity, VS Code, Gemini, and Claude prompt inputs.
- **Trailing Argument Separation**: Enhanced commands with trailing qualifiers (`bs⇧`, `wx⇧`) with a space after `{tab}` (e.g. ` /boost{delay:0.25}{tab} if need; `) to eliminate argument collision.

### Added
- **New High-Frequency Slash Command Triggers**:
  - `typ⇧`: ` /typinator-manager{delay:0.25}{tab}` (Typinator manager operations)
  - `big⇧`: ` /breaking-information-gaps{delay:0.25}{tab}` (Critical thinking & gap resolution)
  - `bee⇧`: ` /beeper-ops{delay:0.25}{tab}` (Beeper chat & video idea curator ops)
  - `uk⇧`: ` /uptime-kuma-ops{delay:0.25}{tab}` (Uptime Kuma monitoring ops)

### Fixed
- **Duplicate Broken Rule Pruning**: Removed broken duplicate rule `tw⇧` (`/{delay:0.25}{tab}`) in `AI prompt`, keeping canonical `tw⇧` and `baa⇧` intact.

### Audited
- **Cadence Sidecar Health Audit & E2E Validation**: Inspected 68 cadence cards across Antigravity, Claude, Codex, and launchd runtimes via `cadence_ctl doctor`. Verified live runtime execution for 6 active sidecars (`beeper-video-ideas-curator`, `storefront-social-team-pulse`, `portfolio-link-sentinel`, `receipt-finance-ops-sentinel`, `academy-student-balance-monitor`, `loi-da-nang-rent-audit`), all passing with zero errors.

## [2026-09-12] - 2026-09-12

### Fixes
- Handle headless runner when Typinator app is not running (`ce36dd5`)

### Documentation
- Add wc⇧ /wheel-check to slash command table (`9c0350a`)

### Maintenance
- Strip private context files and sanitize paths per github-ops gates (`1a003f2`)

## [1.3.1] - 2026-09-07

### Added
- **Slash Command & Expansion Debugging**: `typinator debug` now supports inspecting slash commands and expansions directly (e.g. `typinator debug /boost`, `typinator debug /goal`), diagnosing underlying triggers across all sets (e.g. `bo⇧` in `AI prompt` and `bs⇧` in `Urls(browswers)`) and cross-referencing identical expansions.
- **Preflight Existing Trigger Warnings in `typinator add`**: Alerts when an abbreviation already exists in active sets before rule creation.

### Fixed
- **Set Priority Accuracy in Single-Set Search**: Fixed `search_rules` when filtering by `set_name` returning hardcoded `set_priority: 0`; now resolves the set's true 0-indexed position in Typinator's active hierarchy.
- **Robust Delimiter Parsing in `get_rule`**: Replaced fragile `\t` field delimiter with `===TYPINATOR_FIELD_DELIMITER===` and guarded integer parsing, preventing data shifting or crashes when expansions/descriptions contain literal tabs.
- **Expansion Truncation on Tab Delimiters**: Fixed `search_rules` truncating expansion text after tabs by preserving all tab-delimited fragments.

## [1.3.0] - 2026-09-06

### Added
- **Prefix Collision & Shadowing Detection**: Trie-based prefix engine (`PrefixTrie`) detecting rules disabled by higher-priority prefixes across all sets (`Disabled by "<abbr>" of set "<set>"`).
- **New `typinator debug <abbr>` Command**: Deep trigger inspection tool diagnosing active status, shadowing rules, shadowed extensions, duplicate triggers, and preflight safety simulations.
- **Preflight Checks in `typinator add`**: Automatically simulates adding new triggers to prevent creating rules that are disabled upon creation.
- **Set Priority & Whole-Word Delimiter Simulation**: Accurately models Typinator's real-time key-by-key matching logic, including how word boundaries treat modifier suffixes (`⇧`, `⌘`, `⌥`).

### Fixed
- **Resolved Live `img⇧` Conflict**: Replaced conflicted `img⇧` in set `AI prompt` with uncontested `im⇧` and updated `ig⇧` alias, resolving the `Disabled by "img" of set "Midjourney"` error while keeping `Midjourney`'s `img` intact.

## [1.2.0] - 2026-09-06

### Added
- **Global Cross-Set Collision Detection in Set Auditing**: `typinator audit --set <name>` now indexes all active rule sets globally to detect cross-set abbreviation shadowing without silent blind spots.
- **Nested Reference Validation Engine**: `{"abbr"}` dynamic syntax parser detecting dangling (missing target), ambiguous (multi-set collision), and circular self-references.
- **CLI Preflight Warnings**: `typinator add` and `typinator set` automatically validate nested reference integrity and print warnings to `stderr` before mutation.
- **Expanded Unit Test Suite**: Added 4 new automated unit tests in `tests/test_audit.py` (17 tests total passing).

## [1.1.1] - 2026-09-06

### Documentation
- Documented anti-collision trigger suffix conventions (`⌘`, `⇧`, `⌥`) in `references/syntax_and_markers.md`.
- Added guidelines for agents adding new URL/prompt rules without bare Latin collision.
- Documented macOS input methods and micro-expansions for generating `⌘` (U+2318).

## [1.1.0] - 2026-08-28

### Added
- Sub-second bulk rule table extraction engine (`rule table` OSA property), accelerating database-wide searches by ~100x (<0.4s for 4,800+ rules).
- Full live E2E lifecycle test suite (`tests/test_live_e2e.py`) validating create, read, update, delete, export, and search workflows.
- GitHub Actions CI workflow (`.github/workflows/tests.yml`) testing across Python 3.9–3.12 on macOS.
- `status`, `toggle-set`, `export`, `import`, `expand`, and `quick-search` subcommands.
- GNU Affero General Public License v3.0 (`AGPL-3.0`) compliance.

### Fixed
- Fixed whole-word property validation distinction for modifier-ending vs word-based abbreviations.
- Sanitized invisible unicode control characters (`\u2028` line separators, `\u2029`, `\ufeff`) breaking autocompletion in browser address bars and terminals.

## [1.0.0] - 2026-08-28

### Added
- Initial release of `typinator-cli` with AppleScript OSA integration.
- Subcommands: `list-sets`, `search`, `get`, `set`, `add`, `delete`, `audit`.
- Documentation: `SKILL.md`, `syntax_and_markers.md`, `applescript_api.md`.
