import importlib.util
import json
import re
from pathlib import Path
from importlib.metadata import distribution, distributions, PackageNotFoundError
import shutil
import subprocess
import sys
import os
import folder_paths

USER_DATA_DIR = os.path.join(folder_paths.get_user_directory(), "DadosNodes")
os.makedirs(USER_DATA_DIR, exist_ok=True)

def is_package_installed(package_name):
    try:
        distribution(package_name)
        return True
    except PackageNotFoundError:
        return False

def install_package_if_missing(package_spec):
    package_spec = package_spec.split('#')[0].strip()
    match = re.match(r'^([a-zA-Z0-9\-_]+)', package_spec)
    if not match:
        return
    base_name = match.group(1)
    if is_package_installed(base_name):
        print(f"✅ {base_name} already installed.")
    else:
        print(f"⬇️ Installing {package_spec}...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", package_spec])

def ensure_deepseek_api():
    base_dir = os.path.dirname(os.path.abspath(__file__))
    api_dir = os.path.join(base_dir, "deepseek_api")
    if not os.path.exists(api_dir):
        print("DeepSeek-API not found. Cloning from GitHub...")
        try:
            subprocess.check_call([
                "git", "clone", "https://github.com/sums001/Deepseek-API.git", api_dir
            ])
            print("DeepSeek-API cloned successfully.")
        except subprocess.CalledProcessError as e:
            print(f"Failed to clone DeepSeek-API: {e}")
            return
    req_path = os.path.join(api_dir, "requirements.txt")
    if os.path.exists(req_path):
        print("Checking DeepSeek dependencies...")
        with open(req_path, 'r') as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith('#'):
                    continue
                install_package_if_missing(line)
    else:
        print("⚠️ requirements.txt not found in deepseek_api folder.")
    home = Path.home()
    playwright_cache = home / ".cache" / "ms-playwright"
    chromium_found = False
    if playwright_cache.exists():
        for item in playwright_cache.iterdir():
            if item.is_dir() and item.name.startswith("chromium-"):
                chromium_found = True
                break
    if chromium_found:
        print("✅ Playwright Chromium already installed.")
    else:
        print("⬇️ Installing Playwright Chromium browser...")
        try:
            subprocess.check_call([sys.executable, "-m", "playwright", "install", "chromium"])
            print("Playwright Chromium installed.")
        except subprocess.CalledProcessError as e:
            print(f"Failed to install Playwright Chromium: {e}")

def ensure_py3pin():
    if importlib.util.find_spec("py3pin") is None:
        print("py3pin is not installed. Installing...")
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "git+https://github.com/GgAaYyAaNn/py3-pinterest.git"])
            print("py3pin installed successfully.")
        except subprocess.CalledProcessError as e:
            print(f"Failed to install py3pin: {e}")
    else:
        print("✅ py3pin already installed.")

def normalize_git_url(url: str) -> str:
    return url.strip().rstrip("/").removesuffix(".git").lower()


def find_distribution(package_name: str):
    for dist in distributions():
        if dist.metadata.get("Name", "").lower() == package_name.lower():
            return dist
    return None


def get_remote_head_commit(repo_url: str) -> str | None:
    if not shutil.which("git"):
        return None
    result = subprocess.run(
        ["git", "ls-remote", repo_url, "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0 or not result.stdout.strip():
        return None
    return result.stdout.split()[0]


def confirm_replace(package_name: str, repo_url: str) -> bool:
    if not sys.stdin or not sys.stdin.isatty():
        print(f"⚠️ Non-interactive shell; keeping existing {package_name}.")
        return False

    while True:
        answer = input(f"Replace existing {package_name} with {repo_url}? [Y/n]: ").strip().lower()
        if answer in ("", "y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please enter y/yes or n/no (or press Enter for yes).")


def install_git_package(package_name: str, repo_url: str, replace: bool = False) -> None:
    if replace:
        subprocess.run(
            [sys.executable, "-m", "pip", "uninstall", "-y", package_name],
            check=False,
        )
    result = subprocess.run(
        [sys.executable, "-m", "pip", "install", "--no-cache-dir", f"git+{repo_url}"],
        check=False,
    )
    if result.returncode == 0:
        print(f"✅ {package_name} installed from {repo_url}.")
    else:
        print(f"❌ Failed to install {package_name} from {repo_url}.")


def ensure_git_package(package_name: str, repo_url: str) -> None:
    dist = find_distribution(package_name)

    # C: Not installed -> install automatically
    if dist is None:
        print(f"⬇️ {package_name} not found. Installing from {repo_url}...")
        install_git_package(package_name, repo_url, replace=False)
        return

    # A: Different package/fork installed -> prompt [Y/n] (default Yes)
    direct_url = json.loads(dist.read_text("direct_url.json") or "{}")
    if normalize_git_url(direct_url.get("url", "")) != normalize_git_url(repo_url):
        print(f"⚠️ A different '{package_name}' package is currently installed.")
        if confirm_replace(package_name, repo_url):
            install_git_package(package_name, repo_url, replace=True)
        else:
            print(f"ℹ️ Keeping existing {package_name} installation.")
        return

    # B: Your fork installed -> compare live commits and update if behind
    remote_commit = get_remote_head_commit(repo_url)
    if remote_commit is None:
        print(f"✅ {package_name} installed (skipped update check — git unavailable or offline).")
        return

    installed_commit = direct_url.get("vcs_info", {}).get("commit_id")
    if installed_commit != remote_commit:
        print(f"⬇️ Updating {package_name} ({(installed_commit or 'unknown')[:7]} -> {remote_commit[:7]})...")
        install_git_package(package_name, repo_url, replace=True)
    else:
        print(f"✅ {package_name} is up to date ({remote_commit[:7]}).")


ensure_py3pin()
ensure_git_package("dynamicprompts", "https://github.com/DadoIrie/dynamicprompts.git")