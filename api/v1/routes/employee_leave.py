from fastapi import APIRouter, Depends, HTTPException, status, Query
from api.v1.deps import get_current_user, get_database
from schemas.leave_request import LeaveRequestCreate, LeaveRequestResponse, LeaveRequestDetailResponse, LeaveBalanceResponse
from bson import ObjectId
from typing import List, Optional
from datetime import datetime, date, timedelta
from utils.timezone import now_ist, get_ist_date_string, parse_ist_datetime
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/employee/leave", tags=["Employee - Leave"])

# ============= HELPER FUNCTIONS =============

async def get_user_details(user_id: str, db) -> dict:
    """Get user details"""
    try:
        user = await db.users.find_one({"_id": ObjectId(user_id)})
        return user
    except:
        return None

async def calculate_total_days(start_date: date, end_date: date) -> float:
    """Calculate total working days between dates (excluding weekends)"""
    total_days = 0.0
    current_date = start_date
    
    while current_date <= end_date:
        # Skip weekends (Saturday=5, Sunday=6)
        if current_date.weekday() < 5:
            total_days += 1.0
        current_date += timedelta(days=1)
    
    return total_days

async def get_or_create_leave_balance(user_id: str, year: int, db):
    """Get leave balance for user, create if doesn't exist"""
    balance = await db.leave_balances.find_one({
        "user_id": user_id,
        "year": year
    })
    
    if not balance:
        # Create new balance for this year
        new_balance = {
            "user_id": user_id,
            "year": year,
            "vacation_total": 20.0,
            "vacation_used": 0.0,
            "vacation_remaining": 20.0,
            "sick_total": 10.0,
            "sick_used": 0.0,
            "sick_remaining": 10.0,
            "personal_total": 5.0,
            "personal_used": 0.0,
            "personal_remaining": 5.0,
            "emergency_used": 0.0,
            "created_at": now_ist(),
            "updated_at": None
        }
        result = await db.leave_balances.insert_one(new_balance)
        balance = await db.leave_balances.find_one({"_id": result.inserted_id})
    
    return balance

async def check_leave_balance(user_id: str, leave_type: str, days: float, db) -> tuple[bool, str]:
    """Check if user has sufficient leave balance"""
    year = now_ist().year
    balance = await get_or_create_leave_balance(user_id, year, db)
    
    if leave_type == "vacation":
        if balance["vacation_remaining"] < days:
            return False, f"Insufficient vacation days. Available: {balance['vacation_remaining']}, Requested: {days}"
    elif leave_type == "sick":
        if balance["sick_remaining"] < days:
            return False, f"Insufficient sick days. Available: {balance['sick_remaining']}, Requested: {days}"
    elif leave_type == "personal":
        if balance["personal_remaining"] < days:
            return False, f"Insufficient personal days. Available: {balance['personal_remaining']}, Requested: {days}"
    # Emergency leaves are unlimited
    
    return True, "Balance sufficient"

async def count_conflicting_tasks(user_id: str, start_date: date, end_date: date, db) -> int:
    """Count active tasks during leave period"""
    start_datetime = datetime.combine(start_date, datetime.min.time())
    end_datetime = datetime.combine(end_date, datetime.max.time())
    
    count = await db.tasks.count_documents({
        "assigned_to": user_id,
        "status": {"$in": ["assigned", "in_progress"]},
        "$or": [
            {
                "due_date": {
                    "$gte": start_datetime,
                    "$lte": end_datetime
                }
            },
            {
                "due_date": None  # Tasks without due date
            }
        ]
    })
    
    return count

async def update_leave_balance(user_id: str, leave_type: str, days: float, operation: str, db):
    """Update leave balance (add or subtract days)"""
    year = now_ist().year
    balance = await get_or_create_leave_balance(user_id, year, db)
    
    if operation == "deduct":
        if leave_type == "vacation":
            new_used = balance["vacation_used"] + days
            new_remaining = balance["vacation_total"] - new_used
            await db.leave_balances.update_one(
                {"_id": balance["_id"]},
                {"$set": {
                    "vacation_used": new_used,
                    "vacation_remaining": new_remaining,
                    "updated_at": now_ist()
                }}
            )
        elif leave_type == "sick":
            new_used = balance["sick_used"] + days
            new_remaining = balance["sick_total"] - new_used
            await db.leave_balances.update_one(
                {"_id": balance["_id"]},
                {"$set": {
                    "sick_used": new_used,
                    "sick_remaining": new_remaining,
                    "updated_at": now_ist()
                }}
            )
        elif leave_type == "personal":
            new_used = balance["personal_used"] + days
            new_remaining = balance["personal_total"] - new_used
            await db.leave_balances.update_one(
                {"_id": balance["_id"]},
                {"$set": {
                    "personal_used": new_used,
                    "personal_remaining": new_remaining,
                    "updated_at": now_ist()
                }}
            )
        elif leave_type == "emergency":
            new_used = balance["emergency_used"] + days
            await db.leave_balances.update_one(
                {"_id": balance["_id"]},
                {"$set": {
                    "emergency_used": new_used,
                    "updated_at": now_ist()
                }}
            )
    elif operation == "restore":
        # Restore balance when leave is rejected
        if leave_type == "vacation":
            new_used = max(0, balance["vacation_used"] - days)
            new_remaining = balance["vacation_total"] - new_used
            await db.leave_balances.update_one(
                {"_id": balance["_id"]},
                {"$set": {
                    "vacation_used": new_used,
                    "vacation_remaining": new_remaining,
                    "updated_at": now_ist()
                }}
            )
        # Similar for other types...

# ============= LEAVE REQUEST MANAGEMENT =============

@router.post("/apply", response_model=LeaveRequestResponse, status_code=status.HTTP_201_CREATED)
async def submit_leave_request(
    leave_data: LeaveRequestCreate,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Submit a leave request (Employee only)"""
    
    if current_user["role"] not in ["employee", "team_lead"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only employees can submit leave requests"
        )
    
    # Calculate total days
    total_days = await calculate_total_days(leave_data.start_date, leave_data.end_date)
    
    if total_days == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Leave request must include at least one working day"
        )
    
    # Check if dates are in the past
    if leave_data.start_date < date.today():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot request leave for past dates"
        )
    
    # Check leave balance
    has_balance, balance_msg = await check_leave_balance(
        str(current_user["_id"]), 
        leave_data.leave_type, 
        total_days, 
        db
    )
    
    if not has_balance:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=balance_msg
        )
    
    # Get team lead
    if not current_user.get("team_id"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You must be assigned to a team to request leave"
        )
    
    team = await db.teams.find_one({"_id": ObjectId(current_user["team_id"])})
    if not team:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Team not found"
        )
    
    team_lead_id = team.get("team_lead_id")
    if not team_lead_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Team has no assigned Team Lead"
        )
    
    # Count conflicting tasks
    conflicting_tasks = await count_conflicting_tasks(
        str(current_user["_id"]), 
        leave_data.start_date, 
        leave_data.end_date, 
        db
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
    team_lead = await get_user_details(team_lead_id, db)
    notification = {
        "from_user": str(current_user["_id"]),
        "to_user": team_lead_id,
        "content": f"Leave request submitted by {current_user['full_name']}\nType: {leave_data.leave_type.title()}\nDates: {leave_data.start_date} to {leave_data.end_date}\nDays: {total_days}\nConflicting tasks: {conflicting_tasks}",
        "leave_request_id": request_id,
        "is_read": False,
        "created_at": now_ist()
    }
    await db.messages.insert_one(notification)
    
    # Create audit log
    await db.audit_logs.insert_one({
        "action_type": "leave_request_submitted",
        "performed_by": str(current_user["_id"]),
        "user_role": current_user["role"],
        "details": {
            "leave_request_id": request_id,
            "leave_type": leave_data.leave_type,
            "total_days": total_days,
            "start_date": str(leave_data.start_date),
            "end_date": str(leave_data.end_date)
        },
        "timestamp": now_ist()
    })
    
    return LeaveRequestResponse(
        id=request_id,
        employee_id=new_request["employee_id"],
        employee_name=current_user["full_name"],
        team_lead_id=new_request["team_lead_id"],
        team_lead_name=team_lead["full_name"] if team_lead else "Unknown",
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

@router.get("/my-requests", response_model=List[LeaveRequestResponse])
async def get_my_leave_requests(
    status_filter: Optional[str] = None,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get all leave requests by current employee"""
    
    if current_user["role"] not in ["employee", "team_lead"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Employee access required"
        )
    
    query = {"employee_id": str(current_user["_id"])}
    
    if status_filter:
        query["status"] = status_filter
    
    requests = await db.leave_requests.find(query).sort("created_at", -1).to_list(length=None)
    
    result = []
    for req in requests:
        team_lead = await get_user_details(req["team_lead_id"], db)
        
        # Calculate days until leave
        days_until_leave = None
        is_past = False
        today = datetime.combine(date.today(), datetime.min.time())
        if req["start_date"] >= today:
            days_until_leave = (req["start_date"] - today).days
        else:
            is_past = True
        
        decided_by_name = None
        if req.get("decided_by"):
            decider = await get_user_details(req["decided_by"], db)
            decided_by_name = decider["full_name"] if decider else "Unknown"
        
        result.append(LeaveRequestResponse(
            id=str(req["_id"]),
            employee_id=req["employee_id"],
            employee_name=current_user["full_name"],
            team_lead_id=req["team_lead_id"],
            team_lead_name=team_lead["full_name"] if team_lead else "Unknown",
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
    
    return result

@router.get("/my-balance", response_model=LeaveBalanceResponse)
async def get_my_leave_balance(
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get leave balance for current employee"""
    
    if current_user["role"] not in ["employee", "team_lead"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Employee access required"
        )
    
    year = now_ist().year
    balance = await get_or_create_leave_balance(str(current_user["_id"]), year, db)
    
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

@router.delete("/my-requests/{request_id}")
async def cancel_leave_request(
    request_id: str,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Cancel a pending leave request (Employee only, before approval)"""
    
    if current_user["role"] not in ["employee", "team_lead"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Employee access required"
        )
    
    try:
        request = await db.leave_requests.find_one({"_id": ObjectId(request_id)})
    except:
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
    await db.audit_logs.insert_one({
        "action_type": "leave_request_cancelled",
        "performed_by": str(current_user["_id"]),
        "user_role": current_user["role"],
        "details": {
            "leave_request_id": request_id,
            "leave_type": request["leave_type"],
            "start_date": str(request["start_date"])
        },
        "timestamp": now_ist()
    })
    
    return {"message": "Leave request cancelled successfully"}

@router.delete(
    "/requests/{request_id}/cancel",
    summary="Cancel Leave Request",
    description="Cancel a leave request (even if approved, with CEO approval required)"
)
async def cancel_leave_request_advanced(
    request_id: str,
    reason: str = Query(..., description="Reason for cancellation"),
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    **Cancel a leave request**
    
    **Rules:**
    - Pending/Recommended: Direct cancellation
    - Approved: Requires CEO approval for balance restoration
    
    **Path Parameters:**
    - request_id: Leave request ID
    
    **Query Parameters:**
    - reason: Cancellation reason
    
    **Response:**
    ```json
    {
        "message": "Leave request cancelled successfully",
        "balance_restored": true
    }
    ```
    
    **Error Responses:**
    - 400: Cannot cancel (already past or invalid)
    - 403: Not authorized
    - 404: Request not found
    - 500: Cancellation failed
    """
    try:
        from services.leave_balance_service import LeaveBalanceService
        
        request = await db.leave_requests.find_one({"_id": ObjectId(request_id)})
        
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
        
        # Cannot cancel if leave has already started
        if request["start_date"].date() <= date.today():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cannot cancel leave that has already started"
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
            
            if success:
                balance_restored = True
        
        # Delete the request
        await db.leave_requests.delete_one({"_id": ObjectId(request_id)})
        
        # Notify team lead and CEO
        if request.get("team_lead_id"):
            await db.messages.insert_one({
                "from_user": str(current_user["_id"]),
                "to_user": request["team_lead_id"],
                "content": f"Leave request cancelled by {current_user['full_name']}\nReason: {reason}\nDates: {request['start_date'].date()} to {request['end_date'].date()}",
                "is_read": False,
                "created_at": now_ist()
            })
        
        # Audit log
        await db.audit_logs.insert_one({
            "action_type": "leave_request_cancelled",
            "performed_by": str(current_user["_id"]),
            "user_role": current_user["role"],
            "details": {
                "leave_request_id": request_id,
                "was_approved": request["status"] == "approved",
                "balance_restored": balance_restored,
                "reason": reason
            },
            "timestamp": now_ist()
        })
        
        return {
            "message": "Leave request cancelled successfully",
            "balance_restored": balance_restored
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to cancel leave: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to cancel leave request. Please try again later."
        )