"""Username generator for Polymarket username checker."""

import itertools
import string
from typing import Generator, List, Literal

UsernameType = Literal["numeric", "alpha", "alphanumeric"]


def generate_numeric(length: int) -> Generator[str, None, None]:
    """Generate all numeric usernames of given length (e.g., 000-999 for length=3)."""
    for i in range(10**length):
        yield str(i).zfill(length)


def generate_alpha(length: int) -> Generator[str, None, None]:
    """Generate all lowercase alphabetic usernames of given length."""
    for combo in itertools.product(string.ascii_lowercase, repeat=length):
        yield "".join(combo)


def generate_alphanumeric(length: int) -> Generator[str, None, None]:
    """Generate all alphanumeric usernames of given length."""
    chars = string.ascii_lowercase + string.digits
    for combo in itertools.product(chars, repeat=length):
        yield "".join(combo)


def get_username_type(username: str) -> UsernameType:
    """Determine the type of a username."""
    if username.isdigit():
        return "numeric"
    elif username.isalpha():
        return "alpha"
    else:
        return "alphanumeric"


def count_usernames(length: int, username_type: UsernameType) -> int:
    """Calculate total count of usernames for given parameters."""
    if username_type == "numeric":
        return 10**length
    elif username_type == "alpha":
        return 26**length
    else:
        return 36**length


def generate_phase1_usernames() -> Generator[tuple[str, int, UsernameType, str], None, None]:
    """
    Generate all Phase 1 usernames in priority order.
    
    Yields: (username, length, type, category)
    
    Priority order:
    1. 3-digit numeric (most scarce)
    2. 3-letter alpha
    3. 4-digit numeric
    4. 3-char alphanumeric (excluding pure numeric and pure alpha)
    """
    for username in generate_numeric(3):
        yield (username, 3, "numeric", "phase1")
    
    for username in generate_alpha(3):
        yield (username, 3, "alpha", "phase1")
    
    for username in generate_numeric(4):
        yield (username, 4, "numeric", "phase1")
    
    for username in generate_alphanumeric(3):
        if not username.isdigit() and not username.isalpha():
            yield (username, 3, "alphanumeric", "phase1")


def generate_phase2_usernames() -> Generator[tuple[str, int, UsernameType, str], None, None]:
    """
    Generate Phase 2 usernames (larger sets, for future use).
    
    Yields: (username, length, type, category)
    """
    for username in generate_alpha(4):
        yield (username, 4, "alpha", "phase2")
    
    for username in generate_alphanumeric(4):
        if not username.isdigit() and not username.isalpha():
            yield (username, 4, "alphanumeric", "phase2")


def get_phase1_stats() -> dict:
    """Get statistics for Phase 1 usernames."""
    return {
        "3_digit_numeric": count_usernames(3, "numeric"),
        "3_letter_alpha": count_usernames(3, "alpha"),
        "4_digit_numeric": count_usernames(4, "numeric"),
        "3_char_alphanumeric": count_usernames(3, "alphanumeric") - count_usernames(3, "numeric") - count_usernames(3, "alpha"),
        "total": (
            count_usernames(3, "numeric") +
            count_usernames(3, "alpha") +
            count_usernames(4, "numeric") +
            count_usernames(3, "alphanumeric") - count_usernames(3, "numeric") - count_usernames(3, "alpha")
        )
    }


def get_phase2_stats() -> dict:
    """Get statistics for Phase 2 usernames."""
    return {
        "4_letter_alpha": count_usernames(4, "alpha"),
        "4_char_alphanumeric": count_usernames(4, "alphanumeric") - count_usernames(4, "numeric") - count_usernames(4, "alpha"),
        "total": (
            count_usernames(4, "alpha") +
            count_usernames(4, "alphanumeric") - count_usernames(4, "numeric") - count_usernames(4, "alpha")
        )
    }


if __name__ == "__main__":
    stats = get_phase1_stats()
    print("Phase 1 Username Statistics:")
    for key, value in stats.items():
        print(f"  {key}: {value:,}")
    
    print("\nPhase 2 Username Statistics:")
    stats2 = get_phase2_stats()
    for key, value in stats2.items():
        print(f"  {key}: {value:,}")
