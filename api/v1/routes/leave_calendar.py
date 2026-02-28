"""Leave Calendar Routes - Provides calendar views with leaves and holidays."""

from fastapi import APIRouter, Depends, HTTPException, status, Query
from typing import List, Optional
from datetime import date, datetime, timedelta
import logging

from api.v1.deps import get_current_user, get_database
from services.leave_calendar_service import LeaveCalendarService
from bson import ObjectId

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/leave-calendar", tags=["Leave Calendar"])


# ============= HELPER FUNCTIONS =============

def _validate_date_range(start_date: date, end_date: date, max_days: int = 365) -> None:
    """Validate date range parameters."""
    if end_date < start_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="End date must be after start date"
        )
    
    if (end_date - start_date).days > max_days:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Date range cannot exceed {max_days} days"
        )


def _validate_team_lead_or_ceo(current_user: dict) -> None:
    """Validate user is team lead or CEO."""
    if current_user["role"] not in ["super_admin", "team_lead"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only Team Leads and CEO can access this resource"
        )


def _separate_events_by_type(events: List[dict]) -> tuple:
    """Separate events into leaves and holidays."""
    leaves = [e for e in events if e["type"] == "leave"]
    holidays = [e for e in events if e["type"] == "holiday"]
    return leaves, holidays


# ============= CALENDAR VIEWS =============

@router.get(
    "/events",
    summary="Get Calendar Events",
    description="Get leaves and holidays for calendar view (role-based access)"
)
async def get_calendar_events(
    start_date: date = Query(..., description="Start date for calendar range"),
    end_date: date = Query(..., description="End date for calendar range"),
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    **Get calendar events (leaves + holidays) for date range**
    
    **Access Control:**
    - **CEO:** Sees all employees' and team leads' approved leaves
    - **Team Lead:** Sees their team members' approved leaves
    - **Employee:** Sees their team members' approved leaves
    
    **Query Parameters:**
    - start_date: Start of date range (YYYY-MM-DD)
    - end_date: End of date range (YYYY-MM-DD)
    
    **Response:**
    ```json
    {
        "events": [
            {
                "id": "string",
                "type": "leave",
                "leave_type": "vacation",
                "user_id": "string",
                "user_name": "John Doe",
                "user_email": "john@example.com",
                "start_date": "2024-01-15",
                "end_date": "2024-01-19",
                "total_days": 5,
                "reason": "Family vacation",
                "color": "#3b82f6"
            },
            {
                "id": "string",
                "type": "holiday",
                "name": "Republic Day",
                "date": "2024-01-26",
                "is_optional": false,
                "description": "National holiday",
                "country": "India",
                "color": "#10b981"
            }
        ],
        "total_events": 15,
        "total_leaves": 12,
        "total_holidays": 3
    }
    ```
    
    **Error Responses:**
    - 400: Invalid date range
    - 401: Unauthorized
    - 500: Failed to fetch events
    """
    try:
        # Validate date range
        _validate_date_range(start_date, end_date, max_days=365)
        
        calendar_service = LeaveCalendarService(db)
        
        events = await calendar_service.get_calendar_events(
            start_date=start_date,
            end_date=end_date,
            user_id=str(current_user["_id"]),
            user_role=current_user["role"]
        )
        
        # Separate leaves and holidays
        leaves, holidays = _separate_events_by_type(events)
        
        logger.info(
            f"[LEAVE_CALENDAR] Retrieved {len(events)} events for user {current_user['_id']} "
            f"({len(leaves)} leaves, {len(holidays)} holidays)"
        )
        
        return {
            "events": events,
            "total_events": len(events),
            "total_leaves": len(leaves),
            "total_holidays": len(holidays)
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[LEAVE_CALENDAR] Error fetching events: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve calendar events. Please try again later."
        )


@router.get(
    "/month",
    summary="Get Monthly Calendar",
    description="Get calendar events for a specific month"
)
async def get_monthly_calendar(
    year: int = Query(..., description="Year"),
    month: int = Query(..., ge=1, le=12, description="Month (1-12)"),
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    **Get calendar events for a specific month**
    
    Convenience endpoint that automatically calculates start/end dates for a month
    
    **Query Parameters:**
    - year: Year (e.g., 2024)
    - month: Month (1-12)
    
    **Response:** Same as /events endpoint
    
    **Error Responses:**
    - 400: Invalid year or month
    - 401: Unauthorized
    - 500: Failed to fetch events
    """
    try:
        # Calculate first and last day of month
        first_day = date(year, month, 1)
        
        if month == 12:
            last_day = date(year + 1, 1, 1) - timedelta(days=1)
        else:
            last_day = date(year, month + 1, 1) - timedelta(days=1)
        
        calendar_service = LeaveCalendarService(db)
        
        events = await calendar_service.get_calendar_events(
            start_date=first_day,
            end_date=last_day,
            user_id=str(current_user["_id"]),
            user_role=current_user["role"]
        )
        
        leaves, holidays = _separate_events_by_type(events)
        
        logger.info(f"[LEAVE_CALENDAR] Retrieved monthly calendar for {year}-{month:02d}")
        
        return {
            "year": year,
            "month": month,
            "month_name": first_day.strftime("%B"),
            "start_date": first_day,
            "end_date": last_day,
            "events": events,
            "total_events": len(events),
            "total_leaves": len(leaves),
            "total_holidays": len(holidays)
        }
        
    except Exception as e:
        logger.error(f"[LEAVE_CALENDAR] Error fetching monthly calendar: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve monthly calendar. Please try again later."
        )


@router.get(
    "/upcoming",
    summary="Get Upcoming Leaves",
    description="Get upcoming approved leaves (next 30 days)"
)
async def get_upcoming_leaves(
    days: int = Query(30, ge=1, le=90, description="Number of days to look ahead"),
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    **Get upcoming approved leaves**
    
    Useful for dashboard widgets showing who will be on leave soon
    
    **Query Parameters:**
    - days: Number of days to look ahead (1-90, default: 30)
    
    **Response:**
    ```json
    {
        "upcoming_leaves": [
            {
                "id": "string",
                "user_name": "John Doe",
                "leave_type": "vacation",
                "start_date": "2024-01-15",
                "end_date": "2024-01-19",
                "total_days": 5,
                "days_until_leave": 10
            }
        ],
        "total": 5
    }
    ```
    
    **Error Responses:**
    - 400: Invalid days parameter
    - 401: Unauthorized
    - 500: Failed to fetch leaves
    """
    try:
        today = date.today()
        end_date = today + timedelta(days=days)
        
        calendar_service = LeaveCalendarService(db)
        
        events = await calendar_service.get_calendar_events(
            start_date=today,
            end_date=end_date,
            user_id=str(current_user["_id"]),
            user_role=current_user["role"]
        )
        
        # Filter only leaves, not holidays
        leaves = [e for e in events if e["type"] == "leave"]
        
        # Calculate days until each leave
        for leave in leaves:
            leave_start = leave["start_date"]
            if isinstance(leave_start, str):
                leave_start = datetime.strptime(leave_start, "%Y-%m-%d").date()
            
            days_until = (leave_start - today).days
            leave["days_until_leave"] = days_until
        
        # Sort by start date
        leaves.sort(key=lambda x: x["start_date"])
        
        logger.info(f"[LEAVE_CALENDAR] Retrieved {len(leaves)} upcoming leaves")
        
        return {
            "upcoming_leaves": leaves,
            "total": len(leaves),
            "date_range": {
                "start": today,
                "end": end_date
            }
        }
        
    except Exception as e:
        logger.error(f"[LEAVE_CALENDAR] Error fetching upcoming leaves: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve upcoming leaves. Please try again later."
        )


@router.get(
    "/team-availability",
    summary="Check Team Availability",
    description="Check how many team members are available on a specific date"
)
async def check_team_availability(
    check_date: date = Query(..., description="Date to check availability"),
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    **Check team availability for a specific date**
    
    Useful for planning and capacity management
    
    **Query Parameters:**
    - check_date: Date to check (YYYY-MM-DD)
    
    **Response:**
    ```json
    {
        "date": "2024-01-15",
        "total_team_members": 10,
        "available": 7,
        "on_leave": 3,
        "availability_percentage": 70,
        "members_on_leave": [
            {
                "user_name": "John Doe",
                "leave_type": "vacation",
                "start_date": "2024-01-15",
                "end_date": "2024-01-19"
            }
        ]
    }
    ```
    
    **Error Responses:**
    - 401: Unauthorized
    - 403: Not enough permissions
    - 500: Failed to check availability
    """
    try:
        # Validate permissions
        _validate_team_lead_or_ceo(current_user)
        
        calendar_service = LeaveCalendarService(db)
        
        # Get events for this specific date
        events = await calendar_service.get_calendar_events(
            start_date=check_date,
            end_date=check_date,
            user_id=str(current_user["_id"]),
            user_role=current_user["role"]
        )
        
        # Filter only leaves
        leaves_on_date = [e for e in events if e["type"] == "leave"]
        
        # ✅ USE SERVICE METHOD INSTEAD OF DUPLICATING LOGIC
        total_members = await calendar_service.get_total_team_members(
            user_id=str(current_user["_id"]),
            user_role=current_user["role"]
        )
        
        on_leave_count = len(leaves_on_date)
        available_count = total_members - on_leave_count
        availability_percentage = (available_count / total_members * 100) if total_members > 0 else 0
        
        logger.info(
            f"[LEAVE_CALENDAR] Team availability for {check_date}: "
            f"{available_count}/{total_members} available"
        )
        
        return {
            "date": check_date,
            "total_team_members": total_members,
            "available": available_count,
            "on_leave": on_leave_count,
            "availability_percentage": round(availability_percentage, 2),
            "members_on_leave": [
                {
                    "user_name": leave["user_name"],
                    "leave_type": leave["leave_type"],
                    "start_date": leave["start_date"],
                    "end_date": leave["end_date"]
                }
                for leave in leaves_on_date
            ]
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[LEAVE_CALENDAR] Error checking availability: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to check team availability. Please try again later."
        )


@router.get(
    "/statistics",
    summary="Get Calendar Statistics",
    description="Get leave and holiday statistics for a date range"
)
async def get_calendar_statistics(
    start_date: date = Query(..., description="Start date"),
    end_date: date = Query(..., description="End date"),
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    **Get calendar statistics using MongoDB aggregation**
    
    Optimized to use database-level aggregation instead of Python processing
    
    **Query Parameters:**
    - start_date: Start of date range
    - end_date: End of date range
    
    **Response:**
    ```json
    {
        "date_range": {
            "start": "2024-01-01",
            "end": "2024-12-31"
        },
        "total_leaves": 45,
        "total_holidays": 12,
        "leave_types": {
            "vacation": 25,
            "sick": 10,
            "personal": 8,
            "emergency": 2
        },
        "holiday_types": {
            "public": 9,
            "optional": 3
        },
        "busiest_month": "December",
        "most_common_leave_type": "vacation"
    }
    ```
    
    **Error Responses:**
    - 400: Invalid date range
    - 401: Unauthorized
    - 500: Failed to get statistics
    """
    try:
        # Validate date range
        _validate_date_range(start_date, end_date)
        
        # Convert dates to datetime for MongoDB queries
        start_datetime = datetime.combine(start_date, datetime.min.time())
        end_datetime = datetime.combine(end_date, datetime.max.time())
        
        calendar_service = LeaveCalendarService(db)
        
        # ✅ USE SERVICE METHOD FOR BASE QUERY
        base_leave_query = await calendar_service.build_leave_query(
            start_datetime=start_datetime,
            end_datetime=end_datetime,
            user_id=str(current_user["_id"]),
            user_role=current_user["role"]
        )
        
        # === AGGREGATION PIPELINE FOR LEAVE STATISTICS ===
        
        # 1. Count total leaves
        total_leaves = await db.leave_requests.count_documents(base_leave_query)
        
        # 2. Group by leave type
        leave_type_pipeline = [
            {"$match": base_leave_query},
            {
                "$group": {
                    "_id": "$leave_type",
                    "count": {"$sum": 1}
                }
            }
        ]
        
        leave_type_cursor = db.leave_requests.aggregate(leave_type_pipeline)
        leave_type_results = await leave_type_cursor.to_list(length=None)
        leave_types = {item["_id"]: item["count"] for item in leave_type_results}
        
        # 3. Find busiest month
        busiest_month_pipeline = [
            {"$match": base_leave_query},
            {
                "$project": {
                    "month": {"$month": "$start_date"},
                    "year": {"$year": "$start_date"}
                }
            },
            {
                "$group": {
                    "_id": "$month",
                    "count": {"$sum": 1}
                }
            },
            {"$sort": {"count": -1}},
            {"$limit": 1}
        ]
        
        busiest_month_cursor = db.leave_requests.aggregate(busiest_month_pipeline)
        busiest_month_results = await busiest_month_cursor.to_list(length=None)
        
        busiest_month = "None"
        if busiest_month_results:
            month_num = busiest_month_results[0]["_id"]
            busiest_month = datetime(2000, month_num, 1).strftime("%B")
        
        # 4. Most common leave type
        most_common_leave_type = max(leave_types, key=leave_types.get) if leave_types else "None"
        
        # === HOLIDAY STATISTICS ===
        
        holiday_query = {
            "date": {"$gte": start_datetime, "$lte": end_datetime},
            "is_active": True
        }
        
        # 1. Total holidays
        total_holidays = await db.public_holidays.count_documents(holiday_query)
        
        # 2. Count by optional flag
        holiday_type_pipeline = [
            {"$match": holiday_query},
            {
                "$group": {
                    "_id": "$is_optional",
                    "count": {"$sum": 1}
                }
            }
        ]
        
        holiday_type_cursor = db.public_holidays.aggregate(holiday_type_pipeline)
        holiday_type_results = await holiday_type_cursor.to_list(length=None)
        
        public_holidays = 0
        optional_holidays = 0
        
        for item in holiday_type_results:
            if item["_id"]:  # is_optional = True
                optional_holidays = item["count"]
            else:  # is_optional = False
                public_holidays = item["count"]
        
        logger.info(
            f"[LEAVE_CALENDAR] Statistics: {total_leaves} leaves, {total_holidays} holidays"
        )
        
        return {
            "date_range": {
                "start": start_date,
                "end": end_date
            },
            "total_leaves": total_leaves,
            "total_holidays": total_holidays,
            "leave_types": leave_types,
            "holiday_types": {
                "public": public_holidays,
                "optional": optional_holidays
            },
            "busiest_month": busiest_month,
            "most_common_leave_type": most_common_leave_type
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[LEAVE_CALENDAR] Error fetching statistics: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve calendar statistics. Please try again later."
        )