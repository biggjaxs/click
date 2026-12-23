"""Roxxe signs itself on YOUR Mac, so macOS keeps its permissions across updates.

macOS remembers permissions (Screen Recording, Accessibility) by an app's signature. Each Mac makes its
own signing key the first time Roxxe is installed (kept in a private keychain inside Roxxe's settings
folder; it never leaves this Mac), and every new version of Roxxe is stamped with it when it's installed.
So each update looks like the same app to macOS, and no shared key has to be stored anywhere online.
"""
from __future__ import annotations

import logging
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

log = logging.getLogger("click.selfsign")
NAME = "Roxxe Local Signing"
# always the one that comes with macOS: a newer one (Homebrew) packs the key in a way macOS can't read
# ("MAC verification failed"), and then Roxxe couldn't sign itself
OPENSSL = "/usr/bin/openssl"


def _run(*cmd, **kw) -> subprocess.CompletedProcess:
    return subprocess.run(list(cmd), capture_output=True, text=True, timeout=kw.pop("timeout", 120), **kw)


class Signer:
    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.keychain = self.folder / "click-signing.keychain-db"
        self.pw_file = self.folder / "click-signing.key"
        self.cert_file = self.folder / "click-signing-cert.pem"

    # ---- the identity (made once per Mac) ----------------------------------------------------------------
    def _password(self) -> str:
        if not self.pw_file.exists():
            self.pw_file.write_text(secrets.token_hex(24))
            os.chmod(self.pw_file, 0o600)
        return self.pw_file.read_text().strip()

    def identity(self) -> str:
        """The SHA-1 of this Mac's Roxxe signing identity, creating it the first time."""
        pw = self._password()
        if not self.keychain.exists():
            r = _run("security", "create-keychain", "-p", pw, str(self.keychain))
            if r.returncode:
                raise RuntimeError(f"couldn't create the signing keychain: {r.stderr.strip()}")
            _run("security", "set-keychain-settings", str(self.keychain))  # never auto-lock
        _run("security", "unlock-keychain", "-p", pw, str(self.keychain))
        found = self._find()
        if found:
            # codesign accepts this Mac's own key by its fingerprint even though macOS doesn't "trust" it, and
            # permissions are remembered by that fingerprint, so no password box is needed (it used to ask
            # once, and if that box was missed every update stayed unsigned and lost its permissions)
            return found
        tmp = Path(tempfile.mkdtemp())
        try:
            key, cert, p12 = tmp / "k.pem", tmp / "c.pem", tmp / "s.p12"
            # an exact settings file, so no default extensions sneak in (codesign rejects unknown ones)
            cfg = tmp / "req.cnf"
            cfg.write_text(f"[req]\ndistinguished_name=dn\nprompt=no\nx509_extensions=ext\n[dn]\nCN={NAME}\n"
                           "[ext]\nbasicConstraints=critical,CA:false\nkeyUsage=critical,digitalSignature\n"
                           "extendedKeyUsage=critical,codeSigning\n")
            r = _run(OPENSSL, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(key), "-out", str(cert),
                     "-days", "7300", "-config", str(cfg))
            if r.returncode:
                raise RuntimeError(f"couldn't make a signing key: {r.stderr.strip()[:200]}")
            p12pw = secrets.token_hex(16)
            r = _run(OPENSSL, "pkcs12", "-export", "-inkey", str(key), "-in", str(cert), "-out", str(p12),
                     "-passout", f"pass:{p12pw}", "-name", NAME)
            if r.returncode:
                raise RuntimeError(f"couldn't package the signing key: {r.stderr.strip()[:200]}")
            r = _run("security", "import", str(p12), "-k", str(self.keychain), "-P", p12pw, "-T", "/usr/bin/codesign")
            if r.returncode:
                raise RuntimeError(f"couldn't store the signing key: {r.stderr.strip()[:200]}")
            _run("security", "set-key-partition-list", "-S", "apple-tool:,apple:,codesign:", "-s", "-k", pw,
                 str(self.keychain))
            shutil.copy(cert, self.cert_file)  # the public half (not secret), needed to trust it
        finally:
            shutil.rmtree(tmp, ignore_errors=True)  # the key now only lives in Roxxe's private keychain
        found = self._find()
        if not found:
            raise RuntimeError("the signing key was made but can't be found")
        return found

    def _valid(self) -> bool:
        r = _run("security", "find-identity", "-v", "-p", "codesigning", str(self.keychain))
        return NAME in r.stdout

    def _ensure_trusted(self) -> None:
        """macOS only signs with a key it trusts. Trusting this Mac's own key needs the Mac's password once
        (the standard macOS password box); after that every update is signed silently."""
        if self._valid():
            return
        if not self.cert_file.exists():
            raise RuntimeError("the signing certificate is missing")
        args = ["security", "add-trusted-cert", "-d", "-r", "trustRoot", "-p", "codeSign",
                "-k", "/Library/Keychains/System.keychain", str(self.cert_file)]
        if os.environ.get("CI"):
            r = _run("sudo", *args)
        else:
            cmd = " ".join("'" + a.replace("'", "'\\''") + "'" for a in args)
            prompt = "Roxxe needs your password once, so future updates keep their permissions."
            r = _run("osascript", "-e", f'do shell script "{cmd}" with prompt "{prompt}" with administrator privileges',
                     timeout=300)
        if r.returncode or not self._valid():
            raise RuntimeError("the signing key wasn't trusted (password box cancelled?)")

    def _find(self) -> str | None:
        r = _run("security", "find-identity", "-p", "codesigning", str(self.keychain))
        for line in r.stdout.splitlines():
            if NAME in line:
                parts = line.split()
                if len(parts) >= 2 and len(parts[1]) == 40:
                    return parts[1]
        return None

    # ---- signing an app -------------------------------------------------------------------------------------
    @staticmethod
    def signed_by_us(app: Path) -> bool:
        r = _run("codesign", "-dvv", str(app))
        return f"Authority={NAME}" in (r.stderr + r.stdout)

    @staticmethod
    def _entitlements(app: Path) -> Path | None:
        bundled = app / "Contents" / "Resources" / "entitlements.plist"
        if bundled.exists():
            return bundled
        r = _run("codesign", "-d", "--entitlements", "-", "--xml", str(app))
        if r.returncode == 0 and "<plist" in r.stdout:
            f = Path(tempfile.mkstemp(suffix=".plist")[1])
            f.write_text(r.stdout[r.stdout.index("<?xml") if "<?xml" in r.stdout else r.stdout.index("<plist"):])
            return f
        return None

    @staticmethod
    def lock_frameworks(app: Path) -> int:
        """Make each framework's Versions folder read-only (its files stay as they are). The web engine inside Roxxe
        tries to create an empty Versions/Resources folder every time Roxxe starts; that breaks Roxxe's signature,
        and macOS then refuses Screen Recording / Accessibility even when they're switched on. A read-only folder
        stops it. Folder permissions aren't part of the signature."""
        n = 0
        for v in Path(app).rglob("*.framework/Versions"):
            if v.is_dir() and not v.is_symlink():
                v.chmod(0o555)
                n += 1
        return n

    @staticmethod
    def unlock_frameworks(app: Path) -> None:
        """Undo lock_frameworks, so the app can be re-signed, replaced or deleted."""
        for v in Path(app).rglob("*.framework/Versions"):
            if v.is_dir() and not v.is_symlink():
                v.chmod(0o755)

    @staticmethod
    def tidy_frameworks(app: Path) -> list[str]:
        """Apple only allows real versions (A, 5...) and the Current link inside a framework's Versions folder. The
        build leaves an empty extra folder there (QtWebEngineCore.framework/Versions/Resources), which breaks the
        strict signature check: macOS then can't tell a new Roxxe is the same app you allowed, so Screen Recording
        and Accessibility look switched on in Settings but are refused. Take such leftovers out before signing."""
        removed = []
        for versions in app.rglob("*.framework/Versions"):
            if versions.is_symlink() or not versions.is_dir():
                continue
            current = versions / "Current"
            keep = {current.resolve().name} if current.is_symlink() else set()
            for entry in versions.iterdir():
                if entry.name == "Current" or entry.name in keep or entry.is_symlink():
                    continue
                if entry.is_dir() and not any(entry.iterdir()):  # empty: not a version, just a leftover
                    entry.rmdir()
                    removed.append(str(entry.relative_to(app)))
        return removed

    def sign(self, app: Path) -> None:
        """Stamp a copy of Roxxe (not the running one) with this Mac's identity, and check it."""
        ident = self.identity()
        self.unlock_frameworks(app)
        _run("xattr", "-dr", "com.apple.quarantine", str(app))
        for leftover in self.tidy_frameworks(app):
            log.info("removed a leftover that breaks signing: %s", leftover)
        cmd = ["codesign", "--force", "--deep", "--timestamp=none", "-s", ident]
        ent = self._entitlements(app)
        if ent:
            cmd += ["--options", "runtime", "--entitlements", str(ent)]
        # codesign only finds keys in keychains on the search list: add Roxxe's for a moment
        before = [ln.strip().strip('"') for ln in _run("security", "list-keychains", "-d", "user").stdout.splitlines()
                  if ln.strip()]
        if str(self.keychain) not in before:
            r0 = _run("security", "list-keychains", "-d", "user", "-s", str(self.keychain), *before)
            if r0.returncode:
                print("DIAG list-keychains:", r0.returncode, r0.stderr.strip())
        try:
            r = _run(*cmd, str(app), timeout=600)
            if r.returncode:
                diag = (_run("security", "list-keychains", "-d", "user").stdout.strip() + " || "
                        + _run("security", "find-identity", "-v", "-p", "codesigning").stdout.strip() + " || "
                        + _run("security", "find-identity", "-p", "codesigning", str(self.keychain)).stdout.strip())
                log.warning("signing diagnostics: %s", diag)
                print("DIAG:", diag.replace("\n", " ¶ "))
                r2 = _run("codesign", "--force", "-s", ident, "--keychain", str(self.keychain), "-v", str(app))
                print("DIAG retry:", r2.returncode, r2.stderr.replace("\n", " ¶ ")[-400:])
        finally:
            if str(self.keychain) not in before and before:
                _run("security", "list-keychains", "-d", "user", "-s", *before)
        if r.returncode:
            diag = _run("security", "find-identity", "-v", "-p", "codesigning").stdout.strip()[-300:]
            raise RuntimeError(f"signing failed: {r.stderr.strip()[-300:]} | identities: {diag}")
        # the strict check is the one that matters for keeping macOS permissions across installs
        r = _run("codesign", "--verify", "--deep", "--strict", str(app))
        if r.returncode:
            raise RuntimeError(f"the signed app didn't verify: {r.stderr.strip()[-300:]}")
        self.lock_frameworks(app)


def selftest(app: Path) -> int:
    """CI check: make an identity in a throwaway folder and sign a copy of the built app."""
    work = Path(tempfile.mkdtemp())
    copy = work / "Roxxe.app"
    subprocess.run(["ditto", str(app), str(copy)], check=True)
    s = Signer(work)
    ok = False
    for _ in range(2):  # a busy build computer can fail once
        try:
            s.sign(copy)
        except Exception as exc:  # noqa: BLE001
            print(f"::error::signing failed: {str(exc)[-400:]}")
        ok = Signer.signed_by_us(copy)
        if ok:
            break
    if not ok:
        print("::error::the copy isn't signed by this Mac's own key")
    if ok:  # and the stamped copy must still start
        env = {**os.environ, "HOME": str(work / "home"), "QT_QPA_PLATFORM": "offscreen"}
        (work / "home").mkdir()
        out = ""
        for _ in range(2):
            try:
                r = subprocess.run([str(copy / "Contents" / "MacOS" / "Roxxe"), "--selftest"], capture_output=True, text=True,
                                   timeout=130, env=env)
                out = f"exit {r.returncode}\n{r.stdout}{r.stderr}"
            except subprocess.TimeoutExpired as exc:
                out = "took longer than 130 seconds\n" + str(exc.stdout or "")[-1500:] + str(exc.stderr or "")[-1500:]
            ok = "SELFTEST OK" in out
            if ok:
                break
        if not ok:
            print(out[-2000:])
            print("::error::the signed copy didn't start: " + out[-700:].replace("\n", " | "))
    print("SELFSIGN OK" if ok else "SELFSIGN FAILED")
    subprocess.run(["security", "delete-keychain", str(s.keychain)], capture_output=True)
    shutil.rmtree(work, ignore_errors=True)
    return 0 if ok else 1


if __name__ == "__main__" and len(sys.argv) > 1:
    raise SystemExit(selftest(Path(sys.argv[1])))
