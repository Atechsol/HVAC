import os
from pydantic_settings import BaseSettings
from typing import List, Optional
import logging

logger = logging.getLogger(__name__)

class Settings(BaseSettings):
    # MongoDB Configuration
    MONGODB_URI: str
    DATABASE_NAME: str
    
    # JWT Configuration
    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    
    # CORS Configuration
    CORS_ORIGINS: str = "http://localhost:5173"
    
    # Server Configuration
    ENVIRONMENT: str = "development"
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    
    # Admin Seed Configuration (from environment only)
    ADMIN_EMAIL: Optional[str] = None
    ADMIN_PASSWORD: Optional[str] = None
    ADMIN_NAME: Optional[str] = None
    
    @property
    def cors_origins_list(self) -> List[str]:
        """
        Convert comma-separated CORS origins to list
        Automatically adds HTTPS variants for production safety
        """
        origins = [origin.strip() for origin in self.CORS_ORIGINS.split(",")]
        
        # Smart CORS: Auto-add both HTTP and HTTPS variants
        enhanced_origins = []
        for origin in origins:
            enhanced_origins.append(origin)
            
            # Add HTTPS variant if HTTP
            if origin.startswith("http://"):
                https_variant = origin.replace("http://", "https://")
                enhanced_origins.append(https_variant)
            
            # Add HTTP variant if HTTPS
            elif origin.startswith("https://"):
                http_variant = origin.replace("https://", "http://")
                enhanced_origins.append(http_variant)
        
        # Remove duplicates and wildcard for production domains
        unique_origins = list(set(enhanced_origins))
        
        # In production, be more permissive for same domain
        if self.ENVIRONMENT == "production":
            # Allow any subdomain if we have a production domain
            production_domains = [o for o in unique_origins if "localhost" not in o and "127.0.0.1" not in o]
            if production_domains:
                # Extract domain and allow both protocols
                for domain_origin in production_domains:
                    domain = domain_origin.replace("https://", "").replace("http://", "").split("/")[0]
                    unique_origins.extend([
                        f"https://{domain}",
                        f"http://{domain}",
                        f"https://www.{domain}",
                        f"http://www.{domain}"
                    ])
        
        unique_origins = list(set(unique_origins))
        logger.info(f"CORS Origins: {unique_origins}")
        return unique_origins
    
    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "ignore"

settings = Settings()