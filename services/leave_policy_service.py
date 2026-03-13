"""Leave Policy Service - Business logic for leave policy management."""

from typing import Optional, Dict, Any
from bson import ObjectId
from datetime import datetime
import logging

from utils.timezone import now_ist

logger = logging.getLogger(__name__)


class LeavePolicyService:
    """Service for managing leave policies."""
    
    def __init__(self, db):
        self.db = db
    
    async def get_policy_by_year(self, year: int) -> Optional[Dict[str, Any]]:
        """
        Get leave policy for a specific year.
        
        Args:
            year: Year to fetch policy for
            
        Returns:
            Policy document or None if not found
        """
        try:
            policy = await self.db.leave_policies.find_one({
                "year": year,
                "is_active": True
            })
            return policy
        except Exception as e:
            logger.error(f"Error fetching policy for year {year}: {e}")
            return None
    
    async def create_policy(
        self, 
        policy_data: Dict[str, Any], 
        admin_id: str
    ) -> Dict[str, Any]:
        """
        Create a new leave policy.
        
        Args:
            policy_data: Policy configuration data
            admin_id: ID of admin creating the policy
            
        Returns:
            Created policy document
            
        Raises:
            Exception: If creation fails
        """
        try:
            policy_doc = {
                **policy_data,
                "is_active": True,
                "updated_by": admin_id,
                "created_at": now_ist(),
                "updated_at": None
            }
            
            result = await self.db.leave_policies.insert_one(policy_doc)
            policy = await self.db.leave_policies.find_one({"_id": result.inserted_id})
            
            logger.info(f"Created leave policy for year {policy_data.get('year')}")
            return policy
        except Exception as e:
            logger.error(f"Error creating policy: {e}")
            raise
    
    async def update_policy(
        self, 
        policy_id: ObjectId, 
        update_data: Dict[str, Any], 
        admin_id: str
    ) -> Dict[str, Any]:
        """
        Update existing leave policy.
        
        Args:
            policy_id: ID of policy to update
            update_data: Fields to update
            admin_id: ID of admin updating the policy
            
        Returns:
            Updated policy document
            
        Raises:
            Exception: If update fails
        """
        try:
            update_dict = {
                **update_data,
                "updated_by": admin_id,
                "updated_at": now_ist()
            }
            
            await self.db.leave_policies.update_one(
                {"_id": policy_id},
                {"$set": update_dict}
            )
            
            policy = await self.db.leave_policies.find_one({"_id": policy_id})
            logger.info(f"Updated leave policy {policy_id}")
            return policy
        except Exception as e:
            logger.error(f"Error updating policy: {e}")
            raise
    
    async def create_or_update_policy(
        self, 
        policy_data: Dict[str, Any], 
        admin_id: str
    ) -> tuple[Dict[str, Any], str]:
        """
        Create new policy or update existing one for the year.
        
        Args:
            policy_data: Complete policy configuration
            admin_id: ID of admin performing the operation
            
        Returns:
            Tuple of (policy_document, action) where action is "created" or "updated"
            
        Raises:
            Exception: If operation fails
        """
        try:
            year = policy_data.get("year")
            existing = await self.get_policy_by_year(year)
            
            if existing:
                # Update existing policy
                policy = await self.update_policy(
                    existing["_id"], 
                    policy_data, 
                    admin_id
                )
                return policy, "updated"
            else:
                # Create new policy
                policy = await self.create_policy(policy_data, admin_id)
                return policy, "created"
        except Exception as e:
            logger.error(f"Error in create_or_update_policy: {e}")
            raise
    
    async def get_current_year_policy(self) -> Optional[Dict[str, Any]]:
        """
        Get leave policy for current year.
        
        Returns:
            Current year's policy or None if not found
        """
        current_year = now_ist().year
        return await self.get_policy_by_year(current_year)
    
    async def deactivate_policy(self, policy_id: str) -> bool:
        """
        Deactivate a leave policy.
        
        Args:
            policy_id: ID of policy to deactivate
            
        Returns:
            True if successful, False otherwise
        """
        try:
            result = await self.db.leave_policies.update_one(
                {"_id": ObjectId(policy_id)},
                {"$set": {"is_active": False, "updated_at": now_ist()}}
            )
            return result.modified_count > 0
        except Exception as e:
            logger.error(f"Error deactivating policy: {e}")
            return False
    
    async def get_role_allocation(
        self, 
        year: int, 
        role: str
    ) -> Optional[Dict[str, Any]]:
        """
        Get leave allocation for a specific role in a year.
        
        Args:
            year: Year to check
            role: User role (employee, team_lead)
            
        Returns:
            Role allocation dict or None if not found
        """
        try:
            policy = await self.get_policy_by_year(year)
            if not policy:
                return None
            
            role_allocations = policy.get("role_allocations", [])
            for allocation in role_allocations:
                if allocation.get("role") == role:
                    return allocation
            
            return None
        except Exception as e:
            logger.error(f"Error getting role allocation: {e}")
            return None