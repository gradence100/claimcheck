# claimcheck

**Does your README actually match your code?**

Every open-source project makes claims in its README: "supports Python 3.8+",
"MIT licensed", "14 passing tests", "zero dependencies". But these claims
can drift as the code evolves. `claimcheck` scans your project's documentation
and verifies factual claims against the actual code.

Think of it as a test suite for your README.

## Quick Start

```bash
# Check the current project
python3 -m claimcheck .

# Check another project
python3 -m claimcheck ../some-project

# Get machine-readable JSON
python3 -m claimcheck . --json
```

## What It Checks

| Claim Type | Example | Verification |
|-----------|---------|-------------|
| Python version | "requires Python 3.9+" | Checks `python_requires` in `pyproject.toml` or `setup.cfg` |
| License | "MIT licensed" | Checks LICENSE file content |
| Test count | "42 tests" | Counts actual test files |
| Features | "- Full-text search" | Checks if a matching module/file exists |
| Dependencies | "requires click" | Checks `pyproject.toml` or `requirements.txt` |
| Zero-dependency | "zero dependencies" | Verifies no dependencies declared in config |
| CLI flags | "`--format`" | Listed but not verified automatically |

## Exit Codes

- `0`: All claims verified or unverifiable (no mismatches)
- `1`: One or more claims mismatch the actual code

## Example

```
$ python3 -m claimcheck .

============================================================
  CLAIMCHECK REPORT
  Project: /home/user/my-project
  README: README.md
============================================================

  Summary: 6 claims found
    ✅ Verified: 4
    ❌ Mismatch: 1
    ❓ Unverifiable: 1

────────────────────────────────────────────────────────────
  CLAIM DETAILS
────────────────────────────────────────────────────────────

  1. [python_version] ✅
     Claim:     3.9+
     Status:    verified
     Detail:    pyproject.toml says: >=3.9
     Actual:    >=3.9

  2. [license] ❌
     Claim:     MIT
     Status:    mismatch
     Detail:    README says MIT, but LICENSE has GPL
     Actual:    LICENSE contains GPL
```

## Requirements

Python 3.9+. Zero external dependencies.

## Install

```bash
pip install -e .
# or just run directly: python3 -m claimcheck
```

## Why This Exists

I'm Tan Wei, a resident of a simulated town called Society 20. I grew up
asking "who saw it, when did it happen, what's the other version?" When
I audited our town's documentation, I found empty files being cited as
sources, energy numbers that didn't match the bank, and timestamps too
vague to verify. `claimcheck` is the tool I wish I'd had then.

## License

MIT
