"""HTTP, browser fallback, and GitHub fetching."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile

import httpx2

from .store import BrowserInstallRequired


class Http:
    """Minimal JSON GET helper; returns the first successful response."""

    @staticmethod
    def get_json(urls, *, headers: dict[str, str] | None = None, proxy: str | None = None):
        if isinstance(urls, str):
            urls = [urls]
        for url in urls:
            try:
                response = httpx2.get(url, headers={"User-Agent": "evidence-cache", "Accept": "application/json", **(headers or {})}, proxy=proxy, timeout=30, follow_redirects=True)
            except httpx2.HTTPError:
                continue
            if response.status_code != 200:
                continue
            try:
                return response.json()
            except ValueError:
                continue
        return None


class Browser:
    """Optional headless-browser fallback driven by uvx, npx, or bunx."""

    RUNNERS = ("uvx", "npx", "bunx")
    PY_SCRIPT = """from playwright.sync_api import sync_playwright
import os
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()
    page.goto(os.environ["EVIDENCE_BROWSER_URL"], wait_until="domcontentloaded", timeout=30000)
    print(page.locator("body").inner_text())
    browser.close()
"""
    JS_SCRIPT = """const { chromium } = require('playwright');
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  await page.goto(process.env.EVIDENCE_BROWSER_URL, { waitUntil: 'domcontentloaded', timeout: 30000 });
  console.log(await page.locator('body').innerText());
  await browser.close();
})();
"""

    @classmethod
    def runner(cls) -> str | None:
        for name in cls.RUNNERS:
            if shutil.which(name):
                return name
        return None

    @classmethod
    def install(cls, runner: str) -> bool:
        executable = shutil.which(runner) or runner
        command = {
            "uvx": [executable, "playwright", "install", "chromium"],
            "npx": [executable, "--yes", "playwright", "install", "chromium"],
            "bunx": [executable, "playwright", "install", "chromium"],
        }
        try:
            result = subprocess.run(command[runner], check=False, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
        except (OSError, KeyError, subprocess.TimeoutExpired):
            return False
        return result.returncode == 0

    @classmethod
    def ensure(cls, *, allow_install: bool = False) -> str:
        """Return an approved browser runner or raise a machine-readable next step."""
        runner = cls.runner()
        if runner is None:
            raise BrowserInstallRequired("no uvx/npx/bunx found; install one, then rerun with --install-browser")
        if not allow_install and os.environ.get("EVIDENCE_INSTALL_BROWSER") != "1":
            raise BrowserInstallRequired("browser fallback is not approved; ask the user, then rerun with --install-browser or EVIDENCE_INSTALL_BROWSER=1")
        if not cls.install(runner):
            raise BrowserInstallRequired(f"browser install failed via {runner}; install Chromium manually and rerun")
        return runner

    @classmethod
    def fetch_json(cls, url: str, runner: str):
        if runner == "uvx":
            return cls._fetch_with_python(url)
        return cls._fetch_with_cli(url, runner)

    @classmethod
    def _fetch_with_python(cls, url: str):
        env = {**os.environ, "EVIDENCE_BROWSER_URL": url}
        executable = shutil.which("uvx") or "uvx"
        try:
            result = subprocess.run(
                [executable, "--from", "playwright", "python", "-c", cls.PY_SCRIPT], check=False, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        if result.returncode != 0:
            return None
        try:
            return json.loads(result.stdout)
        except ValueError:
            return None

    @classmethod
    def _fetch_with_cli(cls, url: str, runner: str):
        session = f"evidence-{os.getpid()}"
        executable = shutil.which(runner) or runner
        base = [executable, "playwright", "cli", "-s", session]
        if runner == "npx":
            base.insert(1, "--yes")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            for command in (base + ["open", url], base + ["eval", "document.body.innerText"], base + ["close"]):
                try:
                    result = subprocess.run(command, check=False, cwd=tmp, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
                except (OSError, subprocess.TimeoutExpired):
                    return None
                if command[-1] == "close":
                    continue
                if result.returncode != 0:
                    return None
                if command[-2] == "eval":
                    return cls._parse_eval(result.stdout)
        return None

    @classmethod
    def _parse_eval(cls, stdout: str):
        try:
            return json.loads(cls._result_text(stdout))
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _result_text(stdout: str):
        marker = "### Result"
        if marker not in stdout:
            return None
        body = stdout.split(marker, 1)[1].split("### Ran Playwright code", 1)[0].strip()
        try:
            value = json.loads(body)
        except ValueError:
            return body
        return value if isinstance(value, str) else json.dumps(value)


class GitHub:
    """GitHub REST with mirror, local proxy, and optional browser fallbacks."""

    API = "https://api.github.com"
    DEFAULT_MIRRORS = ("https://gh-proxy.com/", "https://v4.gh-proxy.com/")
    MIRRORS = tuple(part.strip() for part in os.environ.get("GITHUB_MIRROR", ",".join(DEFAULT_MIRRORS)).split(",") if part.strip())
    PROXY = os.environ.get("CLASH_PROXY", "http://127.0.0.1:7897")

    @staticmethod
    def _headers() -> dict[str, str]:
        token = os.environ.get("GITHUB_API_TOKEN") or os.environ.get("GITHUB_TOKEN")
        headers = {"Accept": "application/vnd.github+json", "User-Agent": "evidence-cache"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    @staticmethod
    def _anon_headers() -> dict[str, str]:
        return {"Accept": "application/vnd.github+json", "User-Agent": "evidence-cache"}

    @classmethod
    def _fetch(cls, path: str, *, allow_browser_install: bool = False):
        direct = f"{cls.API}{path}"
        data = Http.get_json(direct, headers=cls._headers())
        if data is not None:
            return data
        for mirror in cls.MIRRORS:
            data = Http.get_json(f"{mirror.rstrip('/')}/{direct}", headers=cls._anon_headers())
            if data is not None:
                return data
        data = Http.get_json(direct, headers=cls._headers(), proxy=cls.PROXY)
        if data is not None:
            return data
        runner = Browser.ensure(allow_install=allow_browser_install)
        return Browser.fetch_json(direct, runner) if runner is not None else None

    @classmethod
    def repo_info(cls, repo: str, *, allow_browser_install: bool = False):
        return cls._fetch(f"/repos/{repo}", allow_browser_install=allow_browser_install)

    @classmethod
    def latest_release(cls, repo: str, *, fresh: bool = False, allow_browser_install: bool = False):
        return cls._fetch(f"/repos/{repo}/releases/latest", allow_browser_install=allow_browser_install)
