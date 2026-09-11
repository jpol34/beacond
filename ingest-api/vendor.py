"""Offline MAC OUI -> vendor lookup, using Wireshark's bundled manuf database."""
from __future__ import annotations

from typing import Optional

from manuf import manuf

_parser = manuf.MacParser()


def is_locally_administered(mac: str) -> bool:
    """True if the MAC's U/L bit is set -- i.e. randomized/private, not vendor-assigned."""
    try:
        first_octet = int(mac.split(":")[0].split("-")[0], 16)
    except (ValueError, IndexError):
        return False
    return bool(first_octet & 0b10)


def lookup_vendor(mac: str) -> Optional[str]:
    if is_locally_administered(mac):
        return "(randomized/private address)"
    return _parser.get_manuf_long(mac) or _parser.get_manuf(mac)
