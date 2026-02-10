import os
from typing import Optional
from pydantic_settings import BaseSettings
from typing import List

class Settings(BaseSettings):
    # MongoDB Configuration
    MONGODB_URI: str
    DATABASE_NAME: str
    
    # JWT Configuration
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    
    # CORS Configuration
    CORS_ORIGINS: str = "http://localhost:3000"
    
    # Server Configuration
    ENVIRONMENT: str = "development"
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    
    @property
    def cors_origins_list(self) -> List[str]:
        """Convert comma-separated CORS origins to list"""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",")]
    
    ADMIN_EMAIL: Optional[str] = "admin@worknext.com"
    ADMIN_PASSWORD: Optional[str] = "password123"
    ADMIN_NAME: Optional[str] = "System Administrator"
    
    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "ignore"
    
settings = Settings()