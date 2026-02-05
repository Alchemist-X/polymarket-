#!/usr/bin/env python3
"""CLI entry point for Polymarket username checker."""

import argparse
import logging
import sys

from db import DB_PATH, get_available_usernames, get_stats, init_db
from progress import ScanProgress, run_scan
from username_generator import get_phase1_stats, get_phase2_stats


def cmd_init(args):
    """Initialize database and populate with usernames."""
    init_db(DB_PATH)
    
    scanner = ScanProgress(initial_delay=args.delay)
    scanner.populate_usernames(category="phase1")
    
    stats = get_phase1_stats()
    print(f"\nPhase 1 username counts:")
    for key, value in stats.items():
        print(f"  {key}: {value:,}")


def cmd_scan(args):
    """Run username availability scan."""
    logging.info(f"Starting scan with delay={args.delay}s, limit={args.limit}, workers={args.workers}")
    
    run_scan(
        category=args.category,
        limit=args.limit,
        initial_delay=args.delay,
        workers=args.workers,
    )


def cmd_stats(args):
    """Show current statistics."""
    init_db(DB_PATH)
    stats = get_stats(DB_PATH)
    
    print(f"\n{'='*50}")
    print("Username Checker Statistics")
    print(f"{'='*50}")
    print(f"Total usernames: {stats['total']:,}")
    print(f"Checked: {stats['checked']:,} ({stats['progress_percent']:.1f}%)")
    print(f"Available: {stats['available']:,}")
    print(f"Taken: {stats['taken']:,}")
    print(f"Remaining: {stats['unchecked']:,}")
    
    if stats.get("by_type"):
        print(f"\nBy Type/Length:")
        for item in stats["by_type"]:
            print(f"  {item['type']}/{item['length']}: "
                  f"{item['checked']:,}/{item['total']:,} checked, "
                  f"{item['available']:,} available")


def cmd_list(args):
    """List available usernames."""
    init_db(DB_PATH)
    
    usernames = get_available_usernames(
        length=args.length,
        username_type=args.type,
        limit=args.limit,
        db_path=DB_PATH,
    )
    
    if not usernames:
        print("No available usernames found matching criteria")
        return
    
    print(f"\nAvailable usernames ({len(usernames)} shown):")
    print("-" * 40)
    
    for u in usernames:
        print(f"  {u['username']} ({u['type']}/{u['length']})")


def cmd_serve(args):
    """Start the API server."""
    from api_server import run_server
    
    print(f"Starting API server on {args.host}:{args.port}")
    run_server(host=args.host, port=args.port)


def cmd_test(args):
    """Test username availability for specific usernames."""
    from checker import UsernameChecker
    
    checker = UsernameChecker(initial_delay=0.3)
    
    print("Testing username availability:")
    for username in args.usernames:
        available = checker.check_username(username)
        status = "AVAILABLE ✓" if available else "TAKEN ✗"
        print(f"  {username}: {status}")
    
    print(f"\nRate limiter stats: {checker.get_stats()}")


def main():
    parser = argparse.ArgumentParser(
        description="Polymarket Username Availability Checker",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Enable verbose logging"
    )
    
    subparsers = parser.add_subparsers(dest="command", help="Commands")
    
    init_parser = subparsers.add_parser("init", help="Initialize database with usernames")
    init_parser.add_argument(
        "--delay", type=float, default=0.3,
        help="Initial request delay in seconds (default: 0.3)"
    )
    init_parser.set_defaults(func=cmd_init)
    
    scan_parser = subparsers.add_parser("scan", help="Scan usernames for availability")
    scan_parser.add_argument(
        "--delay", type=float, default=0.3,
        help="Initial request delay in seconds (default: 0.3)"
    )
    scan_parser.add_argument(
        "--limit", type=int, default=None,
        help="Maximum number of usernames to check"
    )
    scan_parser.add_argument(
        "--category", type=str, default=None,
        help="Filter by category (e.g., phase1)"
    )
    scan_parser.add_argument(
        "--workers", "-w", type=int, default=1,
        metavar="N",
        help="Number of parallel workers 1-20 (default: 1)"
    )
    scan_parser.set_defaults(func=cmd_scan)
    
    stats_parser = subparsers.add_parser("stats", help="Show statistics")
    stats_parser.set_defaults(func=cmd_stats)
    
    list_parser = subparsers.add_parser("list", help="List available usernames")
    list_parser.add_argument(
        "--length", type=int, choices=[3, 4],
        help="Filter by length"
    )
    list_parser.add_argument(
        "--type", type=str, choices=["numeric", "alpha", "alphanumeric"],
        help="Filter by type"
    )
    list_parser.add_argument(
        "--limit", type=int, default=100,
        help="Maximum number to show (default: 100)"
    )
    list_parser.set_defaults(func=cmd_list)
    
    serve_parser = subparsers.add_parser("serve", help="Start API server")
    serve_parser.add_argument(
        "--host", type=str, default="0.0.0.0",
        help="Host to bind to (default: 0.0.0.0)"
    )
    serve_parser.add_argument(
        "--port", type=int, default=8000,
        help="Port to bind to (default: 8000)"
    )
    serve_parser.set_defaults(func=cmd_serve)
    
    test_parser = subparsers.add_parser("test", help="Test specific usernames")
    test_parser.add_argument(
        "usernames", nargs="+",
        help="Usernames to test"
    )
    test_parser.set_defaults(func=cmd_test)
    
    args = parser.parse_args()
    
    log_level = logging.DEBUG if args.verbose else logging.INFO
    logging.basicConfig(
        level=log_level,
        format="%(asctime)s - %(levelname)s - %(message)s"
    )
    
    if args.command is None:
        parser.print_help()
        sys.exit(1)
    
    args.func(args)


if __name__ == "__main__":
    main()
