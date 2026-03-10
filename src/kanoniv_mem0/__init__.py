"""Identity resolution for mem0.

Resolves user_ids to canonical entities via Kanoniv's identity graph.
Same person, different IDs = unified memory.

Usage::

    from kanoniv_mem0 import KanonivMemory

    m = KanonivMemory(kanoniv_api_key="kn_live_...")

    # These two user_ids resolve to the same canonical entity
    m.add("I prefer annual billing", user_id="bill@acme.com")
    m.add("Quote me for 50 seats", user_id="william.smith@acme.com")

    # Search finds memories from BOTH identifiers
    m.search("billing", user_id="bill@acme.com")
"""

__version__ = "0.1.0"

from .memory import KanonivMemory

__all__ = ["KanonivMemory"]
