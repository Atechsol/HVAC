"""
Leave Balance Service
Handles leave balance management for employees and team leads
"""

from typing import List, Optional
from datetime import datetime
from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase
import logging

logger = logging.getLogger(__name__)

class LeaveBalanceService:
    """Service for managing employee leave balances"""
    
    def __init__(self, db: AsyncIOMotorDatabase):
        self.db = db
        self.balances = db.leave_balances
        self.policies = db.leave_policies
        self.users = db.users
    
    async def get_or_create_balance(
        self, 
        user_id: str, 
        year: int,
        role: str = "employee"
    ) -> dict:
        """
        Get leave balance for user, create if doesn't exist
        
        Args:
            user_id: User's ID
            year: Year for balance
            role: User's role (employee or team_lead)
            
        Returns:
            Leave balance document
        """
        try:
            # Try to find existing balance
            balance = await self.balances.find_one({
                "user_id": user_id,
                "year": year
            })
            
            if balance:
                return balance
            
            # Get policy for year to determine allocations
            policy = await self._get_policy_for_year(year)
            allocations = self._get_role_allocation(policy, role)
            
            # Create new balance
            new_balance = {
                "user_id": user_id,
                "year": year,
                "vacation_total": allocations["vacation_days"],
                "vacation_used": 0.0,
                "vacation_remaining": allocations["vacation_days"],
                "sick_total": allocations["sick_days"],
                "sick_used": 0.0,
                "sick_remaining": allocations["sick_days"],
                "personal_total": allocations["personal_days"],
                "personal_used": 0.0,
                "personal_remaining": allocations["personal_days"],
                "emergency_used": 0.0,
                "created_at": datetime.utcnow(),
                "updated_at": None
            }
            
            result = await self.balances.insert_one(new_balance)
            new_balance["_id"] = result.inserted_id
            
            logger.info(f"Created leave balance for user {user_id}, year {year}")
            return new_balance
            
        except Exception as e:
            logger.error(f"Failed to get/create balance: {str(e)}")
            raise
    
    async def update_balance(
        self, 
        user_id: str, 
        year: int, 
        update_data: dict
    ) -> bool:
        """
        Update leave balance for a user (CEO admin action)
        
        Args:
            user_id: User's ID
            year: Year for balance
            update_data: Fields to update
            
        Returns:
            True if updated successfully
        """
        try:
            balance = await self.balances.find_one({
                "user_id": user_id,
                "year": year
            })
            
            if not balance:
                return False
            
            # Recalculate remaining based on new totals
            if "vacation_total" in update_data:
                update_data["vacation_remaining"] = (
                    update_data["vacation_total"] - balance["vacation_used"]
                )
            
            if "sick_total" in update_data:
                update_data["sick_remaining"] = (
                    update_data["sick_total"] - balance["sick_used"]
                )
            
            if "personal_total" in update_data:
                update_data["personal_remaining"] = (
                    update_data["personal_total"] - balance["personal_used"]
                )
            
            update_data["updated_at"] = datetime.utcnow()
            
            result = await self.balances.update_one(
                {"user_id": user_id, "year": year},
                {"$set": update_data}
            )
            
            if result.modified_count > 0:
                logger.info(f"Updated leave balance for user {user_id}")
                return True
            return False
            
        except Exception as e:
            logger.error(f"Failed to update balance: {str(e)}")
            raise
    
    async def deduct_leave(
        self, 
        user_id: str, 
        leave_type: str, 
        days: float, 
        year: int
    ) -> bool:
        """
        Deduct leave from balance (when leave is approved)
        
        Args:
            user_id: User's ID
            leave_type: Type of leave
            days: Number of days to deduct
            year: Year for balance
            
        Returns:
            True if deducted successfully
        """
        try:
            balance = await self.balances.find_one({
                "user_id": user_id,
                "year": year
            })
            
            if not balance:
                logger.error(f"No balance found for user {user_id}, year {year}")
                return False
            
            update_fields = {}
            
            if leave_type == "vacation":
                new_used = balance["vacation_used"] + days
                new_remaining = balance["vacation_total"] - new_used
                update_fields = {
                    "vacation_used": new_used,
                    "vacation_remaining": new_remaining
                }
            elif leave_type == "sick":
                new_used = balance["sick_used"] + days
                new_remaining = balance["sick_total"] - new_used
                update_fields = {
                    "sick_used": new_used,
                    "sick_remaining": new_remaining
                }
            elif leave_type == "personal":
                new_used = balance["personal_used"] + days
                new_remaining = balance["personal_total"] - new_used
                update_fields = {
                    "personal_used": new_used,
                    "personal_remaining": new_remaining
                }
            elif leave_type == "emergency":
                new_used = balance["emergency_used"] + days
                update_fields = {
                    "emergency_used": new_used
                }
            
            update_fields["updated_at"] = datetime.utcnow()
            
            result = await self.balances.update_one(
                {"user_id": user_id, "year": year},
                {"$set": update_fields}
            )
            
            if result.modified_count > 0:
                logger.info(f"Deducted {days} {leave_type} days for user {user_id}")
                return True
            return False
            
        except Exception as e:
            logger.error(f"Failed to deduct leave: {str(e)}")
            raise
    
    async def restore_leave(
        self, 
        user_id: str, 
        leave_type: str, 
        days: float, 
        year: int
    ) -> bool:
        """
        Restore leave to balance (when leave is cancelled/rejected)
        
        Args:
            user_id: User's ID
            leave_type: Type of leave
            days: Number of days to restore
            year: Year for balance
            
        Returns:
            True if restored successfully
        """
        try:
            balance = await self.balances.find_one({
                "user_id": user_id,
                "year": year
            })
            
            if not balance:
                return False
            
            update_fields = {}
            
            if leave_type == "vacation":
                new_used = max(0, balance["vacation_used"] - days)
                new_remaining = balance["vacation_total"] - new_used
                update_fields = {
                    "vacation_used": new_used,
                    "vacation_remaining": new_remaining
                }
            elif leave_type == "sick":
                new_used = max(0, balance["sick_used"] - days)
                new_remaining = balance["sick_total"] - new_used
                update_fields = {
                    "sick_used": new_used,
                    "sick_remaining": new_remaining
                }
            elif leave_type == "personal":
                new_used = max(0, balance["personal_used"] - days)
                new_remaining = balance["personal_total"] - new_used
                update_fields = {
                    "personal_used": new_used,
                    "personal_remaining": new_remaining
                }
            elif leave_type == "emergency":
                new_used = max(0, balance["emergency_used"] - days)
                update_fields = {
                    "emergency_used": new_used
                }
            
            update_fields["updated_at"] = datetime.utcnow()
            
            result = await self.balances.update_one(
                {"user_id": user_id, "year": year},
                {"$set": update_fields}
            )
            
            if result.modified_count > 0:
                logger.info(f"Restored {days} {leave_type} days for user {user_id}")
                return True
            return False
            
        except Exception as e:
            logger.error(f"Failed to restore leave: {str(e)}")
            raise
    
    async def get_all_balances(self, year: int) -> List[dict]:
        """Get all employee leave balances for a year"""
        try:
            balances_cursor = self.balances.find({"year": year})
            balances_list = await balances_cursor.to_list(length=None)
            
            # Enrich with user details
            for balance in balances_list:
                user = await self.users.find_one({"_id": ObjectId(balance["user_id"])})
                if user:
                    balance["user_name"] = user.get("full_name", "Unknown")
                    balance["user_email"] = user.get("email", "")
                    balance["user_role"] = user.get("role", "")
            
            return balances_list
            
        except Exception as e:
            logger.error(f"Failed to get all balances: {str(e)}")
            raise
    
    async def _get_policy_for_year(self, year: int) -> Optional[dict]:
        """Get leave policy for a specific year"""
        return await self.policies.find_one({"year": year, "is_active": True})
    
    def _get_role_allocation(self, policy: Optional[dict], role: str) -> dict:
        """Extract role-specific allocation from policy"""
        default_allocations = {
            "employee": {
                "vacation_days": 20.0,
                "sick_days": 10.0,
                "personal_days": 5.0
            },
            "team_lead": {
                "vacation_days": 15.0,
                "sick_days": 10.0,
                "personal_days": 5.0
            }
        }
        
        if not policy or "role_allocations" not in policy:
            return default_allocations.get(role, default_allocations["employee"])
        
        # Find allocation for this role
        for allocation in policy["role_allocations"]:
            if allocation["role"] == role:
                return {
                    "vacation_days": allocation["vacation_days"],
                    "sick_days": allocation["sick_days"],
                    "personal_days": allocation["personal_days"]
                }
        
        return default_allocations.get(role, default_allocations["employee"])