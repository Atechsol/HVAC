# Backend/utils/timezone.py

"""
IST Timezone utilities for consistent datetime handling.
All timestamps are stored in MongoDB as UTC, displayed as IST (UTC+5:30).
"""

from datetime import datetime, timezone, timedelta
from typing import Optional, Union

# Indian Standard Time (IST) = UTC+5:30
IST = timezone(timedelta(hours=5, minutes=30))


def now_ist() -> datetime:
    """
    Get current datetime in IST with timezone info.
    
    Returns:
        datetime: Current time in IST timezone (timezone-aware)
    
    Example:
        >>> now_ist()
        datetime(2026, 2, 18, 14, 30, 0, tzinfo=IST)
    """
    return datetime.now(IST)


def now_utc() -> datetime:
    """
    Get current datetime in UTC with timezone info.
    
    Returns:
        datetime: Current time in UTC timezone (timezone-aware)
    
    Example:
        >>> now_utc()
        datetime(2026, 2, 18, 9, 0, 0, tzinfo=UTC)
    """
    return datetime.now(timezone.utc)


def utc_to_ist(utc_dt: datetime) -> datetime:
    """
    Convert UTC datetime to IST.
    Handles both timezone-aware and naive datetimes.
    
    Args:
        utc_dt: UTC datetime (naive or aware)
    
    Returns:
        datetime: IST datetime (timezone-aware)
    
    Example:
        >>> utc = datetime(2026, 2, 18, 9, 0, 0)
        >>> utc_to_ist(utc)
        datetime(2026, 2, 18, 14, 30, 0, tzinfo=IST)
    """
    if utc_dt.tzinfo is None:
        # Assume naive datetime is UTC
        utc_dt = utc_dt.replace(tzinfo=timezone.utc)
    
    return utc_dt.astimezone(IST)


def ist_to_utc(ist_dt: datetime) -> datetime:
    """
    Convert IST datetime to UTC.
    Handles both timezone-aware and naive datetimes.
    
    Args:
        ist_dt: IST datetime (naive or aware)
    
    Returns:
        datetime: UTC datetime (timezone-aware)
    
    Example:
        >>> ist = datetime(2026, 2, 18, 14, 30, 0)
        >>> ist_to_utc(ist)
        datetime(2026, 2, 18, 9, 0, 0, tzinfo=UTC)
    """
    if ist_dt.tzinfo is None:
        # Assume naive datetime is IST
        ist_dt = ist_dt.replace(tzinfo=IST)
    
    return ist_dt.astimezone(timezone.utc)


def get_ist_date_string(dt: Optional[datetime] = None) -> str:
    """
    Get date string in YYYY-MM-DD format (IST).
    
    Args:
        dt: Datetime to convert (default: now in IST)
    
    Returns:
        str: Date string in IST (e.g., "2026-02-18")
    
    Example:
        >>> get_ist_date_string()
        "2026-02-18"
    """
    if dt is None:
        dt = now_ist()
    elif dt.tzinfo is None:
        # Assume naive datetime is UTC, convert to IST
        dt = utc_to_ist(dt)
    else:
        # Convert any timezone to IST
        dt = dt.astimezone(IST)
    
    return dt.strftime("%Y-%m-%d")


def parse_ist_datetime(dt_string: str) -> datetime:
    """
    Parse ISO datetime string and convert to IST.
    Handles various formats: with timezone, UTC ('Z'), or naive.
    
    Args:
        dt_string: ISO format datetime string
    
    Returns:
        datetime: Parsed datetime in IST (timezone-aware)
    
    Examples:
        >>> parse_ist_datetime("2026-02-18T14:30:00+05:30")  # IST
        datetime(2026, 2, 18, 14, 30, 0, tzinfo=IST)
        
        >>> parse_ist_datetime("2026-02-18T09:00:00Z")  # UTC
        datetime(2026, 2, 18, 14, 30, 0, tzinfo=IST)
        
        >>> parse_ist_datetime("2026-02-18T14:30:00")  # Naive (assume IST)
        datetime(2026, 2, 18, 14, 30, 0, tzinfo=IST)
    """
    try:
        # Replace 'Z' with '+00:00' for UTC
        dt_string = dt_string.replace('Z', '+00:00')
        
        # Parse ISO format
        dt = datetime.fromisoformat(dt_string)
        
        # Convert to IST
        if dt.tzinfo is None:
            # Naive datetime - assume IST
            dt = dt.replace(tzinfo=IST)
        else:
            # Convert to IST
            dt = dt.astimezone(IST)
        
        return dt
    
    except Exception as e:
        raise ValueError(f"Invalid datetime string: {dt_string}") from e


def to_ist_string(dt: datetime) -> str:
    """
    Convert datetime to IST ISO string.
    
    Args:
        dt: Datetime (any timezone or naive)
    
    Returns:
        str: ISO format string in IST (e.g., "2026-02-18T14:30:00+05:30")
    
    Example:
        >>> utc_dt = datetime(2026, 2, 18, 9, 0, 0, tzinfo=timezone.utc)
        >>> to_ist_string(utc_dt)
        "2026-02-18T14:30:00+05:30"
    """
    if dt.tzinfo is None:
        # Assume naive is UTC
        dt = dt.replace(tzinfo=timezone.utc)
    
    ist_dt = dt.astimezone(IST)
    return ist_dt.isoformat()


def mongodb_to_ist(dt: Union[datetime, None]) -> Union[datetime, None]:
    """
    Convert MongoDB datetime (stored as UTC) to IST.
    
    MongoDB stores all dates as UTC. This function converts them to IST.
    Use this when reading dates from MongoDB.
    
    Args:
        dt: Datetime from MongoDB (UTC, usually timezone-naive)
    
    Returns:
        datetime: IST datetime (timezone-aware) or None
    
    Example:
        >>> mongo_date = datetime(2026, 2, 18, 9, 0, 0)  # Naive UTC from MongoDB
        >>> mongodb_to_ist(mongo_date)
        datetime(2026, 2, 18, 14, 30, 0, tzinfo=IST)
    """
    if dt is None:
        return None
    
    # MongoDB returns naive UTC datetimes
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    
    return dt.astimezone(IST)


def ist_to_mongodb(dt: datetime) -> datetime:
    """
    Convert IST datetime to UTC for MongoDB storage.
    
    MongoDB stores all dates as UTC. This function converts IST to UTC.
    Use this before storing dates in MongoDB.
    
    Args:
        dt: IST datetime (aware or naive)
    
    Returns:
        datetime: UTC datetime (timezone-naive for MongoDB)
    
    Example:
        >>> ist_dt = datetime(2026, 2, 18, 14, 30, 0, tzinfo=IST)
        >>> ist_to_mongodb(ist_dt)
        datetime(2026, 2, 18, 9, 0, 0)  # Naive UTC for MongoDB
    """
    if dt.tzinfo is None:
        # Assume naive is IST
        dt = dt.replace(tzinfo=IST)
    
    # Convert to UTC and make naive (MongoDB stores naive UTC)
    utc_dt = dt.astimezone(timezone.utc)
    return utc_dt.replace(tzinfo=None)


def get_day_start_ist(date_str: Optional[str] = None) -> datetime:
    """
    Get midnight (00:00:00) for given date in IST.
    
    Args:
        date_str: Date string (YYYY-MM-DD), default: today
    
    Returns:
        datetime: Midnight IST for that date (timezone-aware)
    
    Example:
        >>> get_day_start_ist("2026-02-18")
        datetime(2026, 2, 18, 0, 0, 0, tzinfo=IST)
    """
    if date_str is None:
        date_str = get_ist_date_string()
    
    year, month, day = map(int, date_str.split('-'))
    return datetime(year, month, day, 0, 0, 0, tzinfo=IST)


def get_day_end_ist(date_str: Optional[str] = None) -> datetime:
    """
    Get end of day (23:59:59.999999) for given date in IST.
    
    Args:
        date_str: Date string (YYYY-MM-DD), default: today
    
    Returns:
        datetime: End of day IST for that date (timezone-aware)
    
    Example:
        >>> get_day_end_ist("2026-02-18")
        datetime(2026, 2, 18, 23, 59, 59, 999999, tzinfo=IST)
    """
    if date_str is None:
        date_str = get_ist_date_string()
    
    year, month, day = map(int, date_str.split('-'))
    return datetime(year, month, day, 23, 59, 59, 999999, tzinfo=IST)


def is_same_day_ist(dt1: datetime, dt2: datetime) -> bool:
    """
    Check if two datetimes are on the same IST day.
    
    Args:
        dt1: First datetime (any timezone)
        dt2: Second datetime (any timezone)
    
    Returns:
        bool: True if same IST day
    
    Example:
        >>> dt1 = datetime(2026, 2, 18, 23, 30, 0, tzinfo=IST)
        >>> dt2 = datetime(2026, 2, 19, 0, 30, 0, tzinfo=IST)
        >>> is_same_day_ist(dt1, dt2)
        False
    """
    date1 = get_ist_date_string(dt1)
    date2 = get_ist_date_string(dt2)
    return date1 == date2


def get_ist_date_range_for_query(date_str: str) -> tuple:
    """
    Get UTC datetime range for querying MongoDB by IST date.
    
    MongoDB stores dates in UTC, so to query by IST date,
    we need to convert IST date boundaries to UTC.
    
    Args:
        date_str: IST date string (YYYY-MM-DD)
    
    Returns:
        tuple: (start_utc_naive, end_utc_naive) for MongoDB queries
    
    Example:
        >>> get_ist_date_range_for_query("2026-02-18")
        (datetime(2026, 2, 17, 18, 30, 0), datetime(2026, 2, 18, 18, 29, 59, 999999))
    """
    # Get IST day boundaries
    start_ist = get_day_start_ist(date_str)
    end_ist = get_day_end_ist(date_str)
    
    # Convert to UTC naive for MongoDB
    start_utc = ist_to_mongodb(start_ist)
    end_utc = ist_to_mongodb(end_ist)
    
    return (start_utc, end_utc)