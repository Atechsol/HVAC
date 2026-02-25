"""
Holiday Service
Handles public holiday management, import from country calendars
"""

import holidays
from typing import List, Optional
from datetime import datetime, date
from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase
import logging

logger = logging.getLogger(__name__)

class HolidayService:
    """Service for managing public holidays"""
    
    def __init__(self, db: AsyncIOMotorDatabase):
        self.db = db
        self.collection = db.public_holidays
    
    @staticmethod
    def date_to_datetime(d: date) -> datetime:
        """Convert date to datetime for MongoDB compatibility"""
        if isinstance(d, datetime):
            return d
        return datetime.combine(d, datetime.min.time())
    
    async def create_holiday(self, holiday_data: dict, admin_id: str) -> dict:
        """
        Create a new public holiday manually
        
        Args:
            holiday_data: Holiday information
            admin_id: ID of admin creating the holiday
            
        Returns:
            Created holiday document
        """
        try:
            # Convert date to datetime if needed
            if "date" in holiday_data and isinstance(holiday_data["date"], date):
                holiday_data["date"] = self.date_to_datetime(holiday_data["date"])
            
            holiday_doc = {
                **holiday_data,
                "is_active": True,
                "imported": False,
                "created_by": admin_id,
                "created_at": datetime.utcnow(),
                "updated_at": None
            }
            
            result = await self.collection.insert_one(holiday_doc)
            holiday_doc["_id"] = result.inserted_id
            
            logger.info(f"Holiday created: {holiday_data['name']} by admin {admin_id}")
            return holiday_doc
            
        except Exception as e:
            logger.error(f"Failed to create holiday: {str(e)}")
            raise
    
    async def import_holidays_from_country(
        self, 
        country: str, 
        year: int, 
        admin_id: str
    ) -> int:
        """
        Import public holidays from country calendar
        
        Args:
            country: Country name (e.g., "India", "US", "UK")
            year: Year to import holidays for
            admin_id: ID of admin importing holidays
            
        Returns:
            Number of holidays imported
        """
        try:
            # Map country names to holidays library codes
            country_map = {
                "India": "IN",
                "United States": "US",
                "United Kingdom": "UK",
                "Canada": "CA",
                "Australia": "AU",
                "Germany": "DE",
                "France": "FR",
                "Japan": "JP",
                "Singapore": "SG",
                "UAE": "AE"
            }
            
            country_code = country_map.get(country, country)
            
            # Get holidays for the year
            try:
                country_holidays = holidays.country_holidays(country_code, years=year)
            except Exception as e:
                logger.error(f"Failed to get holidays for {country}: {str(e)}")
                return 0
            
            imported_count = 0
            
            # Insert each holiday
            for holiday_date, holiday_name in country_holidays.items():
                # Convert date to datetime for MongoDB
                holiday_datetime = self.date_to_datetime(holiday_date)
                
                # Check if already exists
                existing = await self.collection.find_one({
                    "date": holiday_datetime,
                    "name": holiday_name
                })
                
                if existing:
                    continue
                
                # Determine if optional (customize based on country)
                is_optional = self._is_optional_holiday(holiday_name, country)
                
                holiday_doc = {
                    "name": holiday_name,
                    "date": holiday_datetime,  # Now using datetime
                    "country": country,
                    "is_optional": is_optional,
                    "description": f"Public holiday in {country}",
                    "is_active": True,
                    "imported": True,
                    "created_by": admin_id,
                    "created_at": datetime.utcnow(),
                    "updated_at": None
                }
                
                await self.collection.insert_one(holiday_doc)
                imported_count += 1
            
            logger.info(f"Imported {imported_count} holidays for {country} {year}")
            return imported_count
            
        except Exception as e:
            logger.error(f"Failed to import holidays: {str(e)}")
            raise
    
    def _is_optional_holiday(self, holiday_name: str, country: str) -> bool:
        """Determine if a holiday is optional based on name and country"""
        optional_keywords = [
            "optional", "restricted", "regional", "state", "provincial"
        ]
        
        # India-specific optional holidays
        if country == "India":
            india_optional = [
                "Maha Shivaratri", "Holi", "Good Friday", "Eid", 
                "Buddha Purnima", "Janmashtami", "Dussehra", "Diwali", "Guru Nanak"
            ]
            return any(opt in holiday_name for opt in india_optional)
        
        return any(keyword in holiday_name.lower() for keyword in optional_keywords)
    
    async def get_holidays_by_year(self, year: int) -> List[dict]:
        """Get all holidays for a specific year"""
        try:
            # Create datetime objects for year boundaries
            start_date = datetime(year, 1, 1)
            end_date = datetime(year, 12, 31, 23, 59, 59)
            
            holidays_cursor = self.collection.find({
                "date": {"$gte": start_date, "$lte": end_date},
                "is_active": True
            }).sort("date", 1)
            
            holidays_list = await holidays_cursor.to_list(length=None)
            
            # Convert datetime back to date for response
            for holiday in holidays_list:
                if isinstance(holiday.get("date"), datetime):
                    holiday["date"] = holiday["date"].date()
            
            return holidays_list
            
        except Exception as e:
            logger.error(f"Failed to get holidays for year {year}: {str(e)}")
            raise
    
    async def get_holidays_in_range(
        self, 
        start_date: date, 
        end_date: date
    ) -> List[dict]:
        """Get holidays within a date range"""
        try:
            # Convert to datetime for MongoDB query
            start_datetime = self.date_to_datetime(start_date)
            end_datetime = datetime.combine(end_date, datetime.max.time())
            
            holidays_cursor = self.collection.find({
                "date": {"$gte": start_datetime, "$lte": end_datetime},
                "is_active": True
            }).sort("date", 1)
            
            holidays_list = await holidays_cursor.to_list(length=None)
            
            # Convert datetime back to date for response
            for holiday in holidays_list:
                if isinstance(holiday.get("date"), datetime):
                    holiday["date"] = holiday["date"].date()
            
            return holidays_list
            
        except Exception as e:
            logger.error(f"Failed to get holidays in range: {str(e)}")
            raise
    
    async def update_holiday(self, holiday_id: str, update_data: dict) -> bool:
        """Update holiday details"""
        try:
            # Convert date to datetime if present
            if "date" in update_data and isinstance(update_data["date"], date):
                update_data["date"] = self.date_to_datetime(update_data["date"])
            
            update_data["updated_at"] = datetime.utcnow()
            
            result = await self.collection.update_one(
                {"_id": ObjectId(holiday_id)},
                {"$set": update_data}
            )
            
            if result.modified_count > 0:
                logger.info(f"Holiday {holiday_id} updated")
                return True
            return False
            
        except Exception as e:
            logger.error(f"Failed to update holiday {holiday_id}: {str(e)}")
            raise
    
    async def delete_holiday(self, holiday_id: str) -> bool:
        """Delete a holiday"""
        try:
            result = await self.collection.delete_one({"_id": ObjectId(holiday_id)})
            
            if result.deleted_count > 0:
                logger.info(f"Holiday {holiday_id} deleted")
                return True
            return False
            
        except Exception as e:
            logger.error(f"Failed to delete holiday {holiday_id}: {str(e)}")
            raise
    
    async def get_holiday_by_id(self, holiday_id: str) -> Optional[dict]:
        """Get holiday by ID"""
        try:
            holiday = await self.collection.find_one({"_id": ObjectId(holiday_id)})
            
            # Convert datetime to date for response
            if holiday and isinstance(holiday.get("date"), datetime):
                holiday["date"] = holiday["date"].date()
            
            return holiday
        except Exception as e:
            logger.error(f"Failed to get holiday {holiday_id}: {str(e)}")
            return None