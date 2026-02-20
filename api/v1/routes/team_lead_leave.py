from fastapi import APIRouter, Depends, HTTPException, status
from api.v1.deps import get_current_team_lead, get_database
from schemas.leave_request import (
    LeaveRequestResponse, LeaveRequestDetailResponse, 
    TeamLeadRecommendation, LeaveBalanceResponse
)
from bson import ObjectId
from typing import List, Optional
from datetime import datetime, date
from utils.timezone import now_ist, get_ist_date_string, parse_ist_datetime

router = APIRouter(prefix="/team-lead/leave", tags=["Team Lead - Leave"])

# ============= HELPER FUNCTIONS =============

async def get_user_details(user_id: str, db) -> dict:
    """Get user details"""
    try:
        user = await db.users.find_one({"_id": ObjectId(user_id)})
        return user
    except:
        return None

async def get_team_member_count(team_id: str, db) -> int:
    """Count active team members"""
    team = await db.teams.find_one({"_id": ObjectId(team_id)})
    if not team:
        return 0
    return len(team.get("members", []))

async def get_concurrent_leaves(team_id: str, start_date: date, end_date: date, exclude_request_id: str, db) -> int:
    """Count how many team members will be on leave during this period"""
    start_datetime = datetime.combine(start_date, datetime.min.time())
    end_datetime = datetime.combine(end_date, datetime.max.time())
    
    # Find all approved leaves that overlap with this date range
    count = await db.leave_requests.count_documents({
        "_id": {"$ne": ObjectId(exclude_request_id)},
        "status": "approved",
        "$or": [
            {
                "start_date": {"$lte": end_date},
                "end_date": {"$gte": start_date}
            }
        ]
    })
    
    return count

async def calculate_team_capacity_impact(team_id: str, start_date: date, end_date: date, exclude_request_id: str, db) -> str:
    """Calculate impact on team capacity"""
    total_members = await get_team_member_count(team_id, db)
    concurrent_leaves = await get_concurrent_leaves(team_id, start_date, end_date, exclude_request_id, db)
    
    if total_members == 0:
        return "Unknown - Team has no members"
    
    # Including this new leave
    total_on_leave = concurrent_leaves + 1
    percentage_impact = (total_on_leave / total_members) * 100
    
    if percentage_impact >= 50:
        return f"HIGH IMPACT: {total_on_leave}/{total_members} members on leave ({percentage_impact:.0f}%)"
    elif percentage_impact >= 25:
        return f"MEDIUM IMPACT: {total_on_leave}/{total_members} members on leave ({percentage_impact:.0f}%)"
    else:
        return f"LOW IMPACT: {total_on_leave}/{total_members} members on leave ({percentage_impact:.0f}%)"

# ============= LEAVE REQUEST REVIEW =============

@router.get("/pending-requests", response_model=List[LeaveRequestResponse])
async def get_pending_leave_requests(
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """Get all leave requests pending Team Lead review"""
    
    requests = await db.leave_requests.find({
        "team_lead_id": str(current_user["_id"]),
        "status": "pending_team_lead"
    }).sort("created_at", 1).to_list(length=None)  # Oldest first
    
    result = []
    for req in requests:
        employee = await get_user_details(req["employee_id"], db)
        
        # Calculate days until leave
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
            team_lead_name=current_user["full_name"],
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
async def get_all_team_leave_requests(
    status_filter: Optional[str] = None,
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """Get all leave requests for Team Lead's team members"""
    
    query = {"team_lead_id": str(current_user["_id"])}
    
    if status_filter:
        query["status"] = status_filter
    
    requests = await db.leave_requests.find(query).sort("created_at", -1).to_list(length=None)
    
    result = []
    for req in requests:
        employee = await get_user_details(req["employee_id"], db)
        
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
            decided_by_name = decider["full_name"] if decider else "CEO"
        
        result.append(LeaveRequestResponse(
            id=str(req["_id"]),
            employee_id=req["employee_id"],
            employee_name=employee["full_name"] if employee else "Unknown",
            team_lead_id=req["team_lead_id"],
            team_lead_name=current_user["full_name"],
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
    current_user: dict = Depends(get_current_team_lead),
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
    
    # Verify Team Lead has access
    if request["team_lead_id"] != str(current_user["_id"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to view this request"
        )
    
    # Get employee details
    employee = await get_user_details(request["employee_id"], db)
    employee_details = None
    if employee:
        employee_details = {
            "id": str(employee["_id"]),
            "email": employee["email"],
            "full_name": employee["full_name"],
            "role": employee["role"]
        }
    
    # Get CEO details if decided
    ceo_details = None
    decided_by_name = None
    if request.get("decided_by"):
        ceo = await get_user_details(request["decided_by"], db)
        decided_by_name = ceo["full_name"] if ceo else "CEO"
        if ceo:
            ceo_details = {
                "id": str(ceo["_id"]),
                "email": ceo["email"],
                "full_name": ceo["full_name"]
            }
    
    # Calculate team capacity impact if not already calculated
    team_capacity_impact = request.get("team_capacity_impact")
    if not team_capacity_impact and employee:
        team_id = employee.get("team_id")
        if team_id:
            team_capacity_impact = await calculate_team_capacity_impact(
                team_id, 
                request["start_date"], 
                request["end_date"],
                request_id,
                db
            )
    
    days_until_leave = None
    is_past = False
    today = datetime.combine(date.today(), datetime.min.time())
    if request["start_date"] >= today:
        days_until_leave = (request["start_date"] - date.today()).days
    else:
        is_past = True
    
    return LeaveRequestDetailResponse(
        id=str(request["_id"]),
        employee_id=request["employee_id"],
        employee_name=employee["full_name"] if employee else "Unknown",
        team_lead_id=request["team_lead_id"],
        team_lead_name=current_user["full_name"],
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
        team_capacity_impact=team_capacity_impact,
        conflicting_tasks=request.get("conflicting_tasks"),
        created_at=request["created_at"],
        updated_at=request.get("updated_at"),
        approved_at=request.get("approved_at"),
        is_past=is_past,
        days_until_leave=days_until_leave,
        employee_details=employee_details,
        team_lead_details={
            "id": str(current_user["_id"]),
            "email": current_user["email"],
            "full_name": current_user["full_name"]
        },
        ceo_details=ceo_details
    )

@router.patch("/requests/{request_id}/recommend", response_model=LeaveRequestDetailResponse)
async def recommend_leave_request(
    request_id: str,
    recommendation_data: TeamLeadRecommendation,
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """
    Team Lead provides recommendation (approve/reject) and forwards to CEO
    This is the key step where TL reviews team capacity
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
    
    # Verify Team Lead has access
    if request["team_lead_id"] != str(current_user["_id"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to review this request"
        )
    
    # Must be in pending_team_lead status
    if request["status"] != "pending_team_lead":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Request must be in 'pending_team_lead' status. Current status: {request['status']}"
        )
    
    # Calculate team capacity impact
    employee = await get_user_details(request["employee_id"], db)
    team_capacity_impact = "Unknown"
    if employee and employee.get("team_id"):
        team_capacity_impact = await calculate_team_capacity_impact(
            employee["team_id"],
            request["start_date"],
            request["end_date"],
            request_id,
            db
        )
    
    # Update request with recommendation
    update_data = {
        "team_lead_recommendation": recommendation_data.recommendation,
        "team_lead_notes": recommendation_data.notes,
        "team_lead_reviewed_at": now_ist(),
        "team_capacity_impact": team_capacity_impact,
        "status": "recommended",  # Move to next stage
        "updated_at": now_ist()
    }
    
    await db.leave_requests.update_one(
        {"_id": ObjectId(request_id)},
        {"$set": update_data}
    )
    
    # Get CEO (super_admin)
    ceo = await db.users.find_one({"role": "super_admin", "is_active": True})
    if not ceo:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No active CEO found in system"
        )
    
    # Notify CEO
    recommendation_text = "APPROVE" if recommendation_data.recommendation == "approve" else "REJECT"
    notification = {
        "from_user": str(current_user["_id"]),
        "to_user": str(ceo["_id"]),
        "content": f"Leave request forwarded by {current_user['full_name']}\nEmployee: {employee['full_name'] if employee else 'Unknown'}\nRecommendation: {recommendation_text}\nType: {request['leave_type'].title()}\nDates: {request['start_date']} to {request['end_date']}\nDays: {request['total_days']}\nTeam Impact: {team_capacity_impact}\nNotes: {recommendation_data.notes or 'None'}",
        "leave_request_id": request_id,
        "is_read": False,
        "created_at": now_ist()
    }
    await db.messages.insert_one(notification)
    
    # Notify employee that it's forwarded to CEO
    employee_notification = {
        "from_user": str(current_user["_id"]),
        "to_user": request["employee_id"],
        "content": f"Your leave request has been reviewed by Team Lead\nRecommendation: {recommendation_text}\nForwarded to CEO for final approval",
        "leave_request_id": request_id,
        "is_read": False,
        "created_at": now_ist()
    }
    await db.messages.insert_one(employee_notification)
    
    # Create audit log
    await db.audit_logs.insert_one({
        "action_type": "leave_request_recommended",
        "performed_by": str(current_user["_id"]),
        "user_role": current_user["role"],
        "details": {
            "leave_request_id": request_id,
            "recommendation": recommendation_data.recommendation,
            "team_capacity_impact": team_capacity_impact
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
        team_lead_name=current_user["full_name"],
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
        decided_by_name=None,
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
            "id": str(current_user["_id"]),
            "email": current_user["email"],
            "full_name": current_user["full_name"]
        },
        ceo_details=None
    )

@router.get("/team-schedule", response_model=List[LeaveRequestResponse])
async def get_team_leave_schedule(
    start_date: Optional[date] = None,
    end_date: Optional[date] = None,
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """Get approved leave schedule for team (for capacity planning)"""
    
    # Default to current month if no dates provided
    if not start_date:
        start_date = date.today()
    if not end_date:
        from datetime import timedelta
        end_date = start_date + timedelta(days=30)
    
    # Find all approved leaves for team members
    requests = await db.leave_requests.find({
        "team_lead_id": str(current_user["_id"]),
        "status": "approved",
        "$or": [
            {
                "start_date": {"$lte": end_date},
                "end_date": {"$gte": start_date}
            }
        ]
    }).sort("start_date", 1).to_list(length=None)
    
    result = []
    for req in requests:
        employee = await get_user_details(req["employee_id"], db)
        
        result.append(LeaveRequestResponse(
            id=str(req["_id"]),
            employee_id=req["employee_id"],
            employee_name=employee["full_name"] if employee else "Unknown",
            team_lead_id=req["team_lead_id"],
            team_lead_name=current_user["full_name"],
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
            decided_by_name="CEO",
            team_capacity_impact=req.get("team_capacity_impact"),
            conflicting_tasks=req.get("conflicting_tasks"),
            created_at=req["created_at"],
            updated_at=req.get("updated_at"),
            approved_at=req.get("approved_at")
        ))
    
    return result

@router.get("/team-members-balance", response_model=List[dict])
async def get_team_members_leave_balance(
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """Get leave balances for all team members (for planning)"""
    
    # Get team members
    teams = await db.teams.find({
        "team_lead_id": str(current_user["_id"]),
        "is_active": True
    }).to_list(length=None)
    
    if not teams:
        return []
    
    all_members = []
    for team in teams:
        all_members.extend(team.get("members", []))
    
    # Get balances
    year = now_ist().year
    result = []
    
    for member_id in all_members:
        member = await get_user_details(member_id, db)
        if not member:
            continue
        
        balance = await db.leave_balances.find_one({
            "user_id": member_id,
            "year": year
        })
        
        if balance:
            result.append({
                "employee_id": member_id,
                "employee_name": member["full_name"],
                "vacation_remaining": balance["vacation_remaining"],
                "sick_remaining": balance["sick_remaining"],
                "personal_remaining": balance["personal_remaining"],
                "emergency_used": balance["emergency_used"]
            })
    
    return result



# ============= TEAM LEAD PERSONAL LEAVE MANAGEMENT =============

@router.get("/my-balance", response_model=LeaveBalanceResponse)
async def get_my_leave_balance(
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """
    Get Team Lead's own leave balance
    
    **Summary:** Retrieve personal leave balance for logged-in Team Lead
    
    **Description:**
    - Returns current year's leave balance
    - Shows remaining days for each leave type
    - Creates balance if doesn't exist for current year
    - Used for TL's own leave application
    
    **Authorization:** Team Lead role required
    
    **Response Body:**
    ```json
    {
        "user_id": "string",
        "year": 2024,
        "vacation_total": 15,
        "vacation_used": 3,
        "vacation_remaining": 12,
        "sick_total": 10,
        "sick_used": 0,
        "sick_remaining": 10,
        "personal_total": 5,
        "personal_used": 1,
        "personal_remaining": 4,
        "emergency_total": 3,
        "emergency_used": 0
    }
    ```
    
    **Error Responses:**
    - 401: Unauthorized (invalid/expired token)
    - 403: Forbidden (user is not a Team Lead)
    - 500: Internal server error
    """
    
    try:
        year = now_ist().year
        user_id = str(current_user["_id"])
        
        # Get or create balance for current year
        balance = await db.leave_balances.find_one({
            "user_id": user_id,
            "year": year
        })
        
        if not balance:
            # Create initial balance for Team Lead
            # Team Leads typically get same allocation as employees
            new_balance = {
                "user_id": user_id,
                "year": year,
                "vacation_total": 15,
                "vacation_used": 0,
                "vacation_remaining": 15,
                "sick_total": 10,
                "sick_used": 0,
                "sick_remaining": 10,
                "personal_total": 5,
                "personal_used": 0,
                "personal_remaining": 5,
                "emergency_used": 0,
                "created_at": now_ist(),
                "updated_at": None
            }
            
            await db.leave_balances.insert_one(new_balance)
            balance = new_balance
        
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
        
    except Exception as e:
        # Log error for debugging
        print(f"[ERROR] Failed to get leave balance for TL {current_user['_id']}: {str(e)}")
        
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve leave balance. Please try again later."
        )





@router.get("/my-history", response_model=List[LeaveRequestResponse])
async def get_my_leave_history(
    status_filter: Optional[str] = None,
    year: Optional[int] = None,
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """
    Get Team Lead's own leave history
    
    **Summary:** Retrieve personal leave request history for logged-in Team Lead
    
    **Description:**
    - Returns all leave requests created by this Team Lead
    - Can filter by status and year
    - Shows complete approval workflow
    - Includes CEO decisions
    
    **Authorization:** Team Lead role required
    
    **Query Parameters:**
    - status_filter: Optional[str] - Filter by status (pending_team_lead, recommended, approved, rejected)
    - year: Optional[int] - Filter by year (default: current year)
    
    **Response Body:**
    ```json
    [
        {
            "id": "string",
            "employee_id": "string",
            "employee_name": "string",
            "leave_type": "vacation",
            "start_date": "2024-01-01",
            "end_date": "2024-01-05",
            "total_days": 5,
            "status": "approved",
            "created_at": "2023-12-15T10:00:00Z"
        }
    ]
    ```
    
    **Error Responses:**
    - 401: Unauthorized (invalid/expired token)
    - 403: Forbidden (user is not a Team Lead)
    - 500: Internal server error
    """
    
    try:
        # Query for Team Lead's own leave requests
        query = {"employee_id": str(current_user["_id"])}
        
        if status_filter:
            query["status"] = status_filter
        
        if year:
            # Filter by year of start_date
            start_of_year = datetime(year, 1, 1).date()
            end_of_year = datetime(year, 12, 31).date()
            query["start_date"] = {"$gte": start_of_year, "$lte": end_of_year}
        
        requests = await db.leave_requests.find(query).sort("created_at", -1).to_list(length=None)
        
        result = []
        for req in requests:
            # Get team lead details (who reviewed)
            team_lead = None
            team_lead_name = "Pending"
            if req.get("team_lead_id"):
                team_lead = await get_user_details(req["team_lead_id"], db)
                team_lead_name = team_lead["full_name"] if team_lead else "Team Lead"
            
            # Get CEO details (who decided)
            decided_by_name = None
            if req.get("decided_by"):
                decider = await get_user_details(req["decided_by"], db)
                decided_by_name = decider["full_name"] if decider else "CEO"
            
            # Calculate days until leave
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
                employee_name=current_user["full_name"],
                team_lead_id=req.get("team_lead_id"),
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
        
        return result
        
    except Exception as e:
        # Log error for debugging
        print(f"[ERROR] Failed to get leave history for TL {current_user['_id']}: {str(e)}")
        
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve leave history. Please try again later."
        )





@router.post("/apply", response_model=LeaveRequestResponse, status_code=status.HTTP_201_CREATED)
async def apply_for_leave_as_team_lead(
    leave_data: dict,
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """
    Team Lead applies for leave
    
    **Summary:** Create leave request for Team Lead (goes directly to CEO)
    
    **Description:**
    - Team Leads apply for their own leave
    - Request goes directly to CEO for approval
    - No team lead review needed (they are the team lead!)
    - Validates leave balance before creating request
    
    **Authorization:** Team Lead role required
    
    **Request Body:**
    ```json
    {
        "leave_type": "vacation",
        "start_date": "2024-01-01",
        "end_date": "2024-01-05",
        "reason": "Family vacation"
    }
    ```
    
    **Response:** LeaveRequestResponse object
    
    **Error Responses:**
    - 400: Invalid data or insufficient leave balance
    - 401: Unauthorized
    - 403: Forbidden
    - 500: Internal server error
    """
    
    try:
        # Parse dates
        start_date = parse_ist_datetime(leave_data["start_date"]).date()
        end_date = parse_ist_datetime(leave_data["end_date"]).date()
        leave_type = leave_data["leave_type"]
        reason = leave_data["reason"]
        
        # Calculate total days
        total_days = (end_date - start_date).days + 1
        
        if total_days <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="End date must be after start date"
            )
        
        # Check leave balance for non-emergency leaves
        if leave_type != "emergency":
            year = now_ist().year
            balance = await db.leave_balances.find_one({
                "user_id": str(current_user["_id"]),
                "year": year
            })
            
            if not balance:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Leave balance not found. Contact administrator."
                )
            
            balance_field = f"{leave_type}_remaining"
            remaining = balance.get(balance_field, 0)
            
            if remaining < total_days:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Insufficient {leave_type} leave balance. Remaining: {remaining} days, Requested: {total_days} days"
                )
        
        # Get CEO for direct approval
        ceo = await db.users.find_one({"role": "super_admin", "is_active": True})
        if not ceo:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="No active CEO found in system"
            )
        
        # Create leave request (goes directly to CEO)
        new_request = {
            "employee_id": str(current_user["_id"]),
            "team_lead_id": str(ceo["_id"]),  # CEO acts as "team lead" for TLs
            "leave_type": leave_type,
            "start_date": datetime.combine(start_date, datetime.min.time()),
            "end_date": datetime.combine(end_date, datetime.max.time()),
            "total_days": total_days,
            "reason": reason,
            "status": "recommended",  # Skip team lead review, go straight to CEO
            "team_lead_recommendation": "approve",  # Auto-recommend for TL
            "team_lead_notes": "Team Lead self-application - forwarded to CEO",
            "team_lead_reviewed_at": now_ist(),
            "created_at": now_ist(),
            "updated_at": None,
            "ceo_decision": None,
            "ceo_notes": None,
            "ceo_decided_at": None,
            "decided_by": None,
            "approved_at": None
        }
        
        result = await db.leave_requests.insert_one(new_request)
        request_id = str(result.inserted_id)
        
        # Notify CEO
        notification = {
            "from_user": str(current_user["_id"]),
            "to_user": str(ceo["_id"]),
            "content": f"Leave request from Team Lead: {current_user['full_name']}\nType: {leave_type.title()}\nDates: {start_date} to {end_date}\nDays: {total_days}\nReason: {reason}",
            "leave_request_id": request_id,
            "is_read": False,
            "created_at": now_ist()
        }
        await db.messages.insert_one(notification)
        
        # Create audit log
        await db.audit_logs.insert_one({
            "action_type": "leave_request_created",
            "performed_by": str(current_user["_id"]),
            "user_role": current_user["role"],
            "details": {
                "leave_request_id": request_id,
                "leave_type": leave_type,
                "total_days": total_days,
                "is_team_lead": True
            },
            "timestamp": now_ist()
        })
        
        return LeaveRequestResponse(
            id=request_id,
            employee_id=new_request["employee_id"],
            employee_name=current_user["full_name"],
            team_lead_id=new_request["team_lead_id"],
            team_lead_name="CEO",
            leave_type=new_request["leave_type"],
            start_date=new_request["start_date"].date(),
            end_date=new_request["end_date"].date(),
            total_days=new_request["total_days"],
            reason=new_request["reason"],
            status=new_request["status"],
            team_lead_recommendation=new_request.get("team_lead_recommendation"),
            team_lead_notes=new_request.get("team_lead_notes"),
            team_lead_reviewed_at=new_request.get("team_lead_reviewed_at"),
            ceo_decision=new_request.get("ceo_decision"),
            ceo_notes=new_request.get("ceo_notes"),
            ceo_decided_at=new_request.get("ceo_decided_at"),
            decided_by_name=None,
            team_capacity_impact=None,
            conflicting_tasks=None,
            created_at=new_request["created_at"],
            updated_at=new_request.get("updated_at"),
            approved_at=new_request.get("approved_at")
        )
        
    except HTTPException:
        raise
    except Exception as e:
        # Log error for debugging
        print(f"[ERROR] Failed to create leave request for TL {current_user['_id']}: {str(e)}")
        
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create leave request. Please try again later."
        )