import ast
import json
import os
import re
import subprocess
import sys


from pathlib import Path
from mcp.server.fastmcp import FastMCP
from requests import get

mcp = FastMCP("CyberSec Toolkit")

SCAN_ROOT = Path(
    os.environ.get("SECURITY_SCAN_ROOT", os.getcwd())
).resolve()

MAX_FILE_SIZE = 1_000_000 
MAX_FILES = 500

SECRET_PATTERNS = {
    "Possible API Key": r"""(?i)(api[_-]?key)\s*[:=]\s*['"][^'"]{8,}['"]""",
    "Possible Password": r"""(?i)(password|passwd)\s*[:=]\s*['"][^'"]+['"]""",
    "Possible Token": r"""(?i)(access[_-]?token|auth[_-]?token)\s*[:=]\s*['"][^'"]{8,}['"]""",
    "Private Key": r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
}

INSECURE_PATTERNS = {
    "Hardcoded SQL query": r"""execute\s*\(\s*['"].*\%s""",
    "Disabled TLS verification": r"""verify\s*=\s*False""",
    "Unsafe deserialization": r"""pickle\.loads\s*\(""",
    "Dynamic code execution": r"""(?:eval|exec)\s*\(""",
    "Weak hash algorithm": r"""hashlib\.(?:md5|sha1)\s*\(""",
}

def safe_path(relative_path: str) -> Path:
    """Resolve a path and prevent access outside SCAN_ROOT"""
    candidate = (SCAN_ROOT / relative_path).resolve()
    if not candidate.is_relative_to(SCAN_ROOT):
        raise ValueError("Path is outside the configured scan directory")

    if not candidate.exists() or not candidate.is_file():
        raise ValueError("Path does not exist or is not a file")

    if candidate.stat().st_size > MAX_FILE_SIZE:
        raise ValueError("File exceeds the maximum allowed size")

    return candidate

def collect_files(directory: Path):
    root = (SCAN_ROOT / directory).resolve()

    if not root.is_relative_to(SCAN_ROOT):
        raise ValueError("Path is outside the configured scan directory")
    if not root.is_dir():
        raise ValueError("Path is not a directory")
    excluded = {
        ".git", ".venv", "__pycache__", "node_modules",".idea"
    }
    collected_files = []
    for current,dirs,filenames in os.walk(root):
        dirs[:] = [ d for d in dirs if d not in excluded]
        for filename in filenames:
            file_path = Path(current) / filename
            if any(part in excluded for part in file_path.parts):
                continue
            if file_path.stat().st_size <= MAX_FILE_SIZE:
                collected_files.append(file_path)
                if len(collected_files) >= MAX_FILES:
                    return collected_files

    return collected_files

@mcp.tool()
def scan_secrets(directory: str = ".") -> str:
    """
    Scan the specified directory for potential secrets based on predefined patterns.

    Args:
        directory (str): The directory to scan. Defaults to the current directory.

    Returns:
        str: A JSON string containing the scan results.
    """
    findings = []
    files = collect_files(directory=directory)

    for file in files:
        try:
            content = file.read_text(
                encoding="utf-8",
                errors= "replace"
            )
        except OSError:
            continue
        for line_number , line in enumerate(content.splitlines(), start=1):
            for name, pattern in SECRET_PATTERNS.items():
                if re.search(pattern, line):
                    findings.append({
                        "file": str(file),
                        "severity": "HIGH",
                        "line_number": line_number,
                        "type": name,
                        "evidence": "[REDACTED - possible secret]"
                    })

    return json.dumps({
        "tool": "scan_secrets",
        "files_scanned": len(files),
        "findings_count": len(findings),
        "findings": findings
    }, indent=2)

@mcp.tool()
def scan_python_code(file_path:str) ->str:
    """
    Run bandit static analysis of one python file
    """

    file = safe_path(file_path)

    if file.suffix != ".py":
        raise ValueError("File is not a Python file")

    result = subprocess.run(
        [
            sys.executable, "-m", "bandit", "-f", "json", "-r", str(file)
        ],
        capture_output=True,
        text=True,
        timeout = 30
    )
    try:
        report = json.loads(result.stdout)
    except json.JSONDecodeError:
        return json.dumps({
            "error": "Failed to parse Bandit output",
            "output": result.stderr[:2000]
        })

    return json.dumps({
        "tools": "scan_python_code",
        "file": str(file),
        "metrics": report.get("metrics", {}),
        "findings": report.get("results", [])
    }, indent=2)
@mcp.tool()
def scan_dependencies(requirements_file: str = "requirements.txt") -> str:
    """
    Audit the dependencies listed in the specified requirements file for known vulnerabilities.audit
    """
    file = safe_path(requirements_file)

    if file.name != "requirements.txt":
        raise ValueError("File is not a requirements.txt file")

    result = subprocess.run(
        [
            sys.executable, "-m", "pip-audit","-r", str(file), "--format", "json"
        ],
        capture_output=True,
        text=True,
        timeout=120
    )

    try:
        report = json.loads(result.stdout)
    except json.JSONDecodeError:
        return json.dumps({
            "error": "Failed to parse pip-audit output",
            "returncode": result.returncode,
            "stderr": result.stderr[:2000]
        })

    return json.dumps({
        "tool": "scan_dependencies",
        "file": str(file.relative_to(SCAN_ROOT)),
        "findings": report
    }, indent=2)

if __name__ == "__main__":
    mcp.run(transport="stdio")