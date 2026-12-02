"""Version consistency test: one source, everything else derived from it."""
import io
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
sys.path.insert(0, SRC)

from version import APP_VERSION  # noqa: E402
from server import APP_VERSION as SERVER_VERSION  # noqa: E402

PASSED, FAILED = [], []


def check(name, ok, detail=""):
    (PASSED if ok else FAILED).append(name)
    print(f"{'PASS' if ok else 'FAIL'} {name}  {detail}")


def read(rel):
    return io.open(os.path.join(ROOT, rel), encoding="utf-8").read()


def main():
    check("version is semver", bool(re.match(r"^\d+\.\d+\.\d+$", APP_VERSION)), APP_VERSION)
    check("server uses the same version", SERVER_VERSION == APP_VERSION,
          f"{SERVER_VERSION} vs {APP_VERSION}")

    app = read("src/app.py")
    check("app.py imports the version", "from version import APP_VERSION" in app)
    check("app.py has no literal version", not re.search(r'APP_VERSION\s*=\s*"', app))

    parts = APP_VERSION.split(".")
    info_path = os.path.join(ROOT, "build", "version_info.txt")
    if os.path.isfile(info_path):
        version_info = io.open(info_path, encoding="utf-8").read()
        check("version_info filevers matches",
              f"filevers=({parts[0]}, {parts[1]}, {parts[2]}, 0)" in version_info,
              re.search(r"filevers=\([^)]*\)", version_info).group(0))
        check("version_info prodvers matches",
              f"prodvers=({parts[0]}, {parts[1]}, {parts[2]}, 0)" in version_info,
              re.search(r"prodvers=\([^)]*\)", version_info).group(0))
        check("version_info FileVersion string",
              f'StringStruct("FileVersion", "{APP_VERSION}")' in version_info)
        check("version_info ProductVersion string",
              f'StringStruct("ProductVersion", "{APP_VERSION}")' in version_info)
    else:
        check("version_info is generated on demand", True, "not built yet")

    html = read("src/web/index.html")
    check("index.html title has no version", "<title>RuleForge</title>" in html)
    check("appVer span starts empty", '<span class="ver" id="appVer"></span>' in html)
    check("index.html has no hardcoded version", APP_VERSION not in html)

    js = read("src/web/app.js")
    check("title is set from /api/health", "document.title = `RuleForge ${version}`" in js)

    install = read("build/install.ps1")
    check("install.ps1 has no literal version", not re.search(r"\$AppVersion\s*=\s*'\d", install))
    check("install.ps1 reads version.txt", "version.txt" in install)

    build_ps1 = read("build/build.ps1")
    check("build.ps1 reads src/version.py", "src\\version.py" in build_ps1)
    check("build.ps1 generates version_info", "version_info.txt" in build_ps1)
    check("build.ps1 stamps version.txt", "version.txt" in build_ps1)

    packaged_readme = read("build/README.txt")
    check("packaged README uses the @VERSION@ placeholder", "@VERSION@" in packaged_readme)
    check("packaged README has no literal version",
          not re.search(r"(?<![\d.])\d+\.\d+\.\d+(?![\d.])", packaged_readme))
    check("build.ps1 stamps the packaged README", "readmeText.Replace('@VERSION@', $Version)" in build_ps1)

    workflow = read(".github/workflows/build.yml")
    check("CI reads src/version.py", "src/version.py" in workflow)

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
