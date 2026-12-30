"""Round-trip checker regression tests (fast, small inputs)."""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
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


def sample_dir():
    candidates = [os.environ.get("RULEFORGE_SAMPLES", ""),
                  os.path.join(ROOT, "_samples"),
                  os.path.join(ROOT, "shots")]
    for path in candidates:
        if path and os.path.isfile(os.path.join(path, "hongguo.list")):
            return path
    return ""


def canonical_checks():
    sys.path.insert(0, ROOT)
    sys.path.insert(0, os.path.join(ROOT, "src"))
    from tools.roundtrip import canonical

    wildcard = {"type": "wildcard", "value": "*.cdn.com"}
    pattern = {"type": "pattern", "value": "*.cdn.com"}
    label_regex = {"type": "regexp", "value": r"^[^.]+\.cdn\.com$"}
    glob_regex = {"type": "regexp", "value": r"^.*\.cdn\.com$"}
    plain_regex = {"type": "regexp", "value": "^a{1,2}$"}

    check("DOMAIN-WILDCARD is not a label pattern",
          canonical(wildcard) != canonical(pattern),
          f"{canonical(wildcard)} vs {canonical(pattern)}")
    check("label pattern == label DAT regex", canonical(pattern) == canonical(label_regex),
          f"{canonical(pattern)} vs {canonical(label_regex)}")
    check("DOMAIN-WILDCARD == glob DAT regex", canonical(wildcard) == canonical(glob_regex),
          f"{canonical(wildcard)} vs {canonical(glob_regex)}")
    check("ordinary regex stays distinct", canonical(plain_regex) != canonical(wildcard),
          str(canonical(plain_regex)))
    subdomain = {"type": "pattern", "value": ".onlysub.com"}
    sub_regex = {"type": "regexp", "value": r"^(?:[^.]+\.)+onlysub\.com$"}
    midpattern = {"type": "pattern", "value": "sub.*.example.com"}
    midregex = {"type": "regexp", "value": r"^sub\.[^.]+\.example\.com$"}
    check("subdomain-only pattern == DAT regex",
          canonical(subdomain) == canonical(sub_regex),
          f"{canonical(subdomain)} vs {canonical(sub_regex)}")
    check("mid wildcard pattern == DAT regex",
          canonical(midpattern) == canonical(midregex),
          f"{canonical(midpattern)} vs {canonical(midregex)}")

    check("domain2 equals suffix", canonical({"type": "domain2", "value": "x.com"})
          == canonical({"type": "domain", "value": "x.com"}), "")
    check("dotless equals its regexp", canonical({"type": "dotless", "value": "lan"})
          == canonical({"type": "regexp", "value": "^lan$"}), "")
    check("MATCH equals FINAL", canonical({"type": "rule", "value": "MATCH,DIRECT"})
          == canonical({"type": "rule", "value": "FINAL,DIRECT"}), "")



def main():
    canonical_checks()
    work = tempfile.mkdtemp(prefix="rf-roundtrip-")

    # a real QuantumultX list when the fixtures are around, otherwise a local one
    samples = sample_dir()
    if samples:
        qx = os.path.join(samples, "hongguo.list")
    else:
        qx = os.path.join(work, "hongguo.list")
        with open(qx, "w", encoding="utf-8") as fh:
            fh.write("HOST-SUFFIX, hongguoapp.com, REJECT\n"
                     "HOST-KEYWORD, hongguo.ad, REJECT\n"
                     "IP-CIDR, 10.0.0.0/8, no-resolve\n")
    check("qx sample exists", os.path.isfile(qx), qx)
    result = run(qx)
    check("qx sample round-trips", result.returncode == 0, result.stdout.strip().splitlines()[-1:])
    check("no BUG reported", "BUG" not in result.stdout, result.stdout.strip()[-120:])

    # a file that mixes domains, keywords and CIDRs
    mixed = os.path.join(work, "mixed.list")
    with open(mixed, "w", encoding="utf-8") as fh:
        fh.write("DOMAIN-SUFFIX,mixed-a.com\nDOMAIN-KEYWORD,mixedkw\nIP-CIDR,10.9.8.0/24,no-resolve\n")
    result = run(mixed)
    check("mixed sample round-trips", result.returncode == 0, result.stdout.strip()[-120:])

    # a plain value list mixing domains and IPs must not lose the IPs
    plain = os.path.join(work, "plain.txt")
    with open(plain, "w", encoding="utf-8") as fh:
        fh.write("alpha.com\nbeta.com\n10.20.30.0/24\n")
    result = run(plain)
    check("plain value list keeps IPs", result.returncode == 0, result.stdout.strip()[-140:])

    # the new mihomo YAML provider forms (domain: .x / mid-* ; ipcidr)
    provider = os.path.join(work, "provider.yaml")
    with open(provider, "w", encoding="utf-8") as fh:
        fh.write('payload:\n'
                 '  - "+.suffix.com"\n'
                 '  - "exact.com"\n'
                 '  - ".subonly.com"\n'
                 '  - "sub.*.example.com"\n'
                 '  - "*.star.com"\n')
    ip_provider = os.path.join(work, "ip-provider.yaml")
    with open(ip_provider, "w", encoding="utf-8") as fh:
        fh.write('payload:\n  - "10.0.0.0/8"\n  - "2001:db8::/32"\n')
    result = run(provider, ip_provider)
    check("yaml provider round-trips", result.returncode == 0,
          result.stdout.strip().splitlines()[-1:])
    check("yaml provider has no BUG/ERROR",
          "BUG" not in result.stdout and "ERROR" not in result.stdout,
          result.stdout.strip()[-160:])

    globs = os.path.join(work, "globs.list")
    with open(globs, "w", encoding="utf-8") as fh:
        fh.write("DOMAIN-WILDCARD,*.example.com\n"
                 "DOMAIN-WILDCARD,api-?.example.com\n"
                 "DOMAIN-REGEX,^\\S+$\n")
    result = run(globs)
    check("DOMAIN-WILDCARD / regex sample round-trips", result.returncode == 0,
          result.stdout.strip().splitlines()[-1:])
    check("DOMAIN-WILDCARD / regex sample has no BUG/ERROR",
          "BUG" not in result.stdout and "ERROR" not in result.stdout,
          result.stdout.strip()[-160:])

    for name in os.listdir(work):
        try:
            os.remove(os.path.join(work, name))
        except OSError:
            pass
    try:
        os.rmdir(work)
    except OSError:
        pass

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
