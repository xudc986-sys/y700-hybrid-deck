#!/usr/bin/python3
"""Bound one optional Store fetch in the local Steam UI. No account or login changes."""
import json
import re
import time
import urllib.request

try:
    import websocket
    WS_ERROR = websocket.WebSocketException
except ImportError:  # keep policy helpers importable for offline tests
    websocket = None
    WS_ERROR = OSError

HOOK = r"""(()=>{
  if (location.origin !== 'https://steamloopback.host') return 'wait';
  if (window.App?.m_bServicesInitialized) return 'already-ready';
  if (typeof AbortSignal.timeout !== 'function' || typeof fetch !== 'function') return 'unsupported';
  const original = window.fetch;
  function restore() {
    if (window.fetch === bounded) window.fetch = original;
  }
  function bounded(resource, options) {
    if (typeof resource === 'string' &&
        /^https:\/\/store\.steampowered\.com\/dynamicstore\/userdata\/(?:\?|$)/.test(resource) &&
        (!options?.method || options.method === 'GET') && !options?.signal) {
      restore();
      return original.call(this, resource, {...options, signal: AbortSignal.timeout(5000)});
    }
    return original.apply(this, arguments);
  }
  window.fetch = bounded;
  setTimeout(restore, 65000);
  return 'armed';
})()"""
LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))
STORE_URL = re.compile(r"^https://store\.steampowered\.com/dynamicstore/userdata/(?:\?|$)")
TIMEOUT_MS = 5000
RESTORE_AFTER_MS = 65000
STOP_STATES = ("armed", "already-ready", "unsupported")


def eligible(resource, options=None):
    """Same rule as the page hook: one plain store GET without its own signal."""
    if not isinstance(resource, str) or not STORE_URL.match(resource):
        return False
    options = options or {}
    method = options.get("method")
    if method and str(method).upper() != "GET":
        return False
    if options.get("signal"):
        return False
    return True


def next_step(status):
    """After one attach attempt: stop on a definite answer, otherwise retry."""
    return "stop" if status in STOP_STATES else "retry"


class Window:
    """Offline model of the hook lifecycle; mirrors the page script."""

    def __init__(self, state="armed", now_ms=0):
        self.state = state
        self.expires = now_ms + RESTORE_AFTER_MS

    def tick(self, now_ms):
        if self.state == "armed" and now_ms >= self.expires:
            self.state = "restored"
        return self.state

    def fetch(self, resource, options=None, now_ms=0):
        self.tick(now_ms)
        if self.state == "armed" and eligible(resource, options):
            self.state = "restored"
            return "bounded"
        return "pass"


def attach():
    with LOCAL.open("http://127.0.0.1:8080/json/list", timeout=.7) as response:
        pages = json.load(response)
    for page in pages:
        endpoint = page.get("webSocketDebuggerUrl", "")
        if (page.get("type") != "page" or page.get("title") != "SharedJSContext"
                or not page.get("url", "").startswith("https://steamloopback.host/")
                or not re.fullmatch(r"ws://127\.0\.0\.1:8080/devtools/page/[0-9A-Fa-f]+", endpoint)):
            continue
        ws = websocket.create_connection(endpoint, timeout=1, suppress_origin=True,
                                         http_no_proxy=["127.0.0.1"])
        try:
            ws.send(json.dumps({"id": 1, "method": "Runtime.evaluate",
                                "params": {"expression": HOOK, "returnByValue": True}}))
            reply = json.loads(ws.recv())
            return reply.get("result", {}).get("result", {}).get("value")
        finally:
            ws.close()


def main():
    if websocket is None:
        print("websocket-client missing. Kept default behavior.")
        return
    deadline = time.monotonic() + 55
    while time.monotonic() < deadline:
        try:
            status = attach()
            if next_step(status) == "stop":
                print("Steam Store startup timeout:", status)
                return
        except (OSError, ValueError, WS_ERROR):
            pass
        time.sleep(.15)
    print("Steam UI unavailable. Kept default behavior.")


if __name__ == "__main__":
    main()
