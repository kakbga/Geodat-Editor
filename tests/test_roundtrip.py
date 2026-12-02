"""Round-trip checker regression tests (fast, small inputs)."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = sys.executable
CHECKER = os.path.join(ROOT, "tools", "roundtrip.py")

PASSED, FAILED = [], []


def check(name, ok, detail=""):
    (PASSED if ok else FAILED).append(name)
    print(f"{'PASS' if ok else 'FAIL'} {name}  {detail}")


def run(*paths):
    return subprocess.run([PY, CHECKER, *paths, "--quiet"],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=ROOT, timeout=300)


def main():
    shots = os.path.join(ROOT, "shots")
    qx = os.path.join(shots, "hongguo.list")
    check("qx sample exists", os.path.isfile(qx), qx)
    result = run(qx)
    check("qx sample round-trips", result.returncode == 0, result.stdout.strip().splitlines()[-1:])
    check("no BUG reported", "BUG" not in result.stdout, result.stdout.strip()[-120:])

    # a file that mixes domains, keywords and CIDRs
    mixed = os.path.join(shots, "_roundtrip-mixed.list")
    with open(mixed, "w", encoding="utf-8") as fh:
        fh.write("DOMAIN-SUFFIX,mixed-a.com\nDOMAIN-KEYWORD,mixedkw\nIP-CIDR,10.9.8.0/24,no-resolve\n")
    try:
        result = run(mixed)
        check("mixed sample round-trips", result.returncode == 0, result.stdout.strip()[-120:])
    finally:
        os.remove(mixed)

    # a plain value list mixing domains and IPs must not lose the IPs
    plain = os.path.join(shots, "_roundtrip-plain.txt")
    with open(plain, "w", encoding="utf-8") as fh:
        fh.write("alpha.com\nbeta.com\n10.20.30.0/24\n")
    try:
        result = run(plain)
        check("plain value list keeps IPs", result.returncode == 0, result.stdout.strip()[-140:])
    finally:
        os.remove(plain)

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
