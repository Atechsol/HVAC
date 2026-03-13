# Backend/api/v1/routes/team_lead_leave.py

from fastapi import APIRouter, Depends, HTTPException, status, Query
from api.v1.deps import get_current_team_lead, get_database
from schemas.leave_request import (
    LeaveRequestResponse, LeaveRequestDetailResponse, 
    TeamLeadRecommendation, LeaveBalanceResponse
)
from bson import ObjectId
from typing import List, Optional
from datetime import datetime, date, timedelta
from utils.timezone import now_ist, parse_ist_datetime
from services.team_lead_service import TeamLeadService
from services.leave_balance_service import LeaveBalanceService
from services.leave_request_service import LeaveRequestService
from repositories.user_repository import UserRepository
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/team-lead/leave", tags=["Team Lead - Leave Management"])


# ============= LEAVE REQUEST REVIEW =============

@router.get(
    "/pending-requests",
    response_model=List[LeaveRequestResponse],
    summary="Get Pending Leave Requests",
    description="Get all leave requests pending Team Lead review"
)
async def get_pending_leave_requests(
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """
    **Get leave requests pending Team Lead review**
    
    Returns all leave requests from team members awaiting Team Lead's recommendation.
    
    **Access Control:**
    - **Team Lead:** View requests from their team members
    
    **Response:**
    ```json
    [
        {
            "id": "507f1f77bcf86cd799439011",
            "employee_name": "John Doe",
            "leave_type": "vacation",
            "start_date": "2024-02-15",
            "end_date": "2024-02-19",
            "total_days": 5,
            "status": "pending_team_lead",
            "conflicting_tasks": 2,
            "days_until_leave": 30
        }
    ]
    ```
    
    **Error Responses:**
    - 401: Unauthorized
    - 403: User is not Team Lead
    - 500: Failed to fetch requests
    """
    try:
        user_repo = UserRepository(db)
        
        requests = await db.leave_requests.find({
            "team_lead_id": str(current_user["_id"]),
            "status": "pending_team_lead"
        }).sort("created_at", 1).to_list(length=None)
        
        result = []
        for req in requests:
            employee = await user_repo.get_user_by_id(req["employee_id"])
            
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
                employee_name=employee.get("full_name") if employee else "Unknown",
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
        
        logger.info(f"[TEAM_LEAD_LEAVE] Retrieved {len(result)} pending requests for TL {current_user['_id']}")
        return result
        
    except Exception as e:
        logger.error(f"[TEAM_LEAD_LEAVE] Error fetching pending requests: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve pending leave requests. Please try again later."
        )


@router.get(
    "/all-requests",
    response_model=List[LeaveRequestResponse],
    summary="Get All Team Leave Requests",
    description="Get all leave requests for Team Lead's team members"
)
async def get_all_team_leave_requests(
    status_filter: Optional[str] = Query(None, description="Filter by status"),
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """
    **Get all leave requests for team members**
    
    Returns complete history of leave requests from team members managed by this Team Lead.
    
    **Access Control:**
    - **Team Lead:** View all requests from their team
    
    **Query Parameters:**
    - status_filter: Filter by status (pending_team_lead, recommended, approved, rejected)
    
    **Response:**
    ```json
    [
        {
            "id": "507f1f77bcf86cd799439011",
            "employee_name": "John Doe",
            "leave_type": "vacation",
            "start_date": "2024-02-15",
            "end_date": "2024-02-19",
            "total_days": 5,
            "status": "approved",
            "team_capacity_impact": "LOW IMPACT: 1/10 members on leave (10%)"
        }
    ]
    ```
    
    **Error Responses:**
    - 401: Unauthorized
    - 403: User is not Team Lead
    - 500: Failed to fetch requests
    """
    try:
        user_repo = UserRepository(db)
        
        query = {"team_lead_id": str(current_user["_id"])}
        
        if status_filter:
            query["status"] = status_filter
        
        requests = await db.leave_requests.find(query).sort("created_at", -1).to_list(length=None)
        
        result = []
        for req in requests:
            employee = await user_repo.get_user_by_id(req["employee_id"])
            
            days_until_leave = None
            is_past = False
            today = datetime.combine(date.today(), datetime.min.time())
            if req["start_date"] >= today:
                days_until_leave = (req["start_date"] - today).days
            else:
                is_past = True
            
            decided_by_name = None
            if req.get("decided_by"):
                decider = await user_repo.get_user_by_id(req["decided_by"])
                decided_by_name = decider.get("full_name") if decider else "CEO"
            
            result.append(LeaveRequestResponse(
                id=str(req["_id"]),
                employee_id=req["employee_id"],
                employee_name=employee.get("full_name") if employee else "Unknown",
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
        
        logger.info(f"[TEAM_LEAD_LEAVE] Retrieved {len(result)} requests for TL {current_user['_id']}")
        return result
        
    except Exception as e:
        logger.error(f"[TEAM_LEAD_LEAVE] Error fetching all requests: {str(e)}")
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
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """
    **Get detailed leave request information**
    
    Returns complete details including employee info, team capacity impact, and approval history.
    
    **Access Control:**
    - **Team Lead:** View requests from their team only
    
    **Path Parameters:**
    - request_id: Leave request ID
    
    **Response:**
    ```json
    {
        "id": "507f1f77bcf86cd799439011",
        "employee_name": "John Doe",
        "leave_type": "vacation",
        "start_date": "2024-02-15",
        "end_date": "2024-02-19",
        "total_days": 5,
        "status": "pending_team_lead",
        "team_capacity_impact": "LOW IMPACT: 1/10 members on leave (10%)",
        "employee_details": {...},
        "team_lead_details": {...}
    }
    ```
    
    **Error Responses:**
    - 400: Invalid request ID
    - 403: Not authorized to view this request
    - 404: Request not found
    - 500: Failed to fetch details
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
        
        # Verify Team Lead has access
        if request["team_lead_id"] != str(current_user["_id"]):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to view this request"
            )
        
        user_repo = UserRepository(db)
        tl_service = TeamLeadService(db)
        
        # Get employee details
        employee = await user_repo.get_user_by_id(request["employee_id"])
        employee_details = None
        if employee:
            employee_details = {
                "id": str(employee["_id"]),
                "email": employee.get("email"),
                "full_name": employee.get("full_name"),
                "role": employee.get("role")
            }
        
        # Get CEO details if decided
        ceo_details = None
        decided_by_name = None
        if request.get("decided_by"):
            ceo = await user_repo.get_user_by_id(request["decided_by"])
            decided_by_name = ceo.get("full_name") if ceo else "CEO"
            if ceo:
                ceo_details = {
                    "id": str(ceo["_id"]),
                    "email": ceo.get("email"),
                    "full_name": ceo.get("full_name")
                }
        
        # Calculate team capacity impact if not already calculated
        team_capacity_impact = request.get("team_capacity_impact")
        if not team_capacity_impact and employee:
            team_id = employee.get("team_id")
            if team_id:
                team_capacity_impact = await tl_service.calculate_team_capacity_impact(
                    team_id,
                    request["start_date"].date() if isinstance(request["start_date"], datetime) else request["start_date"],
                    request["end_date"].date() if isinstance(request["end_date"], datetime) else request["end_date"],
                    request_id
                )
        
        days_until_leave = None
        is_past = False
        today = date.today()
        req_start = request["start_date"].date() if isinstance(request["start_date"], datetime) else request["start_date"]
        if req_start >= today:
            days_until_leave = (req_start - today).days
        else:
            is_past = True
        
        logger.info(f"[TEAM_LEAD_LEAVE] Retrieved details for request {request_id}")
        
        return LeaveRequestDetailResponse(
            id=str(request["_id"]),
            employee_id=request["employee_id"],
            employee_name=employee.get("full_name") if employee else "Unknown",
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
                "email": current_user.get("email"),
                "full_name": current_user.get("full_name")
            },
            ceo_details=ceo_details
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[TEAM_LEAD_LEAVE] Error fetching request details: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve leave request details. Please try again later."
        )


@router.patch(
    "/requests/{request_id}/recommend",
    response_model=LeaveRequestDetailResponse,
    summary="Recommend Leave Request",
    description="Team Lead provides recommendation and forwards to CEO"
)
async def recommend_leave_request(
    request_id: str,
    recommendation_data: TeamLeadRecommendation,
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """
    **Team Lead provides recommendation on leave request**
    
    Team Lead reviews team capacity and provides recommendation (approve/reject).
    Request is then forwarded to CEO for final decision.
    
    **Access Control:**
    - **Team Lead:** Review requests from their team
    
    **Path Parameters:**
    - request_id: Leave request ID
    
    **Request Body:**
    ```json
    {
        "recommendation": "approve",
        "notes": "Team capacity is sufficient. No critical tasks affected."
    }
    ```
    
    **Response:**
    ```json
    {
        "id": "507f1f77bcf86cd799439011",
        "status": "recommended",
        "team_lead_recommendation": "approve",
        "team_lead_notes": "Team capacity is sufficient",
        "team_capacity_impact": "LOW IMPACT: 1/10 members on leave (10%)"
    }
    ```
    
    **Side Effects:**
    - Status changed to "recommended"
    - Team capacity impact calculated and stored
    - Notification sent to CEO
    - Notification sent to employee
    - Audit log created
    
    **Error Responses:**
    - 400: Invalid request ID or status
    - 403: Not authorized
    - 404: Request not found
    - 500: Failed to process recommendation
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
        
        user_repo = UserRepository(db)
        tl_service = TeamLeadService(db)
        
        # Calculate team capacity impact
        employee = await user_repo.get_user_by_id(request["employee_id"])
        team_capacity_impact = "Unknown"
        if employee and employee.get("team_id"):
            team_capacity_impact = await tl_service.calculate_team_capacity_impact(
                employee["team_id"],
                request["start_date"].date() if isinstance(request["start_date"], datetime) else request["start_date"],
                request["end_date"].date() if isinstance(request["end_date"], datetime) else request["end_date"],
                request_id
            )
        
        # Update request with recommendation
        update_data = {
            "team_lead_recommendation": recommendation_data.recommendation,
            "team_lead_notes": recommendation_data.notes,
            "team_lead_reviewed_at": now_ist(),
            "team_capacity_impact": team_capacity_impact,
            "status": "recommended",
            "updated_at": now_ist()
        }
        
        await db.leave_requests.update_one(
            {"_id": ObjectId(request_id)},
            {"$set": update_data}
        )
        
        # Get CEO
        ceo = await tl_service.get_ceo_user()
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
            "content": f"Leave request forwarded by {current_user['full_name']}\nEmployee: {employee.get('full_name') if employee else 'Unknown'}\nRecommendation: {recommendation_text}\nType: {request['leave_type'].title()}\nDates: {request['start_date']} to {request['end_date']}\nDays: {request['total_days']}\nTeam Impact: {team_capacity_impact}\nNotes: {recommendation_data.notes or 'None'}",
            "leave_request_id": request_id,
            "is_read": False,
            "created_at": now_ist()
        }
        await db.messages.insert_one(notification)
        
        # Notify employee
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
        
        logger.info(f"[TEAM_LEAD_LEAVE] Request {request_id} recommended by TL {current_user['_id']}")
        
        # Get updated request
        updated_request = await db.leave_requests.find_one({"_id": ObjectId(request_id)})
        
        return LeaveRequestDetailResponse(
            id=str(updated_request["_id"]),
            employee_id=updated_request["employee_id"],
            employee_name=employee.get("full_name") if employee else "Unknown",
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
                "email": employee.get("email"),
                "full_name": employee.get("full_name")
            } if employee else None,
            team_lead_details={
                "id": str(current_user["_id"]),
                "email": current_user.get("email"),
                "full_name": current_user.get("full_name")
            },
            ceo_details=None
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"[TEAM_LEAD_LEAVE] Error processing recommendation: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to process recommendation. Please try again later."
        )


@router.get(
    "/team-schedule",
    response_model=List[LeaveRequestResponse],
    summary="Get Team Leave Schedule",
    description="Get approved leave schedule for team (capacity planning)"
)
async def get_team_leave_schedule(
    start_date: Optional[date] = Query(None, description="Start date (defaults to today)"),
    end_date: Optional[date] = Query(None, description="End date (defaults to 30 days from start)"),
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """
    **Get team leave schedule for capacity planning**
    
    Returns all approved leaves for team members in specified date range.
    
    **Access Control:**
    - **Team Lead:** View their team's approved leaves
    
    **Query Parameters:**
    - start_date: Start of date range (defaults to today)
    - end_date: End of date range (defaults to 30 days from start)
    
    **Response:**
    ```json
    [
        {
            "id": "507f1f77bcf86cd799439011",
            "employee_name": "John Doe",
            "leave_type": "vacation",
            "start_date": "2024-02-15",
            "end_date": "2024-02-19",
            "total_days": 5,
            "status": "approved"
        }
    ]
    ```
    
    **Use Cases:**
    - Plan team capacity
    - Avoid scheduling conflicts
    - View team availability
    
    **Error Responses:**
    - 401: Unauthorized
    - 403: User is not Team Lead
    - 500: Failed to fetch schedule
    """
    try:
        user_repo = UserRepository(db)
        
        # Default to current month if no dates provided
        if not start_date:
            start_date = date.today()
        if not end_date:
            end_date = start_date + timedelta(days=30)
        
        start_datetime = datetime.combine(start_date, datetime.min.time())
        end_datetime = datetime.combine(end_date, datetime.max.time())
        
        # Find all approved leaves for team members
        requests = await db.leave_requests.find({
            "team_lead_id": str(current_user["_id"]),
            "status": "approved",
            "$or": [
                {
                    "start_date": {"$lte": end_datetime},
                    "end_date": {"$gte": start_datetime}
                }
            ]
        }).sort("start_date", 1).to_list(length=None)
        
        result = []
        for req in requests:
            employee = await user_repo.get_user_by_id(req["employee_id"])
            
            result.append(LeaveRequestResponse(
                id=str(req["_id"]),
                employee_id=req["employee_id"],
                employee_name=employee.get("full_name") if employee else "Unknown",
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
        
        logger.info(f"[TEAM_LEAD_LEAVE] Retrieved {len(result)} scheduled leaves for TL {current_user['_id']}")
        return result
        
    except Exception as e:
        logger.error(f"[TEAM_LEAD_LEAVE] Error fetching team schedule: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve team schedule. Please try again later."
        )


@router.get(
    "/team-members-balance",
    response_model=List[dict],
    summary="Get Team Members Leave Balance",
    description="Get leave balances for all team members"
)
async def get_team_members_leave_balance(
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """
    **Get leave balances for all team members**
    
    Returns leave balance information for all team members under management.
    
    **Access Control:**
    - **Team Lead:** View their team members' balances
    
    **Response:**
    ```json
    [
        {
            "employee_id": "507f191e810c19729de860ea",
            "employee_name": "John Doe",
            "vacation_remaining": 15.0,
            "sick_remaining": 8.0,
            "personal_remaining": 4.0,
            "emergency_used": 0.0
        }
    ]
    ```
    
    **Use Cases:**
    - Monitor team leave usage
    - Plan team capacity
    - Identify employees with low balance
    
    **Error Responses:**
    - 401: Unauthorized
    - 403: User is not Team Lead
    - 500: Failed to fetch balances
    """
    try:
        user_repo = UserRepository(db)
        tl_service = TeamLeadService(db)
        
        # Get team members
        all_members = await tl_service.get_team_members_list(str(current_user["_id"]))
        
        if not all_members:
            return []
        
        # Get balances
        year = now_ist().year
        result = []
        
        for member_id in all_members:
            member = await user_repo.get_user_by_id(member_id)
            if not member:
                continue
            
            balance = await db.leave_balances.find_one({
                "user_id": member_id,
                "year": year
            })
            
            if balance:
                result.append({
                    "employee_id": member_id,
                    "employee_name": member.get("full_name"),
                    "vacation_remaining": balance["vacation_remaining"],
                    "sick_remaining": balance["sick_remaining"],
                    "personal_remaining": balance["personal_remaining"],
                    "emergency_used": balance["emergency_used"]
                })
        
        logger.info(f"[TEAM_LEAD_LEAVE] Retrieved balances for {len(result)} team members")
        return result
        
    except Exception as e:
        logger.error(f"[TEAM_LEAD_LEAVE] Error fetching team balances: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve team members' leave balances. Please try again later."
        )


# ============= TEAM LEAD PERSONAL LEAVE MANAGEMENT =============

@router.get(
    "/my-balance",
    response_model=LeaveBalanceResponse,
    summary="Get My Leave Balance",
    description="Get Team Lead's own leave balance"
)
async def get_my_leave_balance(
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """
    **Get Team Lead's own leave balance**
    
    Returns current year's leave balance for logged-in Team Lead.
    
    **Access Control:**
    - **Team Lead:** View their own balance
    
    **Response:**
    ```json
    {
        "user_id": "507f191e810c19729de860ea",
        "year": 2024,
        "vacation_total": 15.0,
        "vacation_used": 3.0,
        "vacation_remaining": 12.0,
        "sick_total": 10.0,
        "sick_used": 0.0,
        "sick_remaining": 10.0,
        "personal_total": 5.0,
        "personal_used": 1.0,
        "personal_remaining": 4.0,
        "emergency_used": 0.0
    }
    ```
    
    **Error Responses:**
    - 401: Unauthorized
    - 403: User is not Team Lead
    - 500: Failed to fetch balance
    """
    try:
        balance_service = LeaveBalanceService(db)
        year = now_ist().year
        user_id = str(current_user["_id"])
        
        # Get or create balance for current year
        balance = await balance_service.get_or_create_balance(user_id, year, "team_lead")
        
        logger.info(f"[TEAM_LEAD_LEAVE] Retrieved balance for TL {user_id}")
        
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
        logger.error(f"[TEAM_LEAD_LEAVE] Error fetching TL balance: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve leave balance. Please try again later."
        )


@router.get(
    "/my-history",
    response_model=List[LeaveRequestResponse],
    summary="Get My Leave History",
    description="Get Team Lead's own leave request history"
)
async def get_my_leave_history(
    status_filter: Optional[str] = Query(None, description="Filter by status"),
    year: Optional[int] = Query(None, description="Filter by year"),
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """
    **Get Team Lead's own leave history**
    
    Returns all leave requests created by this Team Lead.
    
    **Access Control:**
    - **Team Lead:** View their own leave history
    
    **Query Parameters:**
    - status_filter: Filter by status (pending_team_lead, recommended, approved, rejected)
    - year: Filter by year (defaults to current year)
    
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
            "ceo_decision": "approved"
        }
    ]
    ```
    
    **Error Responses:**
    - 401: Unauthorized
    - 403: User is not Team Lead
    - 500: Failed to fetch history
    """
    try:
        user_repo = UserRepository(db)
        
        # Query for Team Lead's own leave requests
        query = {"employee_id": str(current_user["_id"])}
        
        if status_filter:
            query["status"] = status_filter
        
        if year:
            # Filter by year of start_date
            start_of_year = datetime(year, 1, 1)
            end_of_year = datetime(year, 12, 31)
            query["start_date"] = {"$gte": start_of_year, "$lte": end_of_year}
        
        requests = await db.leave_requests.find(query).sort("created_at", -1).to_list(length=None)
        
        result = []
        for req in requests:
            # Get team lead details (who reviewed - usually CEO for TLs)
            team_lead = None
            team_lead_name = "Pending"
            if req.get("team_lead_id"):
                team_lead = await user_repo.get_user_by_id(req["team_lead_id"])
                team_lead_name = team_lead.get("full_name") if team_lead else "CEO"
            
            # Get CEO details (who decided)
            decided_by_name = None
            if req.get("decided_by"):
                decider = await user_repo.get_user_by_id(req["decided_by"])
                decided_by_name = decider.get("full_name") if decider else "CEO"
            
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
        
        logger.info(f"[TEAM_LEAD_LEAVE] Retrieved {len(result)} history records for TL {current_user['_id']}")
        return result
        
    except Exception as e:
        logger.error(f"[TEAM_LEAD_LEAVE] Error fetching TL history: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve leave history. Please try again later."
        )


@router.post(
    "/apply",
    response_model=LeaveRequestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Apply for Leave (Team Lead)",
    description="Team Lead applies for their own leave"
)
async def apply_for_leave_as_team_lead(
    leave_data: dict,
    current_user: dict = Depends(get_current_team_lead),
    db = Depends(get_database)
):
    """
    **Team Lead applies for their own leave**
    
    Team Lead's leave request goes directly to CEO for approval (skips team lead review).
    
    **Access Control:**
    - **Team Lead:** Apply for their own leave
    
    **Request Body:**
    ```json
    {
        "leave_type": "vacation",
        "start_date": "2024-02-15",
        "end_date": "2024-02-19",
        "reason": "Family vacation"
    }
    ```
    
    **Response:**
    ```json
    {
        "id": "507f1f77bcf86cd799439011",
        "employee_name": "John Doe (Team Lead)",
        "leave_type": "vacation",
        "start_date": "2024-02-15",
        "end_date": "2024-02-19",
        "total_days": 5,
        "status": "recommended",
        "team_lead_name": "CEO"
    }
    ```
    
    **Business Rules:**
    - Request goes directly to CEO
    - No team lead review needed
    - Validates leave balance
    - Auto-recommendation included
    
    **Error Responses:**
    - 400: Invalid data or insufficient balance
    - 401: Unauthorized
    - 500: Failed to create request
    """
    try:
        leave_service = LeaveRequestService(db)
        tl_service = TeamLeadService(db)
        
        # Parse dates
        start_date = parse_ist_datetime(leave_data["start_date"]).date()
        end_date = parse_ist_datetime(leave_data["end_date"]).date()
        leave_type = leave_data["leave_type"]
        reason = leave_data["reason"]
        
        # Calculate total days
        total_days = leave_service.calculate_working_days(start_date, end_date)
        
        if total_days <= 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="End date must be after start date and include working days"
            )
        
        # Check leave balance for non-emergency leaves
        if leave_type != "emergency":
            has_balance, balance_msg = await leave_service.check_leave_balance(
                str(current_user["_id"]),
                leave_type,
                total_days,
                "team_lead"
            )
            
            if not has_balance:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=balance_msg
                )
        
        # Get CEO for direct approval
        ceo = await tl_service.get_ceo_user()
        if not ceo:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="No active CEO found in system"
            )
        
        # Create leave request (goes directly to CEO)
        new_request = {
            "employee_id": str(current_user["_id"]),
            "team_lead_id": str(ceo["_id"]),
            "leave_type": leave_type,
            "start_date": datetime.combine(start_date, datetime.min.time()),
            "end_date": datetime.combine(end_date, datetime.max.time()),
            "total_days": total_days,
            "reason": reason,
            "status": "recommended",
            "team_lead_recommendation": "approve",
            "team_lead_notes": "Team Lead self-application - forwarded to CEO",
            "team_lead_reviewed_at": now_ist(),
            "created_at": now_ist(),
            "updated_at": None,
            "ceo_decision": None,
            "ceo_notes": None,
            "ceo_decided_at": None,
            "decided_by": None,
            "approved_at": None,
            "conflicting_tasks": None,
            "team_capacity_impact": None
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
        
        logger.info(f"[TEAM_LEAD_LEAVE] Leave request created for TL {current_user['_id']}")
        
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
        logger.error(f"[TEAM_LEAD_LEAVE] Error creating leave request: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to create leave request. Please try again later."
        )