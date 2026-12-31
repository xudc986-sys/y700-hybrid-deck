#!/usr/bin/python3
"""Bound one optional Store fetch in the local Steam UI. No account or login changes."""
import json
import re
import time
import urllib.request

import websocket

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
    deadline = time.monotonic() + 55
    while time.monotonic() < deadline:
        try:
            status = attach()
            if status in ("armed", "already-ready", "unsupported"):
                print("Steam Store startup timeout:", status)
                return
        except (OSError, ValueError, websocket.WebSocketException):
            pass
        time.sleep(.15)
    print("Steam UI unavailable. Kept default behavior.")


if __name__ == "__main__":
    main()
