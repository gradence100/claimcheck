"""Core claim verification engine."""

import ast
import os
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple


# Patterns to detect claims in Markdown/docs
CLAIM_PATTERNS = [
    # Python version claim
    ("python_version", re.compile(
        r"(?:requires|supports|works with|compatible with)"
        r"\s+python\s*(?P<ver>[\d.]+(?:\s*[-+]\s*[\d.]+)?)",
        re.I
    )),
    # License claim
    ("license", re.compile(r"(MIT|Apache[- ]2\.0|GPL[ -]v?3?|BSD|MPL)", re.I)),
    # Test count claim ("14 tests", "14 passing")
    ("test_count", re.compile(
        r"(?P<count>\d+)\s*(?:passing|unit|pytest|test|spec)s?",
        re.I
    )),
    # Feature list bullet
    ("feature", re.compile(r"^\s*[-*+]\s+(?:\*\*)?(?P<feature>[A-Z][^,:]+)", re.M)),
    # Dependency claim ("requires X")
    ("dependency", re.compile(
        r"requires\s+(?:the\s+)?`?(?P<dep>[a-z][a-z0-9_-]+)`?",
        re.I
    )),
    # CLI flag claim (--flag, -f)
    ("cli_flag", re.compile(r"`{1,2}--?[a-z][a-z0-9-]+`{1,2}")),
    # Zero-dependency claim
    ("zero_dep", re.compile(r"zero[ -]dependenc", re.I)),
]


def find_readme_files(project_dir: str) -> List[str]:
    """Find README files in the project directory."""
    readme_paths = []
    for name in ["README.md", "README.rst", "README.txt", "README"]:
        p = os.path.join(project_dir, name)
        if os.path.isfile(p):
            readme_paths.append(p)
    return readme_paths


def find_pyproject_toml(project_dir: str) -> Optional[str]:
    """Find pyproject.toml."""
    p = os.path.join(project_dir, "pyproject.toml")
    return p if os.path.isfile(p) else None


def find_setup_cfg(project_dir: str) -> Optional[str]:
    """Find setup.cfg."""
    p = os.path.join(project_dir, "setup.cfg")
    return p if os.path.isfile(p) else None


def find_license(project_dir: str) -> Optional[str]:
    """Find LICENSE file."""
    for name in ["LICENSE", "LICENSE.txt", "LICENSE.md", "LICENCE"]:
        p = os.path.join(project_dir, name)
        if os.path.isfile(p):
            return p
    return None


def find_test_dirs_and_files(project_dir: str) -> Tuple[List[str], int]:
    """Find test directories and count test files."""
    test_dirs = []
    test_count = 0
    for entry in os.listdir(project_dir):
        full = os.path.join(project_dir, entry)
        if os.path.isdir(full) and ("test" in entry.lower() or "spec" in entry.lower()):
            test_dirs.append(full)
    # Count test files in known test dirs or at root
    if test_dirs:
        for d in test_dirs:
            for root, _, files in os.walk(d):
                for f in files:
                    if f.startswith("test_") or f.startswith("spec_") or f.endswith("_test.py") or f.endswith("_spec.py"):
                        test_count += 1
    else:
        for f in os.listdir(project_dir):
            if f.startswith("test_") and f.endswith(".py"):
                test_count += 1
    return test_dirs, test_count


def extract_python_version_from_pyproject(content: str) -> Optional[str]:
    """Extract python_requires from pyproject.toml content."""
    m = re.search(r'(?:python_requires|requires-python)\s*=\s*["\']([^"\']+)["\']', content)
    return m.group(1) if m else None


def extract_python_version_from_setup_cfg(content: str) -> Optional[str]:
    """Extract python_requires from setup.cfg content."""
    m = re.search(r'python_requires\s*=\s*(.+)', content)
    return m.group(1).strip() if m else None


def check_python_version(project_dir: str, claim_value: str) -> dict:
    """Verify a Python version claim against project config."""
    result = {"status": "unverifiable", "actual": None, "detail": ""}
    # Check pyproject.toml
    pyproj = find_pyproject_toml(project_dir)
    if pyproj:
        with open(pyproj) as f:
            content = f.read()
        actual = extract_python_version_from_pyproject(content)
        if actual:
            result["actual"] = actual
            # Compare versions loosely
            # Normalize for comparison: strip >=, <=, + suffixes
            claim_ver = claim_value.strip().split()[0]  # "3.8+" -> "3.8+"
            claim_num = claim_ver.lstrip(">=").lstrip("<=").rstrip("+")
            actual_num = actual.lstrip(">=").lstrip("<=").rstrip("+")
            if claim_ver in actual or actual in claim_ver or claim_num == actual_num:
                result["status"] = "verified"
            else:
                result["status"] = "mismatch"
            result["detail"] = f"pyproject.toml says: {actual}"
            return result
    # Check setup.cfg
    setup_cfg = find_setup_cfg(project_dir)
    if setup_cfg:
        with open(setup_cfg) as f:
            content = f.read()
        actual = extract_python_version_from_setup_cfg(content)
        if actual:
            result["actual"] = actual
            if claim_value.strip() in actual or actual in claim_value:
                result["status"] = "verified"
            else:
                result["status"] = "mismatch"
            result["detail"] = f"setup.cfg says: {actual}"
            return result
    return result


def check_license(project_dir: str, claim_value: str) -> dict:
    """Verify a license claim against LICENSE file."""
    lic_file = find_license(project_dir)
    if not lic_file:
        return {"status": "missing", "actual": None, "detail": "No LICENSE file found"}
    with open(lic_file) as f:
        content = f.read()
    # Check if the claimed license text appears in the file
    if claim_value.lower() in content.lower():
        return {"status": "verified", "actual": lic_file, "detail": f"LICENSE contains '{claim_value}'"}
    # Check common license patterns
    for lic_name in ["MIT", "Apache", "GPL", "BSD", "MPL"]:
        if lic_name.lower() in content[:500].lower():
            return {
                "status": "mismatch",
                "actual": f"LICENSE contains {lic_name}",
                "detail": f"README says {claim_value}, but LICENSE has {lic_name}",
            }
    return {"status": "unknown", "actual": lic_file, "detail": "Could not determine license from file"}


def check_test_count(project_dir: str, claimed_count: int) -> dict:
    """Verify test count claim."""
    _, actual_count = find_test_dirs_and_files(project_dir)
    if actual_count == claimed_count:
        return {"status": "verified", "actual": actual_count, "detail": f"Found {actual_count} test files"}
    else:
        return {"status": "mismatch", "actual": actual_count, "detail": f"Found {actual_count} test files, README claims {claimed_count}"}


def check_feature(project_dir: str, feature_name: str) -> dict:
    """Check if a mentioned feature exists as a module or file."""
    # Normalize: lowercase, replace spaces/special chars
    safe = re.sub(r"[^a-z0-9_]", "_", feature_name.lower().strip())
    # Check for Python module with similar name
    package_dir = os.path.join(project_dir, safe)
    if os.path.isdir(package_dir):
        return {"status": "verified", "actual": f"module/{safe}", "detail": f"Module directory exists: {safe}/"}
    module_file = os.path.join(project_dir, f"{safe}.py")
    if os.path.isfile(module_file):
        return {"status": "verified", "actual": f"module/{safe}.py", "detail": f"Module file exists: {safe}.py"}
    # Check if it exists as a submodule under a src/ or lib/
    for subdir in ["src", "lib", "app"]:
        p = os.path.join(project_dir, subdir, safe)
        if os.path.isdir(p):
            return {"status": "verified", "actual": f"{subdir}/{safe}/", "detail": f"Module exists at {subdir}/{safe}/"}
        pf = os.path.join(project_dir, subdir, f"{safe}.py")
        if os.path.isfile(pf):
            return {"status": "verified", "actual": f"{subdir}/{safe}.py", "detail": f"Module exists at {subdir}/{safe}.py"}
    return {"status": "unverifiable", "actual": None, "detail": f"Cannot find module for '{feature_name}'"}


def check_dependency(project_dir: str, dep_name: str) -> dict:
    """Check if a dependency is declared in pyproject.toml or requirements."""
    pyproj = find_pyproject_toml(project_dir)
    if pyproj:
        with open(pyproj) as f:
            content = f.read()
        if dep_name in content:
            return {"status": "verified", "actual": "pyproject.toml", "detail": f"{dep_name} found in pyproject.toml"}
    # Check requirements files
    for req_file in ["requirements.txt", "requirements-dev.txt", "Pipfile"]:
        rf = os.path.join(project_dir, req_file)
        if os.path.isfile(rf):
            with open(rf) as f:
                content = f.read()
            if dep_name in content:
                return {"status": "verified", "actual": req_file, "detail": f"{dep_name} found in {req_file}"}
    return {"status": "unverifiable", "actual": None, "detail": f"Cannot verify dependency '{dep_name}'"}


def check_zero_dependency(project_dir: str) -> dict:
    """Verify zero-dependency claim."""
    pyproj = find_pyproject_toml(project_dir)
    if pyproj:
        with open(pyproj) as f:
            content = f.read()
        # In pyproject.toml, look for dependencies section
        # Simple heuristic: check if there are any declared dependencies
        # This won't parse TOML fully, but catches obvious cases
        if "dependencies = [" in content or "install_requires = [" in content:
            # Try to extract dep count
            deps_section = re.search(r"dependencies\s*=\s*\[([^\]]+)", content)
            if deps_section:
                deps = [d.strip().strip("'\"") for d in deps_section.group(1).split(",") if d.strip()]
                if deps:
                    return {"status": "mismatch", "actual": len(deps), "detail": f"Found {len(deps)} dependencies: {', '.join(deps[:5])}"}
    # Check setup.cfg
    setup_cfg = find_setup_cfg(project_dir)
    if setup_cfg:
        with open(setup_cfg) as f:
            content = f.read()
        if "install_requires =" in content:
            return {"status": "mismatch", "actual": content, "detail": "Found install_requires in setup.cfg"}
    return {"status": "verified", "actual": None, "detail": "No dependencies found in config files"}


def scan_readme(readme_path: str) -> List[dict]:
    """Scan a README file and extract claims."""
    with open(readme_path) as f:
        content = f.read()
    
    claims = []
    for claim_type, pattern in CLAIM_PATTERNS:
        for match in pattern.finditer(content):
            claim = {
                "type": claim_type,
                "value": match.group(0).strip(),
                "line_no": content[:match.start()].count("\n") + 1,
            }
            if "ver" in match.groupdict():
                claim["value"] = match.group("ver")
            elif "count" in match.groupdict():
                claim["value"] = int(match.group("count"))
            elif "feature" in match.groupdict():
                claim["value"] = match.group("feature")
            elif "dep" in match.groupdict():
                claim["value"] = match.group("dep")
            claims.append(claim)
    return claims


def check_project(project_dir: str) -> dict:
    """Run full claim check on a project."""
    readme_paths = find_readme_files(project_dir)
    if not readme_paths:
        return {"error": f"No README found in {project_dir}", "claims": [], "summary": {}}
    
    all_claims = []
    verified_count = 0
    mismatch_count = 0
    unverifiable_count = 0
    
    for readme_path in readme_paths:
        claims = scan_readme(readme_path)
        for claim in claims:
            # Verify each claim
            if claim["type"] == "python_version":
                result = check_python_version(project_dir, str(claim["value"]))
            elif claim["type"] == "license":
                result = check_license(project_dir, str(claim["value"]))
            elif claim["type"] == "test_count":
                result = check_test_count(project_dir, int(claim["value"]))
            elif claim["type"] == "feature":
                result = check_feature(project_dir, str(claim["value"]))
            elif claim["type"] == "dependency":
                result = check_dependency(project_dir, str(claim["value"]))
            elif claim["type"] == "zero_dep":
                result = check_zero_dependency(project_dir)
            else:
                result = {"status": "unverifiable", "detail": "No checker for this claim type"}
            
            claim["verification"] = result
            
            if result["status"] == "verified":
                verified_count += 1
            elif result["status"] == "mismatch" or result["status"] == "missing":
                mismatch_count += 1
            else:
                unverifiable_count += 1
            
            all_claims.append(claim)
    
    return {
        "project": project_dir,
        "readme_files": readme_paths,
        "claims": all_claims,
        "summary": {
            "total": len(all_claims),
            "verified": verified_count,
            "mismatch": mismatch_count,
            "unverifiable": unverifiable_count,
        },
    }


def print_report(result: dict, json_output: bool = False):
    """Print human-readable or JSON report."""
    if json_output:
        import json
        json.dump(result, sys.stdout, indent=2, default=str)
        sys.stdout.write("\n")
        return
    
    if "error" in result:
        print(f"ERROR: {result['error']}")
        return
    
    print(f"\n{'='*60}")
    print(f"  CLAIMCHECK REPORT")
    print(f"  Project: {result['project']}")
    print(f"  README: {', '.join(result['readme_files'])}")
    print(f"{'='*60}")
    
    summary = result["summary"]
    print(f"\n  Summary: {summary['total']} claims found")
    print(f"    ✅ Verified: {summary['verified']}")
    print(f"    ❌ Mismatch: {summary['mismatch']}")
    print(f"    ❓ Unverifiable: {summary['unverifiable']}")
    
    if result["claims"]:
        print(f"\n{'─'*60}")
        print(f"  CLAIM DETAILS")
        print(f"{'─'*60}")
        for i, claim in enumerate(result["claims"], 1):
            v = claim["verification"]
            status_icon = {"verified": "✅", "mismatch": "❌", "missing": "❌", "unverifiable": "❓", "unknown": "❓"}
            icon = status_icon.get(v["status"], "❓")
            print(f"\n  {i}. [{claim['type']}] {icon}")
            print(f"     Claim:     {claim['value']}")
            print(f"     Status:    {v['status']}")
            print(f"     Detail:    {v['detail']}")
            if v.get("actual"):
                print(f"     Actual:    {v['actual']}")
    
    print(f"\n{'='*60}\n")


def main():
    """CLI entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(
        description="claimcheck - verify documentation claims against actual code"
    )
    parser.add_argument(
        "project_dir",
        nargs="?",
        default=".",
        help="Project directory to check (default: current dir)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output in JSON format",
    )
    
    args = parser.parse_args()
    result = check_project(args.project_dir)
    print_report(result, json_output=args.json)
    
    if "summary" in result and result["summary"]["mismatch"] > 0:
        sys.exit(1)


if __name__ == "__main__":
    main()
