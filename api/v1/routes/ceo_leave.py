# Backend/api/v1/routes/ceo_leave.py

from fastapi import APIRouter, Depends, HTTPException, status, Query
from api.v1.deps import get_current_super_admin, get_database
from schemas.leave_request import (
    LeaveRequestResponse, LeaveRequestDetailResponse, 
    CEODecision, LeaveBalanceResponse, LeaveBalanceUpdate
)
from bson import ObjectId
from typing import List, Optional
from datetime import datetime, date
from utils.timezone import now_ist, get_ist_date_string, parse_ist_datetime
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/ceo/leave", tags=["CEO - Leave Management"])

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

@router.get(
    "/pending-approval",
    response_model=List[LeaveRequestResponse],
    summary="Get Pending Leave Approvals",
    description="Get all leave requests pending CEO final approval"
)
async def get_leave_requests_pending_ceo_approval(
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Get leave requests pending CEO approval**
    
    Returns all leave requests that have been recommended by team leads
    and are awaiting final CEO decision.
    
    **Access Control:**
    - **CEO Only:** View all pending approval requests
    
    **Response:**
    ```json
    [
        {
            "id": "507f1f77bcf86cd799439011",
            "employee_id": "507f191e810c19729de860ea",
            "employee_name": "John Doe",
            "team_lead_id": "507f191e810c19729de860eb",
            "team_lead_name": "Jane Smith",
            "leave_type": "vacation",
            "start_date": "2024-02-15",
            "end_date": "2024-02-19",
            "total_days": 5,
            "reason": "Family vacation",
            "status": "recommended",
            "team_lead_recommendation": "approved",
            "team_lead_notes": "Team capacity is sufficient",
            "is_past": false,
            "days_until_leave": 30
        }
    ]
    ```
    
    **Error Responses:**
    - 401: Unauthorized
    - 403: User is not CEO
    - 500: Failed to fetch pending approvals
    """
    try:
        requests = await db.leave_requests.find({
            "status": "recommended"
        }).sort("created_at", 1).to_list(length=None)
        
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
        
        logger.info(f"[CEO_LEAVE] Retrieved {len(result)} pending approvals")
        return result
        
    except Exception as e:
        logger.error(f"[CEO_LEAVE] Error fetching pending approvals: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve pending leave approvals. Please try again later."
        )


@router.get(
    "/all-requests",
    response_model=List[LeaveRequestResponse],
    summary="Get All Leave Requests",
    description="Get all leave requests with optional filtering"
)
async def get_all_leave_requests(
    status_filter: Optional[str] = Query(None, description="Filter by status"),
    employee_id: Optional[str] = Query(None, description="Filter by employee ID"),
    team_lead_id: Optional[str] = Query(None, description="Filter by team lead ID"),
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Get all leave requests in the system**
    
    CEO can view all leave requests across the organization with filtering options.
    
    **Access Control:**
    - **CEO Only:** View all leave requests
    
    **Query Parameters:**
    - status_filter: Filter by status (pending, recommended, approved, rejected)
    - employee_id: Filter by specific employee
    - team_lead_id: Filter by specific team lead
    
    **Response:**
    ```json
    [
        {
            "id": "507f1f77bcf86cd799439011",
            "employee_name": "John Doe",
            "team_lead_name": "Jane Smith",
            "leave_type": "vacation",
            "start_date": "2024-01-15",
            "end_date": "2024-01-19",
            "total_days": 5,
            "status": "approved",
            "ceo_decision": "approved",
            "decided_by_name": "CEO Name"
        }
    ]
    ```
    
    **Error Responses:**
    - 401: Unauthorized
    - 403: User is not CEO
    - 500: Failed to fetch leave requests
    """
    try:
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
        
        logger.info(f"[CEO_LEAVE] Retrieved {len(result)} leave requests")
        return result
        
    except Exception as e:
        logger.error(f"[CEO_LEAVE] Error fetching all requests: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve leave requests. Please try again later."
        )


@router.get(
    "/requests/{request_id}",
    response_model=LeaveRequestDetailResponse,
    summary="Get Leave Request Details",
    description="Get detailed information for a specific leave request"
)
async def get_leave_request_details(
    request_id: str,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Get detailed leave request information**
    
    Returns complete details including employee, team lead, and approval history.
    
    **Access Control:**
    - **CEO Only:** View any leave request details
    
    **Path Parameters:**
    - request_id: Leave request ID
    
    **Response:**
    ```json
    {
        "id": "507f1f77bcf86cd799439011",
        "employee_name": "John Doe",
        "team_lead_name": "Jane Smith",
        "leave_type": "vacation",
        "start_date": "2024-01-15",
        "end_date": "2024-01-19",
        "total_days": 5,
        "status": "recommended",
        "employee_details": {
            "id": "507f191e810c19729de860ea",
            "email": "john@example.com",
            "full_name": "John Doe"
        },
        "team_lead_details": {...},
        "ceo_details": {...}
    }
    ```
    
    **Error Responses:**
    - 400: Invalid request ID
    - 401: Unauthorized
    - 404: Leave request not found
    - 500: Failed to fetch request details
    """
    try:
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
        
        logger.info(f"[CEO_LEAVE] Retrieved details for request {request_id}")
        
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
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CEO_LEAVE] Error fetching request details: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve leave request details. Please try again later."
        )


@router.patch(
    "/requests/{request_id}/decide",
    response_model=LeaveRequestDetailResponse,
    summary="Make Final Decision on Leave Request",
    description="CEO makes final approval or rejection decision"
)
async def make_final_decision(
    request_id: str,
    decision_data: CEODecision,
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **CEO makes final decision on leave request**
    
    This is the final step in leave approval workflow. Approving deducts
    from leave balance and sends notifications.
    
    **Access Control:**
    - **CEO Only:** Make final leave decisions
    
    **Path Parameters:**
    - request_id: Leave request ID
    
    **Request Body:**
    ```json
    {
        "decision": "approved",
        "notes": "Approved. Ensure handover is completed."
    }
    ```
    
    **Decision Values:**
    - approved: Approve the leave request
    - rejected: Reject the leave request
    
    **Response:**
    ```json
    {
        "id": "507f1f77bcf86cd799439011",
        "status": "approved",
        "ceo_decision": "approved",
        "ceo_notes": "Approved. Ensure handover is completed.",
        "ceo_decided_at": "2024-01-15T10:30:00+05:30"
    }
    ```
    
    **Side Effects:**
    - Deducts leave balance (if approved)
    - Sends notifications to employee and team lead
    - Creates audit log entry
    
    **Error Responses:**
    - 400: Invalid request ID or status
    - 401: Unauthorized
    - 404: Leave request not found
    - 500: Failed to process decision
    """
    try:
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
        
        logger.info(f"[CEO_LEAVE] Decision '{decision_data.decision}' made for request {request_id}")
        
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
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CEO_LEAVE] Error making decision: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to process decision. Please try again later."
        )


# ============= LEAVE BALANCE MANAGEMENT =============

@router.get(
    "/balances/all",
    response_model=List[dict],
    summary="Get All Employee Leave Balances",
    description="Get leave balances for all employees"
)
async def get_all_employee_leave_balances(
    year: Optional[int] = Query(None, description="Year (defaults to current year)"),
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Get leave balances for all employees**
    
    Returns complete leave balance information for entire organization.
    
    **Access Control:**
    - **CEO Only:** View all employee balances
    
    **Query Parameters:**
    - year: Year to retrieve (optional, defaults to current year)
    
    **Response:**
    ```json
    [
        {
            "employee_id": "507f191e810c19729de860ea",
            "employee_name": "John Doe",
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
    ]
    ```
    
    **Error Responses:**
    - 401: Unauthorized
    - 403: User is not CEO
    - 500: Failed to fetch balances
    """
    try:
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
        
        logger.info(f"[CEO_LEAVE] Retrieved {len(result)} employee balances")
        return result
        
    except Exception as e:
        logger.error(f"[CEO_LEAVE] Error fetching all balances: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve leave balances. Please try again later."
        )


@router.get(
    "/balances/{user_id}",
    response_model=LeaveBalanceResponse,
    summary="Get Employee Leave Balance",
    description="Get leave balance for specific employee"
)
async def get_employee_leave_balance(
    user_id: str,
    year: Optional[int] = Query(None, description="Year (defaults to current year)"),
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Get leave balance for specific employee**
    
    Returns detailed balance information including total, used, and remaining days.
    Creates default balance if none exists.
    
    **Access Control:**
    - **CEO Only:** View any employee's balance
    
    **Path Parameters:**
    - user_id: Employee user ID
    
    **Query Parameters:**
    - year: Year to retrieve (optional, defaults to current year)
    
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
        "emergency_used": 0.0,
        "created_at": "2024-01-01T00:00:00+05:30",
        "updated_at": "2024-01-15T10:30:00+05:30"
    }
    ```
    
    **Error Responses:**
    - 401: Unauthorized
    - 403: User is not CEO
    - 404: User not found
    - 500: Failed to fetch balance
    """
    try:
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
            logger.info(f"[CEO_LEAVE] Created default balance for user {user_id}")
        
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
        logger.error(f"[CEO_LEAVE] Error fetching employee balance: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve employee balance. Please try again later."
        )


@router.patch(
    "/balances/{user_id}",
    response_model=LeaveBalanceResponse,
    summary="Update Employee Leave Balance",
    description="Update leave balance allocations for employee"
)
async def update_employee_leave_balance(
    user_id: str,
    balance_data: LeaveBalanceUpdate,
    year: Optional[int] = Query(None, description="Year (defaults to current year)"),
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Update employee leave balance allocations**
    
    Allows CEO to adjust leave balance totals. Remaining days are
    automatically recalculated.
    
    **Access Control:**
    - **CEO Only:** Modify employee balances
    
    **Path Parameters:**
    - user_id: Employee user ID
    
    **Query Parameters:**
    - year: Year to update (optional, defaults to current year)
    
    **Request Body:**
    ```json
    {
        "vacation_total": 25.0,
        "sick_total": 12.0,
        "personal_total": 7.0
    }
    ```
    
    **Response:**
    ```json
    {
        "user_id": "507f191e810c19729de860ea",
        "year": 2024,
        "vacation_total": 25.0,
        "vacation_used": 5.0,
        "vacation_remaining": 20.0,
        "sick_total": 12.0,
        "sick_used": 2.0,
        "sick_remaining": 10.0
    }
    ```
    
    **Side Effects:**
    - Remaining days recalculated automatically
    - Audit log entry created
    
    **Error Responses:**
    - 401: Unauthorized
    - 403: User is not CEO
    - 404: Balance not found
    - 500: Failed to update balance
    """
    try:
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
            
            logger.info(f"[CEO_LEAVE] Updated balance for user {user_id}")
        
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
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[CEO_LEAVE] Error updating balance: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update leave balance. Please try again later."
        )


@router.get(
    "/dashboard/overview",
    summary="Get Leave Dashboard Overview",
    description="Get leave management statistics and metrics"
)
async def get_leave_dashboard_overview(
    current_user: dict = Depends(get_current_super_admin),
    db = Depends(get_database)
):
    """
    **Get leave management dashboard overview**
    
    Provides key metrics for CEO dashboard including pending approvals,
    current leaves, and approval statistics.
    
    **Access Control:**
    - **CEO Only:** Organization-wide statistics
    
    **Response:**
    ```json
    {
        "pending_ceo_approval": 5,
        "current_leaves": 8,
        "upcoming_leaves": 12,
        "total_requests_this_year": 150,
        "approved_this_year": 130,
        "rejected_this_year": 15,
        "approval_rate": 86.67
    }
    ```
    
    **Metrics:**
    - pending_ceo_approval: Requests awaiting CEO decision
    - current_leaves: Employees on leave today
    - upcoming_leaves: Approved future leaves
    - approval_rate: Percentage of approved requests
    
    **Error Responses:**
    - 401: Unauthorized
    - 403: User is not CEO
    - 500: Failed to fetch overview
    """
    try:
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
        
        logger.info(f"[CEO_LEAVE] Generated dashboard overview")
        
        return {
            "pending_ceo_approval": pending_count,
            "current_leaves": current_leaves,
            "upcoming_leaves": upcoming_leaves,
            "total_requests_this_year": total_requests_this_year,
            "approved_this_year": approved_this_year,
            "rejected_this_year": rejected_this_year,
            "approval_rate": round(approval_rate, 2)
        }
        
    except Exception as e:
        logger.error(f"[CEO_LEAVE] Error generating overview: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate dashboard overview. Please try again later."
        )