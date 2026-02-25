"""
Leave Policy Management Routes (CEO Only)
Manages holidays, leave balances, and policy settings
"""

from fastapi import APIRouter, Depends, HTTPException, status, Query
from typing import List, Optional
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
from bson import ObjectId
from datetime import datetime, date
from utils.timezone import now_ist
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ceo/leave-policy", tags=["CEO - Leave Policy"])

# ==================== PUBLIC HOLIDAY MANAGEMENT ====================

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
        
        # Check if holiday already exists on this date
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
        
        # Create audit log
        await db.audit_logs.insert_one({
            "action_type": "holiday_created",
            "performed_by": str(current_user["_id"]),
            "user_role": current_user["role"],
            "details": {
                "holiday_id": str(holiday["_id"]),
                "name": holiday["name"],
                "date": str(holiday["date"])
            },
            "timestamp": now_ist()
        })
        
        return PublicHolidayResponse(
            id=str(holiday["_id"]),
            name=holiday["name"],
            date=holiday["date"],
            country=holiday.get("country"),
            is_optional=holiday["is_optional"],
            description=holiday.get("description"),
            is_active=holiday["is_active"],
            imported=holiday["imported"],
            created_by=holiday.get("created_by"),
            created_at=holiday["created_at"],
            updated_at=holiday.get("updated_at")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to create holiday: {str(e)}")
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
        
        # Create audit log
        await db.audit_logs.insert_one({
            "action_type": "holidays_imported",
            "performed_by": str(current_user["_id"]),
            "user_role": current_user["role"],
            "details": {
                "country": import_data.country,
                "year": import_data.year,
                "imported_count": imported_count
            },
            "timestamp": now_ist()
        })
        
        return {
            "message": f"Successfully imported {imported_count} holidays",
            "country": import_data.country,
            "year": import_data.year,
            "imported_count": imported_count
        }
        
    except Exception as e:
        logger.error(f"Failed to import holidays: {str(e)}")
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
        
        return PublicHolidayList(
            total=len(holidays),
            year=year,
            holidays=[
                PublicHolidayResponse(
                    id=str(h["_id"]),
                    name=h["name"],
                    date=h["date"] if isinstance(h["date"], date) else h["date"].date(),  # Ensure it's a date
                    country=h.get("country"),
                    is_optional=h["is_optional"],
                    description=h.get("description"),
                    is_active=h["is_active"],
                    imported=h["imported"],
                    created_by=h.get("created_by"),
                    created_at=h["created_at"],
                    updated_at=h.get("updated_at")
                )
                for h in holidays
            ]
        )
        
    except Exception as e:
        logger.error(f"Failed to get holidays: {str(e)}")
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
        except:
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
        
        # Create audit log
        await db.audit_logs.insert_one({
            "action_type": "holiday_updated",
            "performed_by": str(current_user["_id"]),
            "user_role": current_user["role"],
            "details": {
                "holiday_id": holiday_id,
                "updated_fields": list(update_dict.keys())
            },
            "timestamp": now_ist()
        })
        
        # Get updated holiday
        updated = await db.public_holidays.find_one({"_id": ObjectId(holiday_id)})
        
        return PublicHolidayResponse(
            id=str(updated["_id"]),
            name=updated["name"],
            date=updated["date"],
            country=updated.get("country"),
            is_optional=updated["is_optional"],
            description=updated.get("description"),
            is_active=updated["is_active"],
            imported=updated["imported"],
            created_by=updated.get("created_by"),
            created_at=updated["created_at"],
            updated_at=updated.get("updated_at")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to update holiday: {str(e)}")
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
        
        # Create audit log
        await db.audit_logs.insert_one({
            "action_type": "holiday_deleted",
            "performed_by": str(current_user["_id"]),
            "user_role": current_user["role"],
            "details": {
                "holiday_id": holiday_id
            },
            "timestamp": now_ist()
        })
        
        return {"message": "Holiday deleted successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to delete holiday: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete holiday. Please try again later."
        )


# ==================== LEAVE BALANCE MANAGEMENT ====================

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
        
        return balances
        
    except Exception as e:
        logger.error(f"Failed to get all balances: {str(e)}")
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
        
        # Verify user exists
        try:
            user = await db.users.find_one({"_id": ObjectId(user_id)})
        except:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid user ID"
            )
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        balance_service = LeaveBalanceService(db)
        balance = await balance_service.get_or_create_balance(
            user_id, 
            year,
            user.get("role", "employee")
        )
        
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
        logger.error(f"Failed to get employee balance: {str(e)}")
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
        
        # Verify user exists
        try:
            user = await db.users.find_one({"_id": ObjectId(user_id)})
        except:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid user ID"
            )
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        balance_service = LeaveBalanceService(db)
        update_dict = balance_data.dict(exclude_unset=True)
        
        success = await balance_service.update_balance(user_id, year, update_dict)
        
        if not success:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Leave balance not found for this user and year"
            )
        
        # Create audit log
        await db.audit_logs.insert_one({
            "action_type": "leave_balance_updated",
            "performed_by": str(current_user["_id"]),
            "user_role": current_user["role"],
            "details": {
                "user_id": user_id,
                "year": year,
                "updated_fields": list(update_dict.keys())
            },
            "timestamp": now_ist()
        })
        
        # Get updated balance
        updated_balance = await db.leave_balances.find_one({
            "user_id": user_id,
            "year": year
        })
        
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
        logger.error(f"Failed to update employee balance: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update leave balance. Please try again later."
        )


# ==================== LEAVE POLICY SETTINGS ====================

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
        # Check if policy exists for this year
        existing = await db.leave_policies.find_one({"year": policy_data.year})
        
        if existing:
            # Update existing
            update_dict = policy_data.dict()
            update_dict["updated_by"] = str(current_user["_id"])
            update_dict["updated_at"] = now_ist()
            
            await db.leave_policies.update_one(
                {"_id": existing["_id"]},
                {"$set": update_dict}
            )
            
            policy = await db.leave_policies.find_one({"_id": existing["_id"]})
            action = "updated"
        else:
            # Create new
            policy_doc = {
                **policy_data.dict(),
                "is_active": True,
                "updated_by": str(current_user["_id"]),
                "created_at": now_ist(),
                "updated_at": None
            }
            
            result = await db.leave_policies.insert_one(policy_doc)
            policy = await db.leave_policies.find_one({"_id": result.inserted_id})
            action = "created"
        
        # Create audit log
        await db.audit_logs.insert_one({
            "action_type": f"leave_policy_{action}",
            "performed_by": str(current_user["_id"]),
            "user_role": current_user["role"],
            "details": {
                "policy_id": str(policy["_id"]),
                "year": policy_data.year
            },
            "timestamp": now_ist()
        })
        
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
        
    except Exception as e:
        logger.error(f"Failed to create/update policy: {str(e)}")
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
        policy = await db.leave_policies.find_one({"year": year, "is_active": True})
        
        if not policy:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No policy found for year {year}"
            )
        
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
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get policy: {str(e)}")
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
        current_year = now_ist().year
        policy = await db.leave_policies.find_one({"year": current_year, "is_active": True})
        
        if not policy:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No policy found for current year {current_year}"
            )
        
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
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get current policy: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve current leave policy. Please try again later."
        )