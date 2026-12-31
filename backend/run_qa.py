"""Local QA entry point. Only --mysql-test opts in to the test container."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


BACKEND = Path(__file__).resolve().parent
FRONTEND = BACKEND.parent / "frontend"


def run(mysql_test=False):
    env = os.environ.copy()
    env.pop("ATLAS_ENV", None)
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        raise FileNotFoundError("npm")
    python = [sys.executable, "-B", "-m", "unittest"]
    print("Backend: offline tests (MySQL integration skipped)", flush=True)
    subprocess.run([*python, "discover"], cwd=BACKEND, env=env, check=True)
    subprocess.run([npm, "run", "lint"], cwd=FRONTEND, env=env, check=True)
    with TemporaryDirectory(dir=FRONTEND, prefix=".qa-build-") as output:
        subprocess.run([npm, "run", "build", "--", "--outDir", output],
                       cwd=FRONTEND, env=env, check=True)
    if mysql_test:
        print("Backend: isolated MySQL integration", flush=True)
        subprocess.run([*python, "-v", "test_mysql_constraints"], cwd=BACKEND,
                       env={**env, "ATLAS_ENV": "mysql-test"}, check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--mysql-test", action="store_true")
    try:
        run(parser.parse_args().mysql_test)
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)
    except OSError as error:
        sys.exit(f"QA could not run. Check local dependencies and permissions ({error.errno}).")
    print("QA passed.")
