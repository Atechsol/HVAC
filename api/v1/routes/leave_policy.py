"""Leave Policy Management Routes (CEO Only)."""

from fastapi import APIRouter, Depends, HTTPException, status, Query
from typing import List, Optional
from bson import ObjectId
from datetime import datetime, date
import logging

from api.v1.deps import get_current_super_admin, get_database
from schemas.public_holiday import (
    PublicHolidayCreate, PublicHolidayUpdate, PublicHolidayBulkImport,
    PublicHolidayResponse, PublicHolidayList
)
from schemas.leave_policy import (
    LeavePolicyCreate, LeavePolicyUpdate, LeavePolicyResponse,
    LeaveBalanceUpdate
)
from schemas.leave_request import LeaveBalanceResponse
from services.holiday_service import HolidayService
from services.leave_balance_service import LeaveBalanceService
from services.leave_policy_service import LeavePolicyService
from utils.timezone import now_ist

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ceo/leave-policy", tags=["CEO - Leave Policy"])


# ============= HELPER FUNCTIONS =============

async def _create_audit_log(
    db, 
    action_type: str, 
    user_id: str, 
    user_role: str, 
    details: dict
) -> None:
    """Create audit log entry."""
    try:
        await db.audit_logs.insert_one({
            "action_type": action_type,
            "performed_by": user_id,
            "user_role": user_role,
            "details": details,
            "timestamp": now_ist()
        })
    except Exception as e:
        logger.error(f"Failed to create audit log: {e}")


def _build_holiday_response(holiday: dict) -> PublicHolidayResponse:
    """Build PublicHolidayResponse from database document."""
    return PublicHolidayResponse(
        id=str(holiday["_id"]),
        name=holiday["name"],
        date=holiday["date"] if isinstance(holiday["date"], date) else holiday["date"].date(),
        country=holiday.get("country"),
        is_optional=holiday["is_optional"],
        description=holiday.get("description"),
        is_active=holiday["is_active"],
        imported=holiday["imported"],
        created_by=holiday.get("created_by"),
        created_at=holiday["created_at"],
        updated_at=holiday.get("updated_at")
    )


def _build_policy_response(policy: dict) -> LeavePolicyResponse:
    """Build LeavePolicyResponse from database document."""
    return LeavePolicyResponse(
        id=str(policy["_id"]),
        year=policy["year"],
        probation_enabled=policy["probation_enabled"],
        probation_period_days=policy["probation_period_days"],
        carry_forward_enabled=policy["carry_forward_enabled"],
        carry_forward_expiry_month=policy["carry_forward_expiry_month"],
        carry_forward_expiry_day=policy["carry_forward_expiry_day"],
        advance_notice_days=policy["advance_notice_days"],
        max_consecutive_days=policy.get("max_consecutive_days"),
        weekend_days=policy["weekend_days"],
        exclude_weekends=policy["exclude_weekends"],
        exclude_public_holidays=policy["exclude_public_holidays"],
        role_allocations=policy["role_allocations"],
        is_active=policy["is_active"],
        updated_by=policy.get("updated_by"),
        created_at=policy["created_at"],
        updated_at=policy.get("updated_at")
    )


async def _verify_user_exists(db, user_id: str) -> dict:
    """Verify user exists and return user document."""
    try:
        user = await db.users.find_one({"_id": ObjectId(user_id)})
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid user ID"
        )
    
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found"
        )
    
    return user


# ============= PUBLIC HOLIDAY MANAGEMENT =============

@router.post(
    "/holidays",
    response_model=PublicHolidayResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create Public Holiday",
    description="Manually add a public holiday to the system"
)
async def create_holiday(
    holiday_data: PublicHolidayCreate,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Create a public holiday manually**
    
    **Request Body:**
    ```json
    {
        "name": "Republic Day",
        "date": "2024-01-26",
        "country": "India",
        "is_optional": false,
        "description": "National holiday celebrating the Constitution"
    }
    ```
    
    **Response:** PublicHolidayResponse object
    
    **Error Responses:**
    - 400: Invalid data or past date
    - 401: Unauthorized
    - 403: Not a CEO
    - 500: Internal server error
    """
    try:
        holiday_service = HolidayService(db)
        
        # Check if holiday already exists
        existing = await db.public_holidays.find_one({
            "date": holiday_data.date,
            "name": holiday_data.name
        })
        
        if existing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Holiday '{holiday_data.name}' already exists on {holiday_data.date}"
            )
        
        holiday = await holiday_service.create_holiday(
            holiday_data.dict(),
            str(current_user["_id"])
        )
        
        await _create_audit_log(
            db,
            "holiday_created",
            str(current_user["_id"]),
            current_user["role"],
            {
                "holiday_id": str(holiday["_id"]),
                "name": holiday["name"],
                "date": str(holiday["date"])
            }
        )
        
        logger.info(f"[LEAVE_POLICY] Created holiday: {holiday['name']}")
        return _build_holiday_response(holiday)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[LEAVE_POLICY] Error creating holiday: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create holiday. Please try again later."
        )


@router.post(
    "/holidays/import",
    summary="Import Holidays from Country",
    description="Bulk import public holidays from a country's calendar"
)
async def import_holidays(
    import_data: PublicHolidayBulkImport,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Import public holidays from country calendar**
    
    **Supported Countries:**
    - India
    - United States
    - United Kingdom
    - Canada
    - Australia
    - Germany
    - France
    - Japan
    - Singapore
    - UAE
    
    **Request Body:**
    ```json
    {
        "country": "India",
        "year": 2024
    }
    ```
    
    **Response:**
    ```json
    {
        "message": "Successfully imported 15 holidays",
        "country": "India",
        "year": 2024,
        "imported_count": 15
    }
    ```
    
    **Error Responses:**
    - 400: Invalid country or year
    - 401: Unauthorized
    - 403: Not a CEO
    - 500: Import failed
    """
    try:
        holiday_service = HolidayService(db)
        
        imported_count = await holiday_service.import_holidays_from_country(
            country=import_data.country,
            year=import_data.year,
            admin_id=str(current_user["_id"])
        )
        
        await _create_audit_log(
            db,
            "holidays_imported",
            str(current_user["_id"]),
            current_user["role"],
            {
                "country": import_data.country,
                "year": import_data.year,
                "imported_count": imported_count
            }
        )
        
        logger.info(
            f"[LEAVE_POLICY] Imported {imported_count} holidays for {import_data.country} {import_data.year}"
        )
        
        return {
            "message": f"Successfully imported {imported_count} holidays",
            "country": import_data.country,
            "year": import_data.year,
            "imported_count": imported_count
        }
        
    except Exception as e:
        logger.error(f"[LEAVE_POLICY] Error importing holidays: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to import holidays: {str(e)}"
        )


@router.get(
    "/holidays",
    response_model=PublicHolidayList,
    summary="Get Holidays by Year",
    description="Retrieve all public holidays for a specific year"
)
async def get_holidays(
    year: int = Query(..., description="Year to fetch holidays"),
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Get all holidays for a specific year**
    
    **Query Parameters:**
    - year: Year to fetch holidays (required)
    
    **Response:** List of holidays grouped by month
    
    **Error Responses:**
    - 401: Unauthorized
    - 403: Not a CEO
    - 500: Failed to fetch holidays
    """
    try:
        holiday_service = HolidayService(db)
        holidays = await holiday_service.get_holidays_by_year(year)
        
        logger.info(f"[LEAVE_POLICY] Retrieved {len(holidays)} holidays for year {year}")
        
        return PublicHolidayList(
            total=len(holidays),
            year=year,
            holidays=[_build_holiday_response(h) for h in holidays]
        )
        
    except Exception as e:
        logger.error(f"[LEAVE_POLICY] Error fetching holidays: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve holidays. Please try again later."
        )


@router.put(
    "/holidays/{holiday_id}",
    response_model=PublicHolidayResponse,
    summary="Update Holiday",
    description="Update holiday details"
)
async def update_holiday(
    holiday_id: str,
    update_data: PublicHolidayUpdate,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Update holiday details**
    
    **Path Parameters:**
    - holiday_id: ID of the holiday to update
    
    **Request Body:** Only include fields to update
    ```json
    {
        "name": "Updated Name",
        "is_optional": true,
        "description": "Updated description"
    }
    ```
    
    **Response:** Updated holiday object
    
    **Error Responses:**
    - 400: Invalid holiday ID
    - 404: Holiday not found
    - 401: Unauthorized
    - 403: Not a CEO
    - 500: Update failed
    """
    try:
        # Verify holiday exists
        try:
            holiday = await db.public_holidays.find_one({"_id": ObjectId(holiday_id)})
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid holiday ID"
            )
        
        if not holiday:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Holiday not found"
            )
        
        holiday_service = HolidayService(db)
        update_dict = update_data.dict(exclude_unset=True)
        
        success = await holiday_service.update_holiday(holiday_id, update_dict)
        if not success:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to update holiday"
            )
        
        await _create_audit_log(
            db,
            "holiday_updated",
            str(current_user["_id"]),
            current_user["role"],
            {
                "holiday_id": holiday_id,
                "updated_fields": list(update_dict.keys())
            }
        )
        
        # Get updated holiday
        updated = await db.public_holidays.find_one({"_id": ObjectId(holiday_id)})
        
        logger.info(f"[LEAVE_POLICY] Updated holiday {holiday_id}")
        return _build_holiday_response(updated)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[LEAVE_POLICY] Error updating holiday: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update holiday. Please try again later."
        )


@router.delete(
    "/holidays/{holiday_id}",
    summary="Delete Holiday",
    description="Delete a public holiday"
)
async def delete_holiday(
    holiday_id: str,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Delete a holiday**
    
    **Path Parameters:**
    - holiday_id: ID of the holiday to delete
    
    **Response:**
    ```json
    {
        "message": "Holiday deleted successfully"
    }
    ```
    
    **Error Responses:**
    - 400: Invalid holiday ID
    - 404: Holiday not found
    - 401: Unauthorized
    - 403: Not a CEO
    - 500: Deletion failed
    """
    try:
        holiday_service = HolidayService(db)
        success = await holiday_service.delete_holiday(holiday_id)
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Holiday not found"
            )
        
        await _create_audit_log(
            db,
            "holiday_deleted",
            str(current_user["_id"]),
            current_user["role"],
            {"holiday_id": holiday_id}
        )
        
        logger.info(f"[LEAVE_POLICY] Deleted holiday {holiday_id}")
        return {"message": "Holiday deleted successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[LEAVE_POLICY] Error deleting holiday: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete holiday. Please try again later."
        )


# ============= LEAVE BALANCE MANAGEMENT =============

@router.get(
    "/balances/all",
    summary="Get All Employee Leave Balances",
    description="Retrieve leave balances for all employees"
)
async def get_all_employee_leave_balances(
    year: Optional[int] = None,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Get leave balances for all employees**
    
    **Query Parameters:**
    - year: Optional year filter (default: current year)
    
    **Response:**
    ```json
    [
        {
            "employee_id": "string",
            "employee_name": "John Doe",
            "employee_role": "employee",
            "year": 2024,
            "vacation_total": 20,
            "vacation_used": 5,
            "vacation_remaining": 15,
            "sick_total": 10,
            "sick_used": 2,
            "sick_remaining": 8,
            "personal_total": 5,
            "personal_used": 0,
            "personal_remaining": 5,
            "emergency_used": 0
        }
    ]
    ```
    
    **Error Responses:**
    - 401: Unauthorized
    - 403: Not a CEO
    - 500: Failed to fetch balances
    """
    try:
        if not year:
            year = now_ist().year
        
        balance_service = LeaveBalanceService(db)
        balances = await balance_service.get_all_balances(year)
        
        logger.info(f"[LEAVE_POLICY] Retrieved {len(balances)} balances for year {year}")
        return balances
        
    except Exception as e:
        logger.error(f"[LEAVE_POLICY] Error fetching balances: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve leave balances. Please try again later."
        )


@router.get(
    "/balances/{user_id}",
    response_model=LeaveBalanceResponse,
    summary="Get Employee Leave Balance",
    description="Get leave balance for a specific employee"
)
async def get_employee_leave_balance(
    user_id: str,
    year: Optional[int] = None,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Get leave balance for specific employee**
    
    **Path Parameters:**
    - user_id: ID of the employee
    
    **Query Parameters:**
    - year: Optional year filter (default: current year)
    
    **Response:** LeaveBalanceResponse object
    
    **Error Responses:**
    - 400: Invalid user ID
    - 404: Balance not found
    - 401: Unauthorized
    - 403: Not a CEO
    - 500: Failed to fetch balance
    """
    try:
        if not year:
            year = now_ist().year
        
        user = await _verify_user_exists(db, user_id)
        
        balance_service = LeaveBalanceService(db)
        balance = await balance_service.get_or_create_balance(
            user_id, 
            year,
            user.get("role", "employee")
        )
        
        logger.info(f"[LEAVE_POLICY] Retrieved balance for user {user_id}")
        
        return LeaveBalanceResponse(
            user_id=balance["user_id"],
            year=balance["year"],
            vacation_total=balance["vacation_total"],
            vacation_used=balance["vacation_used"],
            vacation_remaining=balance["vacation_remaining"],
            sick_total=balance["sick_total"],
            sick_used=balance["sick_used"],
            sick_remaining=balance["sick_remaining"],
            personal_total=balance["personal_total"],
            personal_used=balance["personal_used"],
            personal_remaining=balance["personal_remaining"],
            emergency_used=balance["emergency_used"],
            created_at=balance["created_at"],
            updated_at=balance.get("updated_at")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[LEAVE_POLICY] Error fetching balance: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve leave balance. Please try again later."
        )


@router.patch(
    "/balances/{user_id}",
    response_model=LeaveBalanceResponse,
    summary="Update Employee Leave Balance",
    description="Update leave balance allocations for an employee (CEO only)"
)
async def update_employee_leave_balance(
    user_id: str,
    balance_data: LeaveBalanceUpdate,
    year: Optional[int] = None,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Update leave balance allocations (CEO admin action)**
    
    **Path Parameters:**
    - user_id: ID of the employee
    
    **Query Parameters:**
    - year: Optional year (default: current year)
    
    **Request Body:** Only include fields to update
    ```json
    {
        "vacation_total": 25,
        "sick_total": 12,
        "personal_total": 7
    }
    ```
    
    **Response:** Updated leave balance
    
    **Note:** Remaining days are automatically recalculated
    
    **Error Responses:**
    - 400: Invalid data or user ID
    - 404: Balance not found
    - 401: Unauthorized
    - 403: Not a CEO
    - 500: Update failed
    """
    try:
        if not year:
            year = now_ist().year
        
        user = await _verify_user_exists(db, user_id)
        
        balance_service = LeaveBalanceService(db)
        update_dict = balance_data.dict(exclude_unset=True)
        
        success = await balance_service.update_balance(user_id, year, update_dict)
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Leave balance not found for this user and year"
            )
        
        await _create_audit_log(
            db,
            "leave_balance_updated",
            str(current_user["_id"]),
            current_user["role"],
            {
                "user_id": user_id,
                "year": year,
                "updated_fields": list(update_dict.keys())
            }
        )
        
        # Get updated balance
        updated_balance = await db.leave_balances.find_one({
            "user_id": user_id,
            "year": year
        })
        
        logger.info(f"[LEAVE_POLICY] Updated balance for user {user_id}")
        
        return LeaveBalanceResponse(
            user_id=updated_balance["user_id"],
            year=updated_balance["year"],
            vacation_total=updated_balance["vacation_total"],
            vacation_used=updated_balance["vacation_used"],
            vacation_remaining=updated_balance["vacation_remaining"],
            sick_total=updated_balance["sick_total"],
            sick_used=updated_balance["sick_used"],
            sick_remaining=updated_balance["sick_remaining"],
            personal_total=updated_balance["personal_total"],
            personal_used=updated_balance["personal_used"],
            personal_remaining=updated_balance["personal_remaining"],
            emergency_used=updated_balance["emergency_used"],
            created_at=updated_balance["created_at"],
            updated_at=updated_balance.get("updated_at")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[LEAVE_POLICY] Error updating balance: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update leave balance. Please try again later."
        )


# ============= LEAVE POLICY SETTINGS =============

@router.post(
    "/policies",
    response_model=LeavePolicyResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create/Update Leave Policy",
    description="Create or update leave policy for a year"
)
async def create_or_update_policy(
    policy_data: LeavePolicyCreate,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Create or update leave policy for a year**
    
    **Request Body:**
    ```json
    {
        "year": 2024,
        "probation_enabled": true,
        "probation_period_days": 90,
        "carry_forward_enabled": true,
        "carry_forward_expiry_month": 3,
        "carry_forward_expiry_day": 31,
        "advance_notice_days": 7,
        "max_consecutive_days": 15,
        "weekend_days": ["Saturday", "Sunday"],
        "exclude_weekends": true,
        "exclude_public_holidays": true,
        "role_allocations": [
            {
                "role": "employee",
                "vacation_days": 20,
                "sick_days": 10,
                "personal_days": 5
            },
            {
                "role": "team_lead",
                "vacation_days": 15,
                "sick_days": 10,
                "personal_days": 5
            }
        ]
    }
    ```
    
    **Response:** Leave policy object
    
    **Error Responses:**
    - 400: Invalid policy data
    - 401: Unauthorized
    - 403: Not a CEO
    - 500: Creation/update failed
    """
    try:
        # ✅ USE SERVICE LAYER
        policy_service = LeavePolicyService(db)
        
        policy, action = await policy_service.create_or_update_policy(
            policy_data.dict(),
            str(current_user["_id"])
        )
        
        await _create_audit_log(
            db,
            f"leave_policy_{action}",
            str(current_user["_id"]),
            current_user["role"],
            {
                "policy_id": str(policy["_id"]),
                "year": policy_data.year
            }
        )
        
        logger.info(f"[LEAVE_POLICY] Policy {action} for year {policy_data.year}")
        return _build_policy_response(policy)
        
    except Exception as e:
        logger.error(f"[LEAVE_POLICY] Error creating/updating policy: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save leave policy. Please try again later."
        )


@router.get(
    "/policies/{year}",
    response_model=LeavePolicyResponse,
    summary="Get Leave Policy",
    description="Get leave policy for a specific year"
)
async def get_policy(
    year: int,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Get leave policy for a specific year**
    
    **Path Parameters:**
    - year: Year to fetch policy
    
    **Response:** Leave policy object
    
    **Error Responses:**
    - 404: No policy found for year
    - 401: Unauthorized
    - 403: Not a CEO
    - 500: Failed to fetch policy
    """
    try:
        # ✅ USE SERVICE LAYER
        policy_service = LeavePolicyService(db)
        policy = await policy_service.get_policy_by_year(year)
        
        if not policy:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No policy found for year {year}"
            )
        
        logger.info(f"[LEAVE_POLICY] Retrieved policy for year {year}")
        return _build_policy_response(policy)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[LEAVE_POLICY] Error fetching policy: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve leave policy. Please try again later."
        )


@router.get(
    "/policies/current/active",
    response_model=LeavePolicyResponse,
    summary="Get Current Year Policy",
    description="Get leave policy for current year"
)
async def get_current_policy(
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Get current year's leave policy**
    
    **Response:** Leave policy object for current year
    
    **Error Responses:**
    - 404: No policy found for current year
    - 401: Unauthorized
    - 403: Not a CEO
    - 500: Failed to fetch policy
    """
    try:
        # ✅ USE SERVICE LAYER
        policy_service = LeavePolicyService(db)
        policy = await policy_service.get_current_year_policy()
        
        if not policy:
            current_year = now_ist().year
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No policy found for current year {current_year}"
            )
        
        logger.info("[LEAVE_POLICY] Retrieved current year policy")
        return _build_policy_response(policy)
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[LEAVE_POLICY] Error fetching current policy: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve current leave policy. Please try again later."
        )