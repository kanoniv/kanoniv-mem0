"""Side-by-side demo: mem0 alone vs mem0 + Kanoniv identity resolution.

Shows the problem: same person, different IDs = fragmented memory.
Shows the fix: Kanoniv resolves IDs to canonical entities automatically.

Run:
    pip install kanoniv-mem0
    export OPENAI_API_KEY=sk-...
    python demo.py --kanoniv-key kn_live_...
"""

from __future__ import annotations

import argparse
import os
import sys


def separator(title: str) -> None:
    print(f"\n{'=' * 60}")
    print(f"  {title}")
    print(f"{'=' * 60}\n")


def run_vanilla_mem0() -> None:
    """Show the problem: mem0 without identity resolution."""
    from mem0 import Memory

    separator("WITHOUT Identity Resolution (vanilla mem0)")

    m = Memory()

    # Agent A talks to Bill via his personal email
    print("Agent A adds memory for bill@acme.com...")
    m.add(
        "I'm Bill, VP of Engineering at Acme Corp. Switch us to annual billing.",
        user_id="bill@acme.com",
    )

    # Agent B talks to the same person via his work email
    print("Agent B adds memory for william.smith@acme.com...")
    m.add(
        "This is William Smith. We need a quote for 50 Enterprise seats.",
        user_id="william.smith@acme.com",
    )

    # Agent C talks to the same person via phone
    print("Agent C adds memory for +1-555-0142...")
    m.add(
        "Hi, it's Bill from Acme. Can we get SSO enabled on our account?",
        user_id="+1-555-0142",
    )

    # Now search - each ID only sees its own memories
    print("\n--- Searching for 'billing' as bill@acme.com ---")
    results = m.search("billing", user_id="bill@acme.com")
    print(f"Found {len(results)} memories:")
    for r in results:
        print(f"  - {r['memory']}")

    print("\n--- Searching for 'billing' as william.smith@acme.com ---")
    results = m.search("billing", user_id="william.smith@acme.com")
    print(f"Found {len(results)} memories:")
    for r in results:
        print(f"  - {r['memory']}")

    print("\n--- Getting ALL memories for bill@acme.com ---")
    results = m.get_all(user_id="bill@acme.com")
    print(f"Total: {len(results)} memories")

    print("\n--- Getting ALL memories for william.smith@acme.com ---")
    results = m.get_all(user_id="william.smith@acme.com")
    print(f"Total: {len(results)} memories")

    print("\nPROBLEM: Same person, 3 different IDs, 3 isolated memory silos.")
    print("Agent C has no idea what Agent A and Agent B learned.\n")

    m.reset()


def run_kanoniv_mem0(kanoniv_api_key: str) -> None:
    """Show the fix: mem0 + Kanoniv identity resolution."""
    from kanoniv_mem0 import KanonivMemory

    separator("WITH Identity Resolution (mem0 + Kanoniv)")

    m = KanonivMemory(kanoniv_api_key=kanoniv_api_key, source_name="mem0-demo")

    # Same three agents, same three IDs
    print("Agent A adds memory for bill@acme.com...")
    m.add(
        "I'm Bill, VP of Engineering at Acme Corp. Switch us to annual billing.",
        user_id="bill@acme.com",
    )

    print("Agent B adds memory for william.smith@acme.com...")
    m.add(
        "This is William Smith. We need a quote for 50 Enterprise seats.",
        user_id="william.smith@acme.com",
    )

    print("Agent C adds memory for +1-555-0142...")
    m.add(
        "Hi, it's Bill from Acme. Can we get SSO enabled on our account?",
        user_id="+1-555-0142",
    )

    # Now search - ALL IDs resolve to the same canonical entity
    print("\n--- Searching for 'billing' as bill@acme.com ---")
    results = m.search("billing", user_id="bill@acme.com")
    print(f"Found {len(results)} memories:")
    for r in results:
        print(f"  - {r['memory']}")

    print("\n--- Searching for 'billing' as william.smith@acme.com ---")
    results = m.search("billing", user_id="william.smith@acme.com")
    print(f"Found {len(results)} memories:")
    for r in results:
        print(f"  - {r['memory']}")

    print("\n--- Getting ALL memories for bill@acme.com ---")
    results = m.get_all(user_id="bill@acme.com")
    print(f"Total: {len(results)} memories (from ALL agents)")

    print("\n--- Getting ALL memories for william.smith@acme.com ---")
    results = m.get_all(user_id="william.smith@acme.com")
    print(f"Total: {len(results)} memories (same entity!)")

    # Show the resolution
    print(f"\n--- Identity Resolution ---")
    eid1 = m.get_entity_id("bill@acme.com")
    eid2 = m.get_entity_id("william.smith@acme.com")
    eid3 = m.get_entity_id("+1-555-0142")
    print(f"bill@acme.com           -> {eid1}")
    print(f"william.smith@acme.com  -> {eid2}")
    print(f"+1-555-0142             -> {eid3}")

    if eid1 == eid2 == eid3:
        print("\nAll three IDs resolved to the SAME canonical entity.")
    elif eid1 == eid2:
        print("\nEmail IDs resolved to the same entity. Phone may need more data to match.")

    print("\nFIX: Same person, different IDs, unified memory.")
    print("Every agent sees the full context from every other agent.\n")

    m.reset()


def main() -> None:
    parser = argparse.ArgumentParser(description="mem0 + Kanoniv identity resolution demo")
    parser.add_argument("--kanoniv-key", default=os.environ.get("KANONIV_API_KEY"), help="Kanoniv API key")
    parser.add_argument("--skip-vanilla", action="store_true", help="Skip vanilla mem0 demo")
    args = parser.parse_args()

    if not os.environ.get("OPENAI_API_KEY"):
        print("ERROR: Set OPENAI_API_KEY env var (mem0 needs it for embeddings)")
        sys.exit(1)

    if not args.skip_vanilla:
        run_vanilla_mem0()

    if args.kanoniv_key:
        run_kanoniv_mem0(args.kanoniv_key)
    else:
        print("Skipping Kanoniv demo (no --kanoniv-key provided)")
        print("Get a free API key at https://app.kanoniv.com")


if __name__ == "__main__":
    main()
