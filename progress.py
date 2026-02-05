"""Progress tracking with tqdm for username scanning."""

import logging
import threading
from pathlib import Path
from typing import Generator, List, Optional, Tuple

from tqdm import tqdm

from checker import UsernameChecker
from db import (
    DB_PATH,
    get_stats,
    get_unchecked_usernames,
    init_db,
    insert_usernames_batch,
    update_scan_progress,
    update_username_status_batch,
)
from username_generator import generate_phase1_usernames, get_phase1_stats

logger = logging.getLogger(__name__)


class ScanProgress:
    """Manages scanning progress with tqdm progress bar and resume capability."""

    def __init__(
        self,
        db_path: Path = DB_PATH,
        batch_size: int = 100,
        initial_delay: float = 0.3,
    ):
        self.db_path = db_path
        self.batch_size = batch_size
        self.checker = UsernameChecker(initial_delay=initial_delay)
        
        init_db(db_path)

    def populate_usernames(self, category: str = "phase1") -> int:
        """Populate database with usernames if not already present."""
        stats = get_stats(self.db_path)
        
        if stats["total"] > 0:
            logger.info(f"Database already has {stats['total']:,} usernames")
            return stats["total"]
        
        logger.info("Populating database with usernames...")
        
        if category == "phase1":
            generator = generate_phase1_usernames()
            expected_stats = get_phase1_stats()
            total = expected_stats["total"]
        else:
            raise ValueError(f"Unknown category: {category}")
        
        batch = []
        inserted = 0
        
        with tqdm(total=total, desc="Generating usernames", unit="u") as pbar:
            for username, length, utype, cat in generator:
                batch.append((username, length, utype, cat))
                
                if len(batch) >= 10000:
                    inserted += insert_usernames_batch(batch, self.db_path)
                    pbar.update(len(batch))
                    batch = []
            
            if batch:
                inserted += insert_usernames_batch(batch, self.db_path)
                pbar.update(len(batch))
        
        logger.info(f"Inserted {inserted:,} usernames into database")
        return inserted

    def scan(
        self,
        category: Optional[str] = None,
        limit: Optional[int] = None,
        workers: int = 1,
    ) -> dict:
        """
        Scan usernames for availability with progress bar.
        
        Automatically resumes from where it left off.
        
        Args:
            category: Filter by category (e.g., 'phase1')
            limit: Maximum number of usernames to check
            workers: Number of parallel workers (1-20)
            
        Returns:
            Statistics dict
        """
        self.populate_usernames()
        
        unchecked = get_unchecked_usernames(category=category, db_path=self.db_path)
        
        if limit:
            unchecked = unchecked[:limit]
        
        if not unchecked:
            logger.info("No unchecked usernames found")
            return get_stats(self.db_path)
        
        total = len(unchecked)
        checked = 0
        available_count = 0
        
        stats = get_stats(self.db_path)
        initial_checked = stats["checked"]
        initial_total = stats["total"]
        
        if workers > 10:
            logger.warning(f"Using {workers} workers may hit rate limits (35 req/s max)")
        
        if workers > 1:
            return self._scan_parallel(
                unchecked, total, initial_checked, initial_total, 
                category, workers
            )
        
        with tqdm(
            total=total,
            desc="Checking usernames",
            unit="u",
            bar_format="{l_bar}{bar}| {n_fmt}/{total_fmt} [{elapsed}<{remaining}, {rate_fmt}] Available: {postfix}",
        ) as pbar:
            pbar.set_postfix_str("0")
            
            batch_results = []
            
            for item in unchecked:
                username = item["username"]
                
                try:
                    available = self.checker.check_username(username)
                    batch_results.append((username, available))
                    
                    if available:
                        available_count += 1
                    
                    checked += 1
                    pbar.update(1)
                    pbar.set_postfix_str(str(available_count))
                    
                    if len(batch_results) >= self.batch_size:
                        update_username_status_batch(batch_results, self.db_path)
                        batch_results = []
                        
                        update_scan_progress(
                            category=category or "all",
                            total_count=initial_total,
                            checked_count=initial_checked + checked,
                            available_count=available_count,
                            last_username=username,
                            db_path=self.db_path,
                        )
                
                except KeyboardInterrupt:
                    logger.info("\nScan interrupted by user")
                    if batch_results:
                        update_username_status_batch(batch_results, self.db_path)
                    break
                
                except Exception as e:
                    logger.error(f"Error checking {username}: {e}")
                    continue
            
            if batch_results:
                update_username_status_batch(batch_results, self.db_path)
        
        return self._print_summary()

    def _scan_parallel(
        self,
        unchecked: List[dict],
        total: int,
        initial_checked: int,
        initial_total: int,
        category: Optional[str],
        workers: int,
    ) -> dict:
        """Scan usernames in parallel batches."""
        checked = 0
        available_count = 0
        lock = threading.Lock()
        
        parallel_batch_size = workers * 10
        
        with tqdm(
            total=total,
            desc=f"Checking ({workers} workers)",
            unit="u",
            bar_format="{l_bar}{bar}| {n_fmt}/{total_fmt} [{elapsed}<{remaining}, {rate_fmt}] Available: {postfix}",
        ) as pbar:
            pbar.set_postfix_str("0")
            
            all_results = []
            
            for i in range(0, total, parallel_batch_size):
                batch_items = unchecked[i:i + parallel_batch_size]
                batch_usernames = [item["username"] for item in batch_items]
                
                def on_result(username: str, available: bool):
                    nonlocal available_count
                    with lock:
                        if available:
                            available_count += 1
                        pbar.update(1)
                        pbar.set_postfix_str(str(available_count))
                
                try:
                    results = self.checker.check_usernames_parallel(
                        batch_usernames,
                        workers=workers,
                        callback=on_result
                    )
                    all_results.extend(results)
                    checked += len(results)
                    
                    update_username_status_batch(results, self.db_path)
                    
                    update_scan_progress(
                        category=category or "all",
                        total_count=initial_total,
                        checked_count=initial_checked + checked,
                        available_count=available_count,
                        last_username=batch_usernames[-1] if batch_usernames else None,
                        db_path=self.db_path,
                    )
                    
                except KeyboardInterrupt:
                    logger.info("\nScan interrupted by user")
                    if all_results:
                        update_username_status_batch(all_results, self.db_path)
                    break
                
                except Exception as e:
                    logger.error(f"Batch error: {e}")
                    continue
        
        return self._print_summary()

    def _print_summary(self) -> dict:
        """Print scan summary and return final stats."""
        final_stats = get_stats(self.db_path)
        rate_stats = self.checker.get_stats()
        
        print(f"\n{'='*50}")
        print("Scan Summary")
        print(f"{'='*50}")
        print(f"Total usernames: {final_stats['total']:,}")
        print(f"Checked: {final_stats['checked']:,} ({final_stats['progress_percent']:.1f}%)")
        print(f"Available: {final_stats['available']:,}")
        print(f"Taken: {final_stats['taken']:,}")
        print(f"Remaining: {final_stats['unchecked']:,}")
        print(f"\nRate limiter stats:")
        print(f"  Requests: {rate_stats['total_requests']:,}")
        print(f"  Throttles: {rate_stats['throttle_count']}")
        print(f"  Current delay: {rate_stats['current_delay']:.3f}s")
        print(f"  Avg rate: {rate_stats['requests_per_second']:.2f} req/s")
        
        return final_stats

    def get_current_stats(self) -> dict:
        """Get current scanning statistics."""
        return get_stats(self.db_path)


def run_scan(
    category: Optional[str] = None,
    limit: Optional[int] = None,
    initial_delay: float = 0.3,
    workers: int = 1,
) -> dict:
    """Convenience function to run a scan."""
    scanner = ScanProgress(initial_delay=initial_delay)
    return scanner.scan(category=category, limit=limit, workers=workers)


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s"
    )
    
    run_scan(limit=10)
