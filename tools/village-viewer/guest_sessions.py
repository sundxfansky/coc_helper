"""Browser identities for the shared Docker viewer. Only the signed cookie grants access."""

import hmac
import os
import re
import secrets
from copy import copy
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock

from localization import MessageError


GUEST_ID = re.compile(r"[0-9a-f]{32}")
MAX_ARMIES = 100
COOKIE_SECONDS = 365 * 24 * 3600


def signing_key(directory):
    """Publish a complete key once, including when two containers start on one volume."""
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = directory / ".signing-key"
    if not path.exists():
        with NamedTemporaryFile(dir=directory) as tmp:
            tmp.write(secrets.token_bytes(32))
            tmp.flush()
            try:
                os.link(tmp.name, path)
            except FileExistsError:
                pass
    key = path.read_bytes()
    if len(key) != 32:
        raise RuntimeError("Invalid guest signing key on the armies volume")
    return key


class GuestSessions:
    def __init__(self, library):
        self.library = library
        self.root = Path(library.path) / "guests"
        self.key = signing_key(self.root)
        # Local stacks using different ports on the same browser may share a host.
        self.cookie = "cochelper_guest_" + self.sign("cookie-name")[:12]
        self.save_lock = Lock()

    def sign(self, value):
        return hmac.digest(self.key, value.encode("ascii"), "sha256").hex()

    def read(self, headers):
        for part in headers.get("Cookie", "").split(";"):
            name, _, value = part.strip().partition("=")
            if name == self.cookie:
                owner, _, signature = value.partition(".")
                if (GUEST_ID.fullmatch(owner) and signature.isascii()
                        and hmac.compare_digest(signature, self.sign(owner))):
                    return owner
        return None

    def page(self, headers):
        owner = self.read(headers) or secrets.token_hex(16)
        secure = headers.get("X-Forwarded-Proto", "").split(",")[0].strip().lower() == "https"
        cookie = (f"{self.cookie}={owner}.{self.sign(owner)}; Path=/; Max-Age={COOKIE_SECONDS}; "
                  "HttpOnly; SameSite=Lax" + ("; Secure" if secure else ""))
        return owner, cookie

    def require(self, headers):
        owner = self.read(headers)
        # A stale tab must never save into a newly created guest's account.
        if owner is None or headers.get("X-COCHelper-Guest", owner) != owner:
            raise MessageError("guest_expired")
        return owner

    def armies(self, owner):
        if not GUEST_ID.fullmatch(owner):
            raise MessageError("guest_expired")
        # Share the read-only game catalogues, scope all three army directories.
        library = copy(self.library)
        library.path = self.root / owner / "armies"
        return library

    def save(self, owner, request):
        library = self.armies(owner)
        with self.save_lock:
            if request.get("id") is None:
                directory = library.directory(request.get("village", "home"))
                if sum(1 for _ in directory.glob("*.json")) >= MAX_ARMIES:
                    raise MessageError("guest_army_limit", limit=MAX_ARMIES)
            return library.save(request)
