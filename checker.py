"""Polymarket username availability checker using profile page check."""

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Optional, Tuple

import requests

from rate_limiter import AdaptiveRateLimiter

logger = logging.getLogger(__name__)

PROFILE_URL_TEMPLATE = "https://polymarket.com/@{username}"


class UsernameChecker:
    """Check username availability on Polymarket via search API."""

    def __init__(
        self,
        initial_delay: float = 0.3,
        min_delay: float = 0.1,
        max_delay: float = 30.0,
    ):
        self.rate_limiter = AdaptiveRateLimiter(
            current_delay=initial_delay,
            min_delay=min_delay,
            max_delay=max_delay,
            backoff_factor=2.0,
            recovery_factor=0.95,
            success_threshold=20,
        )
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "PolymarketUsernameChecker/1.0",
            "Accept": "application/json",
        })

    def _check_profile_exists(self, username: str, max_retries: int = 5) -> bool:
        """
        Check if a profile exists by requesting the profile page.
        
        Returns:
            True if profile exists (username is taken)
            False if profile doesn't exist (username is available)
        """
        url = PROFILE_URL_TEMPLATE.format(username=username)

        for attempt in range(max_retries):
            self.rate_limiter.wait()

            try:
                resp = self.session.head(url, timeout=30, allow_redirects=True)

                if resp.status_code == 429:
                    retry_after = int(resp.headers.get("Retry-After", 0))
                    logger.warning(f"Rate limited (429). Retry-After: {retry_after}s")
                    self.rate_limiter.on_throttle(retry_after)
                    continue

                if resp.status_code == 503:
                    logger.warning(f"Service unavailable (503). Attempt {attempt + 1}")
                    self.rate_limiter.on_throttle()
                    continue

                self.rate_limiter.on_success()
                
                if resp.status_code == 404:
                    return False
                elif resp.status_code == 200:
                    return True
                else:
                    logger.warning(f"Unexpected status {resp.status_code} for {username}")
                    return True

            except requests.exceptions.Timeout:
                logger.warning(f"Timeout. Attempt {attempt + 1}/{max_retries}")
                self.rate_limiter.on_throttle()

            except requests.exceptions.RequestException as e:
                logger.error(f"Request error: {e}. Attempt {attempt + 1}/{max_retries}")
                if attempt == max_retries - 1:
                    raise
                time.sleep(2**attempt)

        logger.error(f"Max retries exceeded for: {username}")
        return True

    def check_username(self, username: str) -> bool:
        """
        Check if a username is available on Polymarket.
        
        Uses direct profile page check (404 = available, 200 = taken).
        
        Returns:
            True if the username is available (not taken)
            False if the username is taken
        """
        profile_exists = self._check_profile_exists(username)
        return not profile_exists

    def check_usernames_batch(
        self,
        usernames: List[str],
        callback: Optional[callable] = None
    ) -> List[Tuple[str, bool]]:
        """
        Check multiple usernames and return results.
        
        Args:
            usernames: List of usernames to check
            callback: Optional callback(username, available, index, total) for progress
            
        Returns:
            List of (username, available) tuples
        """
        results = []
        total = len(usernames)
        
        for i, username in enumerate(usernames):
            try:
                available = self.check_username(username)
                results.append((username, available))
                
                if callback:
                    callback(username, available, i + 1, total)
                    
            except Exception as e:
                logger.error(f"Error checking {username}: {e}")
                results.append((username, None))
        
        return results

    def check_usernames_parallel(
        self,
        usernames: List[str],
        workers: int = 5,
        callback: Optional[callable] = None
    ) -> List[Tuple[str, bool]]:
        """
        Check multiple usernames in parallel using ThreadPoolExecutor.
        
        Args:
            usernames: List of usernames to check
            workers: Number of parallel workers (1-20)
            callback: Optional callback(username, available) for each result
            
        Returns:
            List of (username, available) tuples
        """
        results = []
        lock = threading.Lock()
        
        def check_one(username: str) -> Tuple[str, bool]:
            try:
                available = self.check_username(username)
                return (username, available)
            except Exception as e:
                logger.error(f"Error checking {username}: {e}")
                return (username, None)
        
        with ThreadPoolExecutor(max_workers=workers) as executor:
            futures = {executor.submit(check_one, u): u for u in usernames}
            
            for future in as_completed(futures):
                username = futures[future]
                try:
                    result = future.result()
                    with lock:
                        results.append(result)
                    if callback:
                        callback(result[0], result[1])
                except Exception as e:
                    logger.error(f"Future error for {username}: {e}")
                    with lock:
                        results.append((username, None))
        
        return results

    def get_stats(self) -> Dict[str, Any]:
        """Get rate limiter statistics."""
        return self.rate_limiter.stats()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    
    checker = UsernameChecker()
    
    test_usernames = ["polymarket", "abc", "123", "xyz789", "zzz"]
    
    print("Testing username availability:")
    for username in test_usernames:
        available = checker.check_username(username)
        status = "AVAILABLE" if available else "TAKEN"
        print(f"  {username}: {status}")
    
    print(f"\nRate limiter stats: {checker.get_stats()}")
