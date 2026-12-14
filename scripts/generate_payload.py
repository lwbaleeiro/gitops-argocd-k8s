#!/usr/bin/env python3
"""
generate_payload.py

CLI script to generate test loads and publish them to the RabbitMQ queue.
Can be executed locally or inside a pod in the cluster.

Usage:
  python scripts/generate_payload.py --items 50 --size 128 --count 1
  python scripts/generate_payload.py --items 100 --size 256 --count 5 --interval 0.5
"""

import sys
import os

# Add the src/ directory to sys.path to reuse application modules
src_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)

if __name__ == "__main__":
    import argparse
    from producer import PUBLISH_DELAY_SECONDS, resolve_publish_delay, send_loads_batch

    parser = argparse.ArgumentParser(description="CLI Load Generator for RabbitMQ")
    parser.add_argument("--items", type=int, default=10, help="Number of items in the load (default: 10)")
    parser.add_argument("--size", type=int, default=64, help="Size in bytes per item (default: 64)")
    parser.add_argument("--source", type=str, default="cli-script", help="Load source identifier (default: cli-script)")
    parser.add_argument("--count", type=int, default=1, help="Number of loads to send (default: 1)")
    parser.add_argument(
        "--interval",
        type=float,
        default=None,
        help=f"Interval in seconds between loads (default: PUBLISH_DELAY_SECONDS={PUBLISH_DELAY_SECONDS})",
    )

    args = parser.parse_args()
    delay = resolve_publish_delay(args.interval)

    print(
        f"🚀 Starting to send {args.count} load(s)... "
        f"({args.items} items each, ~{args.size} bytes/item, delay: {delay:.2f}s)"
    )
    try:
        payloads = send_loads_batch(
            batch_count=args.count,
            item_count=args.items,
            item_size_bytes=args.size,
            source=args.source,
            publish_delay=delay,
        )
        for idx, payload in enumerate(payloads, start=1):
            print(
                f"[{idx}/{len(payloads)}] ✔ Load sent successfully! "
                f"ID: {payload['payload_id']} ({payload['payload_size_bytes']} bytes)"
            )
    except Exception as e:
        print(f"✘ Failed to send loads: {e}", file=sys.stderr)
        sys.exit(1)

