"""Employee leave management routes."""

from fastapi import APIRouter, Depends, HTTPException, status, Query
from bson import ObjectId
from typing import List, Optional
from datetime import datetime, date
import logging

# Internal imports
from api.v1.deps import get_current_user, get_database
from schemas.leave_request import (
    LeaveRequestCreate, 
    LeaveRequestResponse, 
    LeaveRequestDetailResponse, 
    LeaveBalanceResponse
)
from services.leave_request_service import LeaveRequestService
from services.leave_balance_service import LeaveBalanceService
from repositories.user_repository import UserRepository
from utils.timezone import now_ist

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/employee/leave", tags=["Employee - Leave Management"])


# ============= HELPER FUNCTIONS =============

async def _validate_employee_access(current_user: dict) -> None:
    """Validate user has employee-level access."""
    if current_user["role"] not in ["employee", "team_lead"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Employee access required"
        )


async def _get_user_display_name(user_repo: UserRepository, user_id: str) -> str:
    """Get user display name with fallback."""
    try:
        user = await user_repo.get_user_by_id(user_id)
        return user.get("full_name", "Unknown") if user else "Unknown"
    except Exception as e:
        logger.warning(f"Failed to get user name for {user_id}: {e}")
        return "Unknown"


async def _create_notification(
    db, 
    from_user_id: str, 
    to_user_id: str, 
    content: str, 
    leave_request_id: Optional[str] = None
) -> None:
    """Create notification message."""
    try:
        notification = {
            "from_user": from_user_id,
            "to_user": to_user_id,
            "content": content,
            "is_read": False,
            "created_at": now_ist()
        }
        if leave_request_id:
            notification["leave_request_id"] = leave_request_id
        
        await db.messages.insert_one(notification)
    except Exception as e:
        logger.error(f"Failed to create notification: {e}")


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


# ============= LEAVE REQUEST MANAGEMENT =============

@router.post(
    "/apply",
    response_model=LeaveRequestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit Leave Request",
    description="Submit a new leave request for approval"
)
async def submit_leave_request(
    leave_data: LeaveRequestCreate,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    **Submit a leave request**
    
    Employee submits a leave request which goes to team lead for initial review.
    
    **Access Control:**
    - **Employee:** Can submit leave requests
    - **Team Lead:** Can submit leave requests
    
    **Request Body:**
    ```json
    {
        "leave_type": "vacation",
        "start_date": "2024-02-15",
        "end_date": "2024-02-19",
        "reason": "Family vacation"
    }
    ```
    
    **Leave Types:**
    - vacation: Annual vacation days
    - sick: Medical leave
    - personal: Personal/casual leave
    - emergency: Urgent leave (unlimited)
    
    **Response:**
    ```json
    {
        "id": "507f1f77bcf86cd799439011",
        "employee_name": "John Doe",
        "team_lead_name": "Jane Smith",
        "leave_type": "vacation",
        "start_date": "2024-02-15",
        "end_date": "2024-02-19",
        "total_days": 5,
        "status": "pending_team_lead",
        "conflicting_tasks": 2
    }
    ```
    
    **Validations:**
    - Must have sufficient leave balance
    - Cannot request past dates
    - Must include at least one working day
    - Must be assigned to a team
    
    **Error Responses:**
    - 400: Invalid dates or insufficient balance
    - 403: Not authorized
    - 404: Team not found
    - 500: Failed to submit request
    """
    try:
        await _validate_employee_access(current_user)
        
        # Initialize services
        leave_service = LeaveRequestService(db)
        user_repo = UserRepository(db)
        
        # Calculate total working days
        total_days = leave_service.calculate_working_days(
            leave_data.start_date, 
            leave_data.end_date
        )
        
        # Validate request
        is_valid, error_msg = await leave_service.validate_leave_request(
            str(current_user["_id"]),
            leave_data.leave_type,
            leave_data.start_date,
            leave_data.end_date,
            total_days
        )
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=error_msg
            )
        
        # Check leave balance
        has_balance, balance_msg = await leave_service.check_leave_balance(
            str(current_user["_id"]),
            leave_data.leave_type,
            total_days,
            current_user.get("role", "employee")
        )
        if not has_balance:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=balance_msg
            )
        
        # Get team lead
        success, team_lead_id, error = await leave_service.get_team_lead_for_employee(
            str(current_user["_id"]),
            current_user.get("team_id")
        )
        if not success:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=error
            )
        
        # Count conflicting tasks
        conflicting_tasks = await leave_service.count_conflicting_tasks(
            str(current_user["_id"]),
            leave_data.start_date,
            leave_data.end_date
        )
        
        # Create leave request
        new_request = {
            "employee_id": str(current_user["_id"]),
            "team_lead_id": team_lead_id,
            "leave_type": leave_data.leave_type,
            "start_date": datetime.combine(leave_data.start_date, datetime.min.time()),
            "end_date": datetime.combine(leave_data.end_date, datetime.max.time()),
            "total_days": total_days,
            "reason": leave_data.reason,
            "status": "pending_team_lead",
            "team_lead_recommendation": None,
            "team_lead_notes": None,
            "team_lead_reviewed_at": None,
            "ceo_decision": None,
            "ceo_notes": None,
            "ceo_decided_at": None,
            "decided_by": None,
            "team_capacity_impact": None,
            "conflicting_tasks": conflicting_tasks,
            "created_at": now_ist(),
            "updated_at": None,
            "approved_at": None
        }
        
        result = await db.leave_requests.insert_one(new_request)
        request_id = str(result.inserted_id)
        
        # Notify Team Lead
        team_lead_name = await _get_user_display_name(user_repo, team_lead_id)
        await _create_notification(
            db,
            str(current_user["_id"]),
            team_lead_id,
            f"Leave request submitted by {current_user['full_name']}\n"
            f"Type: {leave_data.leave_type.title()}\n"
            f"Dates: {leave_data.start_date} to {leave_data.end_date}\n"
            f"Days: {total_days}\n"
            f"Conflicting tasks: {conflicting_tasks}",
            request_id
        )
        
        # Create audit log
        await _create_audit_log(
            db,
            "leave_request_submitted",
            str(current_user["_id"]),
            current_user["role"],
            {
                "leave_request_id": request_id,
                "leave_type": leave_data.leave_type,
                "total_days": total_days,
                "start_date": str(leave_data.start_date),
                "end_date": str(leave_data.end_date)
            }
        )
        
        logger.info(f"[EMPLOYEE_LEAVE] Leave request {request_id} submitted by user {current_user['_id']}")
        
        return LeaveRequestResponse(
            id=request_id,
            employee_id=new_request["employee_id"],
            employee_name=current_user["full_name"],
            team_lead_id=new_request["team_lead_id"],
            team_lead_name=team_lead_name,
            leave_type=new_request["leave_type"],
            start_date=new_request["start_date"].date(),
            end_date=new_request["end_date"].date(),
            total_days=new_request["total_days"],
            reason=new_request["reason"],
            status=new_request["status"],
            team_lead_recommendation=new_request["team_lead_recommendation"],
            team_lead_notes=new_request["team_lead_notes"],
            team_lead_reviewed_at=new_request["team_lead_reviewed_at"],
            ceo_decision=new_request["ceo_decision"],
            ceo_notes=new_request["ceo_notes"],
            ceo_decided_at=new_request["ceo_decided_at"],
            decided_by_name=None,
            team_capacity_impact=new_request["team_capacity_impact"],
            conflicting_tasks=new_request["conflicting_tasks"],
            created_at=new_request["created_at"],
            updated_at=new_request["updated_at"],
            approved_at=new_request["approved_at"]
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[EMPLOYEE_LEAVE] Error submitting leave request: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to submit leave request. Please try again later."
        )


@router.get(
    "/my-requests",
    response_model=List[LeaveRequestResponse],
    summary="Get My Leave Requests",
    description="Get all leave requests submitted by current employee"
)
async def get_my_leave_requests(
    status_filter: Optional[str] = Query(None, description="Filter by status"),
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    **Get all leave requests by current employee**
    
    Returns complete history of leave requests with current status.
    
    **Access Control:**
    - **Employee:** View their own requests
    - **Team Lead:** View their own requests
    
    **Query Parameters:**
    - status_filter: Filter by status (pending_team_lead, recommended, approved, rejected)
    
    **Response:**
    ```json
    [
        {
            "id": "507f1f77bcf86cd799439011",
            "leave_type": "vacation",
            "start_date": "2024-02-15",
            "end_date": "2024-02-19",
            "total_days": 5,
            "status": "approved",
            "ceo_decision": "approved",
            "days_until_leave": 30,
            "is_past": false
        }
    ]
    ```
    
    **Error Responses:**
    - 403: Not authorized
    - 500: Failed to fetch requests
    """
    try:
        await _validate_employee_access(current_user)
        
        user_repo = UserRepository(db)
        
        # Build query
        query = {"employee_id": str(current_user["_id"])}
        if status_filter:
            query["status"] = status_filter
        
        requests = await db.leave_requests.find(query).sort("created_at", -1).to_list(length=None)
        
        result = []
        today = datetime.combine(date.today(), datetime.min.time())
        
        for req in requests:
            # Get team lead name
            team_lead_name = await _get_user_display_name(user_repo, req["team_lead_id"])
            
            # Calculate days until leave
            days_until_leave = None
            is_past = False
            start_date = req["start_date"]
            
            if isinstance(start_date, datetime):
                if start_date >= today:
                    days_until_leave = (start_date - today).days
                else:
                    is_past = True
            
            # Get decider name if applicable
            decided_by_name = None
            if req.get("decided_by"):
                decided_by_name = await _get_user_display_name(user_repo, req["decided_by"])
            
            result.append(LeaveRequestResponse(
                id=str(req["_id"]),
                employee_id=req["employee_id"],
                employee_name=current_user["full_name"],
                team_lead_id=req["team_lead_id"],
                team_lead_name=team_lead_name,
                leave_type=req["leave_type"],
                start_date=req["start_date"].date() if isinstance(req["start_date"], datetime) else req["start_date"],
                end_date=req["end_date"].date() if isinstance(req["end_date"], datetime) else req["end_date"],
                total_days=req["total_days"],
                reason=req["reason"],
                status=req["status"],
                team_lead_recommendation=req.get("team_lead_recommendation"),
                team_lead_notes=req.get("team_lead_notes"),
                team_lead_reviewed_at=req.get("team_lead_reviewed_at"),
                ceo_decision=req.get("ceo_decision"),
                ceo_notes=req.get("ceo_notes"),
                ceo_decided_at=req.get("ceo_decided_at"),
                decided_by_name=decided_by_name,
                team_capacity_impact=req.get("team_capacity_impact"),
                conflicting_tasks=req.get("conflicting_tasks"),
                created_at=req["created_at"],
                updated_at=req.get("updated_at"),
                approved_at=req.get("approved_at"),
                is_past=is_past,
                days_until_leave=days_until_leave
            ))
        
        logger.info(f"[EMPLOYEE_LEAVE] Retrieved {len(result)} requests for user {current_user['_id']}")
        return result
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[EMPLOYEE_LEAVE] Error fetching requests: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve leave requests. Please try again later."
        )


@router.get(
    "/my-balance",
    response_model=LeaveBalanceResponse,
    summary="Get My Leave Balance",
    description="Get current year leave balance for employee"
)
async def get_my_leave_balance(
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    **Get leave balance for current employee**
    
    Returns detailed breakdown of leave balance including used and remaining days.
    
    **Access Control:**
    - **Employee:** View their own balance
    - **Team Lead:** View their own balance
    
    **Response:**
    ```json
    {
        "user_id": "507f191e810c19729de860ea",
        "year": 2024,
        "vacation_total": 20.0,
        "vacation_used": 5.0,
        "vacation_remaining": 15.0,
        "sick_total": 10.0,
        "sick_used": 2.0,
        "sick_remaining": 8.0,
        "personal_total": 5.0,
        "personal_used": 1.0,
        "personal_remaining": 4.0,
        "emergency_used": 0.0
    }
    ```
    
    **Error Responses:**
    - 403: Not authorized
    - 500: Failed to fetch balance
    """
    try:
        await _validate_employee_access(current_user)
        
        balance_service = LeaveBalanceService(db)
        year = now_ist().year
        
        balance = await balance_service.get_or_create_balance(
            str(current_user["_id"]), 
            year,
            current_user.get("role", "employee")
        )
        
        logger.info(f"[EMPLOYEE_LEAVE] Retrieved balance for user {current_user['_id']}")
        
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
        logger.error(f"[EMPLOYEE_LEAVE] Error fetching balance: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve leave balance. Please try again later."
        )


@router.delete(
    "/my-requests/{request_id}",
    summary="Cancel Pending Leave Request",
    description="Cancel a leave request that is still pending"
)
async def cancel_leave_request(
    request_id: str,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    **Cancel a pending leave request**
    
    Employee can cancel their own leave request before it's approved.
    
    **Access Control:**
    - **Employee:** Cancel their own pending requests
    - **Team Lead:** Cancel their own pending requests
    
    **Path Parameters:**
    - request_id: Leave request ID
    
    **Response:**
    ```json
    {
        "message": "Leave request cancelled successfully"
    }
    ```
    
    **Error Responses:**
    - 400: Invalid request ID or cannot cancel
    - 403: Not authorized
    - 404: Request not found
    - 500: Cancellation failed
    """
    try:
        await _validate_employee_access(current_user)
        
        # Validate and get request
        try:
            request = await db.leave_requests.find_one({"_id": ObjectId(request_id)})
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid request ID"
            )
        
        if not request:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Leave request not found"
            )
        
        # Verify ownership
        if request["employee_id"] != str(current_user["_id"]):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to cancel this request"
            )
        
        # Can only cancel if pending
        if request["status"] not in ["pending_team_lead", "recommended"]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot cancel request with status: {request['status']}"
            )
        
        # Delete request
        await db.leave_requests.delete_one({"_id": ObjectId(request_id)})
        
        # Create audit log
        await _create_audit_log(
            db,
            "leave_request_cancelled",
            str(current_user["_id"]),
            current_user["role"],
            {
                "leave_request_id": request_id,
                "leave_type": request["leave_type"],
                "start_date": str(request["start_date"])
            }
        )
        
        logger.info(f"[EMPLOYEE_LEAVE] Request {request_id} cancelled by user {current_user['_id']}")
        
        return {"message": "Leave request cancelled successfully"}
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[EMPLOYEE_LEAVE] Error cancelling request: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to cancel leave request. Please try again later."
        )


@router.delete(
    "/requests/{request_id}/cancel",
    summary="Cancel Leave Request (Advanced)",
    description="Cancel leave request with balance restoration"
)
async def cancel_leave_request_advanced(
    request_id: str,
    reason: str = Query(..., description="Reason for cancellation"),
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    **Cancel a leave request with balance restoration**
    
    Advanced cancellation that handles approved leaves and restores balance.
    
    **Access Control:**
    - **Employee:** Cancel their own requests
    - **Team Lead:** Cancel their own requests
    
    **Path Parameters:**
    - request_id: Leave request ID
    
    **Query Parameters:**
    - reason: Cancellation reason (required)
    
    **Response:**
    ```json
    {
        "message": "Leave request cancelled successfully",
        "balance_restored": true
    }
    ```
    
    **Error Responses:**
    - 400: Cannot cancel (already started)
    - 403: Not authorized
    - 404: Request not found
    - 500: Cancellation failed
    """
    try:
        await _validate_employee_access(current_user)
        
        # Get request
        try:
            request = await db.leave_requests.find_one({"_id": ObjectId(request_id)})
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid request ID"
            )
        
        if not request:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Leave request not found"
            )
        
        # Use service to check if can cancel
        leave_service = LeaveRequestService(db)
        can_cancel, error_msg = await leave_service.can_cancel_leave_request(
            request, 
            str(current_user["_id"])
        )
        if not can_cancel:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=error_msg
            )
        
        balance_restored = False
        
        # If approved, restore balance
        if request["status"] == "approved":
            balance_service = LeaveBalanceService(db)
            year = request["start_date"].year
            
            success = await balance_service.restore_leave(
                str(current_user["_id"]),
                request["leave_type"],
                request["total_days"],
                year
            )
            balance_restored = success
        
        # Delete the request
        await db.leave_requests.delete_one({"_id": ObjectId(request_id)})
        
        # Notify team lead
        if request.get("team_lead_id"):
            await _create_notification(
                db,
                str(current_user["_id"]),
                request["team_lead_id"],
                f"Leave request cancelled by {current_user['full_name']}\n"
                f"Reason: {reason}\n"
                f"Dates: {request['start_date'].date()} to {request['end_date'].date()}"
            )
        
        # Audit log
        await _create_audit_log(
            db,
            "leave_request_cancelled_advanced",
            str(current_user["_id"]),
            current_user["role"],
            {
                "leave_request_id": request_id,
                "was_approved": request["status"] == "approved",
                "balance_restored": balance_restored,
                "reason": reason
            }
        )
        
        logger.info(
            f"[EMPLOYEE_LEAVE] Advanced cancellation for request {request_id}, "
            f"balance_restored={balance_restored}"
        )
        
        return {
            "message": "Leave request cancelled successfully",
            "balance_restored": balance_restored
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[EMPLOYEE_LEAVE] Error in advanced cancellation: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to cancel leave request. Please try again later."
        )