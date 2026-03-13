from pydantic import BaseModel, validator
from typing import Optional
from datetime import date, datetime

# ============= PUBLIC HOLIDAY SCHEMAS =============

class PublicHolidayCreate(BaseModel):
    """Schema for creating a public holiday manually"""
    name: str
    date: date
    country: Optional[str] = "India"
    is_optional: bool = False
    description: Optional[str] = None
    
    @validator('name')
    def validate_name(cls, v):
        if not v or len(v.strip()) < 2:
            raise ValueError('Holiday name must be at least 2 characters')
        return v.strip()
    
    @validator('date')
    def validate_date(cls, v):
        if v < date.today():
            raise ValueError('Cannot add holidays for past dates')
        return v

class PublicHolidayUpdate(BaseModel):
    """Schema for updating a holiday"""
    name: Optional[str] = None
    date: Optional[date] = None
    is_optional: Optional[bool] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None

class PublicHolidayBulkImport(BaseModel):
    """Schema for bulk importing holidays from country calendar"""
    country: str = "India"
    year: int
    
    @validator('year')
    def validate_year(cls, v):
        current_year = datetime.now().year
        if v < current_year:
            raise ValueError('Cannot import holidays for past years')
        if v > current_year + 5:
            raise ValueError('Cannot import holidays more than 5 years in advance')
        return v

class PublicHolidayResponse(BaseModel):
    """Response schema for public holiday"""
    id: str
    name: str
    date: date
    country: Optional[str]
    is_optional: bool
    description: Optional[str]
    is_active: bool
    imported: bool  # True if imported from country calendar
    created_by: Optional[str]
    created_at: datetime
    updated_at: Optional[datetime]

class PublicHolidayList(BaseModel):
    """List of public holidays with metadata"""
    total: int
    year: int
    holidays: list[PublicHolidayResponse]