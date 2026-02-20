from fastapi import APIRouter, Depends, HTTPException, status
from api.v1.deps import get_current_super_admin, get_database
from schemas.leave_request import (
    LeaveRequestResponse, LeaveRequestDetailResponse, 
    CEODecision, LeaveBalanceResponse, LeaveBalanceUpdate
)
from bson import ObjectId
from typing import List, Optional
from datetime import datetime, date
from utils.timezone import now_ist, get_ist_date_string, parse_ist_datetime

router = APIRouter(prefix="/ceo/leave", tags=["CEO - Leave"])

# ============= HELPER FUNCTIONS =============

async def get_user_details(user_id: str, db) -> dict:
    """Get user details"""
    try:
        user = await db.users.find_one({"_id": ObjectId(user_id)})
        return user
    except:
        return None

async def update_leave_balance_after_approval(user_id: str, leave_type: str, days: float, db):
    """Deduct leave balance when approved"""
    year = now_ist().year
    balance = await db.leave_balances.find_one({
        "user_id": user_id,
        "year": year
    })
    
    if not balance:
        return
    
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

# ============= LEAVE REQUEST FINAL APPROVAL =============

@router.get("/pending-approval", response_model=List[LeaveRequestResponse])
async def get_leave_requests_pending_ceo_approval(
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """Get all leave requests pending CEO approval"""
    
    requests = await db.leave_requests.find({
        "status": "recommended"
    }).sort("created_at", 1).to_list(length=None)  # Oldest first
    
    result = []
    for req in requests:
        employee = await get_user_details(req["employee_id"], db)
        team_lead = await get_user_details(req["team_lead_id"], db)
        
        days_until_leave = None
        is_past = False
        today = datetime.combine(date.today(), datetime.min.time())
        if req["start_date"] >= today:
            days_until_leave = (req["start_date"] - today).days
        else:
            is_past = True
        
        result.append(LeaveRequestResponse(
            id=str(req["_id"]),
            employee_id=req["employee_id"],
            employee_name=employee["full_name"] if employee else "Unknown",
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
            decided_by_name=None,
            team_capacity_impact=req.get("team_capacity_impact"),
            conflicting_tasks=req.get("conflicting_tasks"),
            created_at=req["created_at"],
            updated_at=req.get("updated_at"),
            approved_at=req.get("approved_at"),
            is_past=is_past,
            days_until_leave=days_until_leave
        ))
    
    return result

@router.get("/all-requests", response_model=List[LeaveRequestResponse])
async def get_all_leave_requests(
    status_filter: Optional[str] = None,
    employee_id: Optional[str] = None,
    team_lead_id: Optional[str] = None,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """Get all leave requests in the system (CEO sees everything)"""
    
    query = {}
    
    if status_filter:
        query["status"] = status_filter
    
    if employee_id:
        query["employee_id"] = employee_id
    
    if team_lead_id:
        query["team_lead_id"] = team_lead_id
    
    requests = await db.leave_requests.find(query).sort("created_at", -1).to_list(length=None)
    
    result = []
    for req in requests:
        employee = await get_user_details(req["employee_id"], db)
        team_lead = await get_user_details(req["team_lead_id"], db)
        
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
            decided_by_name = decider["full_name"] if decider else current_user["full_name"]
        
        result.append(LeaveRequestResponse(
            id=str(req["_id"]),
            employee_id=req["employee_id"],
            employee_name=employee["full_name"] if employee else "Unknown",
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

@router.get("/requests/{request_id}", response_model=LeaveRequestDetailResponse)
async def get_leave_request_details(
    request_id: str,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """Get detailed leave request information"""
    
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
    
    # Get all details
    employee = await get_user_details(request["employee_id"], db)
    team_lead = await get_user_details(request["team_lead_id"], db)
    
    employee_details = None
    if employee:
        employee_details = {
            "id": str(employee["_id"]),
            "email": employee["email"],
            "full_name": employee["full_name"],
            "role": employee["role"]
        }
    
    team_lead_details = None
    if team_lead:
        team_lead_details = {
            "id": str(team_lead["_id"]),
            "email": team_lead["email"],
            "full_name": team_lead["full_name"]
        }
    
    decided_by_name = None
    if request.get("decided_by"):
        decider = await get_user_details(request["decided_by"], db)
        decided_by_name = decider["full_name"] if decider else current_user["full_name"]
    
    days_until_leave = None
    is_past = False
    if request["start_date"] >= date.today():
        days_until_leave = (request["start_date"] - date.today()).days
    else:
        is_past = True
    
    return LeaveRequestDetailResponse(
        id=str(request["_id"]),
        employee_id=request["employee_id"],
        employee_name=employee["full_name"] if employee else "Unknown",
        team_lead_id=request["team_lead_id"],
        team_lead_name=team_lead["full_name"] if team_lead else "Unknown",
        leave_type=request["leave_type"],
        start_date=request["start_date"].date() if isinstance(request["start_date"], datetime) else request["start_date"],
        end_date=request["end_date"].date() if isinstance(request["end_date"], datetime) else request["end_date"],
        total_days=request["total_days"],
        reason=request["reason"],
        status=request["status"],
        team_lead_recommendation=request.get("team_lead_recommendation"),
        team_lead_notes=request.get("team_lead_notes"),
        team_lead_reviewed_at=request.get("team_lead_reviewed_at"),
        ceo_decision=request.get("ceo_decision"),
        ceo_notes=request.get("ceo_notes"),
        ceo_decided_at=request.get("ceo_decided_at"),
        decided_by_name=decided_by_name,
        team_capacity_impact=request.get("team_capacity_impact"),
        conflicting_tasks=request.get("conflicting_tasks"),
        created_at=request["created_at"],
        updated_at=request.get("updated_at"),
        approved_at=request.get("approved_at"),
        is_past=is_past,
        days_until_leave=days_until_leave,
        employee_details=employee_details,
        team_lead_details=team_lead_details,
        ceo_details={
            "id": str(current_user["_id"]),
            "email": current_user["email"],
            "full_name": current_user["full_name"]
        }
    )

@router.patch("/requests/{request_id}/decide", response_model=LeaveRequestDetailResponse)
async def make_final_decision(
    request_id: str,
    decision_data: CEODecision,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    CEO makes final decision on leave request (approve/reject)
    This is the final step in the leave approval workflow
    """
    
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
    
    # Must be in recommended status
    if request["status"] != "recommended":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Request must be in 'recommended' status. Current status: {request['status']}"
        )
    
    # Update request with decision
    update_data = {
        "ceo_decision": decision_data.decision,
        "ceo_notes": decision_data.notes,
        "ceo_decided_at": now_ist(),
        "decided_by": str(current_user["_id"]),
        "status": "approved" if decision_data.decision == "approved" else "rejected",
        "updated_at": now_ist()
    }
    
    if decision_data.decision == "approved":
        update_data["approved_at"] = now_ist()
        
        # Deduct from leave balance
        await update_leave_balance_after_approval(
            request["employee_id"],
            request["leave_type"],
            request["total_days"],
            db
        )
    
    await db.leave_requests.update_one(
        {"_id": ObjectId(request_id)},
        {"$set": update_data}
    )
    
    # Get employee and team lead
    employee = await get_user_details(request["employee_id"], db)
    team_lead = await get_user_details(request["team_lead_id"], db)
    
    # Notify employee
    decision_text = "APPROVED ✅" if decision_data.decision == "approved" else "REJECTED ❌"
    employee_notification = {
        "from_user": str(current_user["_id"]),
        "to_user": request["employee_id"],
        "content": f"Leave request {decision_text} by CEO\nType: {request['leave_type'].title()}\nDates: {request['start_date']} to {request['end_date']}\nCEO Notes: {decision_data.notes or 'None'}",
        "leave_request_id": request_id,
        "is_read": False,
        "created_at": now_ist()
    }
    await db.messages.insert_one(employee_notification)
    
    # Notify Team Lead
    team_lead_notification = {
        "from_user": str(current_user["_id"]),
        "to_user": request["team_lead_id"],
        "content": f"Leave request {decision_text} by CEO\nEmployee: {employee['full_name'] if employee else 'Unknown'}\nType: {request['leave_type'].title()}\nDates: {request['start_date']} to {request['end_date']}",
        "leave_request_id": request_id,
        "is_read": False,
        "created_at": now_ist()
    }
    await db.messages.insert_one(team_lead_notification)
    
    # Create audit log
    await db.audit_logs.insert_one({
        "action_type": "leave_request_decided",
        "performed_by": str(current_user["_id"]),
        "user_role": current_user["role"],
        "details": {
            "leave_request_id": request_id,
            "decision": decision_data.decision,
            "employee_id": request["employee_id"],
            "leave_type": request["leave_type"],
            "total_days": request["total_days"]
        },
        "timestamp": now_ist()
    })
    
    # Get updated request
    updated_request = await db.leave_requests.find_one({"_id": ObjectId(request_id)})
    
    return LeaveRequestDetailResponse(
        id=str(updated_request["_id"]),
        employee_id=updated_request["employee_id"],
        employee_name=employee["full_name"] if employee else "Unknown",
        team_lead_id=updated_request["team_lead_id"],
        team_lead_name=team_lead["full_name"] if team_lead else "Unknown",
        leave_type=updated_request["leave_type"],
        start_date=updated_request["start_date"].date() if isinstance(updated_request["start_date"], datetime) else updated_request["start_date"],
        end_date=updated_request["end_date"].date() if isinstance(updated_request["end_date"], datetime) else updated_request["end_date"],
        total_days=updated_request["total_days"],
        reason=updated_request["reason"],
        status=updated_request["status"],
        team_lead_recommendation=updated_request.get("team_lead_recommendation"),
        team_lead_notes=updated_request.get("team_lead_notes"),
        team_lead_reviewed_at=updated_request.get("team_lead_reviewed_at"),
        ceo_decision=updated_request.get("ceo_decision"),
        ceo_notes=updated_request.get("ceo_notes"),
        ceo_decided_at=updated_request.get("ceo_decided_at"),
        decided_by_name=current_user["full_name"],
        team_capacity_impact=updated_request.get("team_capacity_impact"),
        conflicting_tasks=updated_request.get("conflicting_tasks"),
        created_at=updated_request["created_at"],
        updated_at=updated_request.get("updated_at"),
        approved_at=updated_request.get("approved_at"),
        employee_details={
            "id": str(employee["_id"]),
            "email": employee["email"],
            "full_name": employee["full_name"]
        } if employee else None,
        team_lead_details={
            "id": str(team_lead["_id"]),
            "email": team_lead["email"],
            "full_name": team_lead["full_name"]
        } if team_lead else None,
        ceo_details={
            "id": str(current_user["_id"]),
            "email": current_user["email"],
            "full_name": current_user["full_name"]
        }
    )

# ============= LEAVE BALANCE MANAGEMENT =============

@router.get("/balances/all", response_model=List[dict])
async def get_all_employee_leave_balances(
    year: Optional[int] = None,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """Get leave balances for all employees"""
    
    if not year:
        year = now_ist().year
    
    balances = await db.leave_balances.find({"year": year}).to_list(length=None)
    
    result = []
    for balance in balances:
        user = await get_user_details(balance["user_id"], db)
        if user:
            result.append({
                "employee_id": balance["user_id"],
                "employee_name": user["full_name"],
                "year": balance["year"],
                "vacation_total": balance["vacation_total"],
                "vacation_used": balance["vacation_used"],
                "vacation_remaining": balance["vacation_remaining"],
                "sick_total": balance["sick_total"],
                "sick_used": balance["sick_used"],
                "sick_remaining": balance["sick_remaining"],
                "personal_total": balance["personal_total"],
                "personal_used": balance["personal_used"],
                "personal_remaining": balance["personal_remaining"],
                "emergency_used": balance["emergency_used"]
            })
    
    return result

@router.get("/balances/{user_id}", response_model=LeaveBalanceResponse)
async def get_employee_leave_balance(
    user_id: str,
    year: Optional[int] = None,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """Get leave balance for specific employee"""
    
    if not year:
        year = now_ist().year
    
    balance = await db.leave_balances.find_one({
        "user_id": user_id,
        "year": year
    })
    
    if not balance:
        # Create default balance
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

@router.patch("/balances/{user_id}", response_model=LeaveBalanceResponse)
async def update_employee_leave_balance(
    user_id: str,
    balance_data: LeaveBalanceUpdate,
    year: Optional[int] = None,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """Update leave balance allocations (CEO only)"""
    
    if not year:
        year = now_ist().year
    
    balance = await db.leave_balances.find_one({
        "user_id": user_id,
        "year": year
    })
    
    if not balance:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Leave balance not found for this user and year"
        )
    
    update_data = {}
    
    if balance_data.vacation_total is not None:
        update_data["vacation_total"] = balance_data.vacation_total
        update_data["vacation_remaining"] = balance_data.vacation_total - balance["vacation_used"]
    
    if balance_data.sick_total is not None:
        update_data["sick_total"] = balance_data.sick_total
        update_data["sick_remaining"] = balance_data.sick_total - balance["sick_used"]
    
    if balance_data.personal_total is not None:
        update_data["personal_total"] = balance_data.personal_total
        update_data["personal_remaining"] = balance_data.personal_total - balance["personal_used"]
    
    if update_data:
        update_data["updated_at"] = now_ist()
        await db.leave_balances.update_one(
            {"_id": balance["_id"]},
            {"$set": update_data}
        )
        
        # Create audit log
        await db.audit_logs.insert_one({
            "action_type": "leave_balance_updated",
            "performed_by": str(current_user["_id"]),
            "user_role": current_user["role"],
            "details": {
                "user_id": user_id,
                "year": year,
                "updated_fields": list(update_data.keys())
            },
            "timestamp": now_ist()
        })
    
    # Get updated balance
    updated_balance = await db.leave_balances.find_one({"_id": balance["_id"]})
    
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

@router.get("/dashboard/overview")
async def get_leave_dashboard_overview(
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """Get leave management dashboard overview for CEO"""
    
    # Pending approvals
    pending_count = await db.leave_requests.count_documents({"status": "recommended"})
    
    # Approved leaves (current and upcoming)
    today = now_ist().replace(hour=0, minute=0, second=0, microsecond=0)
    today_end = now_ist().replace(hour=23, minute=59, second=59, microsecond=999999)
    
    current_leaves = await db.leave_requests.count_documents({
        "status": "approved",
        "start_date": {"$lte": today_end},
        "end_date": {"$gte": today}
    })
    
    upcoming_leaves = await db.leave_requests.count_documents({
        "status": "approved",
        "start_date": {"$gt": today_end}
    })
    
    # Statistics
    year_start = datetime(now_ist().year, 1, 1)
    
    total_requests_this_year = await db.leave_requests.count_documents({
        "created_at": {"$gte": year_start}
    })
    
    approved_this_year = await db.leave_requests.count_documents({
        "status": "approved",
        "created_at": {"$gte": year_start}
    })
    
    rejected_this_year = await db.leave_requests.count_documents({
        "status": "rejected",
        "created_at": {"$gte": year_start}
    })
    
    # Approval rate
    approval_rate = (approved_this_year / total_requests_this_year * 100) if total_requests_this_year > 0 else 0.0
    
    return {
        "pending_ceo_approval": pending_count,
        "current_leaves": current_leaves,
        "upcoming_leaves": upcoming_leaves,
        "total_requests_this_year": total_requests_this_year,
        "approved_this_year": approved_this_year,
        "rejected_this_year": rejected_this_year,
        "approval_rate": round(approval_rate, 2)
    }