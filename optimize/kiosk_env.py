"""Shared desktop-independent helpers for the Bilibili voice-search wrapper."""


def merge_env(base, extra):
    """Combine PATH-like variables without discarding the caller's entries."""
    out = dict(base)
    for key, value in extra.items():
        if key in ('LD_LIBRARY_PATH', 'GI_TYPELIB_PATH'):
            joined = ':'.join(p for p in (str(value), str(base.get(key, ''))) if p)
            out[key] = joined
        else:
            out[key] = value
    return out
