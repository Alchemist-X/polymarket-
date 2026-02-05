"""SQLite database operations for username checker."""

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Dict, Generator, List, Optional, Tuple

DB_PATH = Path(__file__).parent / "usernames.db"


def get_connection(db_path: Path = DB_PATH) -> sqlite3.Connection:
    """Get a database connection."""
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def get_db(db_path: Path = DB_PATH) -> Generator[sqlite3.Connection, None, None]:
    """Context manager for database connections."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db(db_path: Path = DB_PATH) -> None:
    """Initialize the database schema."""
    with get_db(db_path) as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS usernames (
                username TEXT PRIMARY KEY,
                length INTEGER NOT NULL,
                type TEXT NOT NULL,
                category TEXT NOT NULL,
                available BOOLEAN,
                checked_at TIMESTAMP
            );
            
            CREATE INDEX IF NOT EXISTS idx_usernames_available 
                ON usernames(available);
            CREATE INDEX IF NOT EXISTS idx_usernames_type 
                ON usernames(type);
            CREATE INDEX IF NOT EXISTS idx_usernames_length 
                ON usernames(length);
            CREATE INDEX IF NOT EXISTS idx_usernames_category 
                ON usernames(category);
            CREATE INDEX IF NOT EXISTS idx_usernames_unchecked 
                ON usernames(available) WHERE available IS NULL;
            
            CREATE TABLE IF NOT EXISTS scan_progress (
                category TEXT PRIMARY KEY,
                total_count INTEGER NOT NULL,
                checked_count INTEGER NOT NULL DEFAULT 0,
                available_count INTEGER NOT NULL DEFAULT 0,
                last_username TEXT,
                updated_at TIMESTAMP
            );
        """)


def insert_usernames_batch(
    usernames: List[Tuple[str, int, str, str]],
    db_path: Path = DB_PATH
) -> int:
    """
    Insert usernames in batch (skip if exists).
    
    Args:
        usernames: List of (username, length, type, category)
    
    Returns:
        Number of new usernames inserted
    """
    with get_db(db_path) as conn:
        cursor = conn.executemany(
            """INSERT OR IGNORE INTO usernames 
               (username, length, type, category, available, checked_at)
               VALUES (?, ?, ?, ?, NULL, NULL)""",
            usernames
        )
        return cursor.rowcount


def update_username_status(
    username: str,
    available: bool,
    db_path: Path = DB_PATH
) -> None:
    """Update the availability status of a username."""
    with get_db(db_path) as conn:
        conn.execute(
            """UPDATE usernames 
               SET available = ?, checked_at = ?
               WHERE username = ?""",
            (available, datetime.utcnow().isoformat(), username)
        )


def update_username_status_batch(
    results: List[Tuple[str, bool]],
    db_path: Path = DB_PATH
) -> None:
    """Update multiple username statuses at once."""
    now = datetime.utcnow().isoformat()
    with get_db(db_path) as conn:
        conn.executemany(
            """UPDATE usernames 
               SET available = ?, checked_at = ?
               WHERE username = ?""",
            [(available, now, username) for username, available in results]
        )


def get_unchecked_usernames(
    category: Optional[str] = None,
    limit: Optional[int] = None,
    db_path: Path = DB_PATH
) -> List[Dict]:
    """Get usernames that haven't been checked yet."""
    with get_db(db_path) as conn:
        query = """
            SELECT username, length, type, category FROM usernames 
            WHERE available IS NULL
        """
        params = []
        
        if category:
            query += " AND category = ?"
            params.append(category)
        
        query += """
            ORDER BY 
                CASE 
                    WHEN type = 'numeric' AND length = 3 THEN 1
                    WHEN type = 'alpha' AND length = 3 THEN 2
                    WHEN type = 'numeric' AND length = 4 THEN 3
                    WHEN type = 'alphanumeric' AND length = 3 THEN 4
                    WHEN type = 'alpha' AND length = 4 THEN 5
                    WHEN type = 'alphanumeric' AND length = 4 THEN 6
                    ELSE 7
                END,
                username
        """
        
        if limit:
            query += " LIMIT ?"
            params.append(limit)
        
        rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]


def get_available_usernames(
    length: Optional[int] = None,
    username_type: Optional[str] = None,
    category: Optional[str] = None,
    limit: int = 1000,
    offset: int = 0,
    db_path: Path = DB_PATH
) -> List[Dict]:
    """Get available usernames with optional filters."""
    with get_db(db_path) as conn:
        query = "SELECT * FROM usernames WHERE available = 1"
        params = []
        
        if length:
            query += " AND length = ?"
            params.append(length)
        
        if username_type:
            query += " AND type = ?"
            params.append(username_type)
        
        if category:
            query += " AND category = ?"
            params.append(category)
        
        query += " ORDER BY length ASC, username ASC LIMIT ? OFFSET ?"
        params.extend([limit, offset])
        
        rows = conn.execute(query, params).fetchall()
        return [dict(row) for row in rows]


def get_stats(db_path: Path = DB_PATH) -> Dict:
    """Get overall statistics."""
    with get_db(db_path) as conn:
        stats = {}
        
        row = conn.execute("""
            SELECT 
                COUNT(*) as total,
                SUM(CASE WHEN available IS NOT NULL THEN 1 ELSE 0 END) as checked,
                SUM(CASE WHEN available = 1 THEN 1 ELSE 0 END) as available,
                SUM(CASE WHEN available = 0 THEN 1 ELSE 0 END) as taken
            FROM usernames
        """).fetchone()
        
        total = row["total"] or 0
        checked = row["checked"] or 0
        available = row["available"] or 0
        taken = row["taken"] or 0
        
        stats["total"] = total
        stats["checked"] = checked
        stats["available"] = available
        stats["taken"] = taken
        stats["unchecked"] = total - checked
        stats["progress_percent"] = round(checked / total * 100, 2) if total > 0 else 0
        
        by_type = conn.execute("""
            SELECT type, length,
                COUNT(*) as total,
                SUM(CASE WHEN available IS NOT NULL THEN 1 ELSE 0 END) as checked,
                SUM(CASE WHEN available = 1 THEN 1 ELSE 0 END) as available
            FROM usernames
            GROUP BY type, length
            ORDER BY length, type
        """).fetchall()
        
        stats["by_type"] = [dict(row) for row in by_type]
        
        return stats


def update_scan_progress(
    category: str,
    total_count: int,
    checked_count: int,
    available_count: int,
    last_username: Optional[str] = None,
    db_path: Path = DB_PATH
) -> None:
    """Update scan progress for a category."""
    with get_db(db_path) as conn:
        conn.execute(
            """INSERT OR REPLACE INTO scan_progress 
               (category, total_count, checked_count, available_count, last_username, updated_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (category, total_count, checked_count, available_count, 
             last_username, datetime.utcnow().isoformat())
        )


def get_scan_progress(category: str, db_path: Path = DB_PATH) -> Optional[Dict]:
    """Get scan progress for a category."""
    with get_db(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM scan_progress WHERE category = ?",
            (category,)
        ).fetchone()
        return dict(row) if row else None


def get_all_scan_progress(db_path: Path = DB_PATH) -> List[Dict]:
    """Get all scan progress entries."""
    with get_db(db_path) as conn:
        rows = conn.execute("SELECT * FROM scan_progress ORDER BY category").fetchall()
        return [dict(row) for row in rows]


def count_usernames_in_db(
    category: Optional[str] = None,
    db_path: Path = DB_PATH
) -> int:
    """Count total usernames in database."""
    with get_db(db_path) as conn:
        if category:
            row = conn.execute(
                "SELECT COUNT(*) as cnt FROM usernames WHERE category = ?",
                (category,)
            ).fetchone()
        else:
            row = conn.execute("SELECT COUNT(*) as cnt FROM usernames").fetchone()
        return row["cnt"]


if __name__ == "__main__":
    init_db()
    print(f"Database initialized at {DB_PATH}")
    stats = get_stats()
    print(f"Stats: {stats}")
