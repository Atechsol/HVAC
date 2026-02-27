# Backend/services/document_service.py

"""
Document Service
Handles document operations including file encoding, validation, and storage
"""

from typing import Optional, Dict, Any, Tuple
import base64
import uuid
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class DocumentService:
    """Service for document handling and file operations"""
    
    # File size limit (5MB)
    MAX_FILE_SIZE = 5 * 1024 * 1024  # 5MB in bytes
    
    # Allowed file extensions and their MIME types
    ALLOWED_EXTENSIONS = {
        'pdf': 'application/pdf',
        'doc': 'application/msword',
        'docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'xls': 'application/vnd.ms-excel',
        'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        'txt': 'text/plain',
        'jpg': 'image/jpeg',
        'jpeg': 'image/jpeg',
        'png': 'image/png',
        'gif': 'image/gif',
        'csv': 'text/csv',
        'zip': 'application/zip'
    }
    
    # ==================== FILE VALIDATION ====================
    
    @staticmethod
    def get_file_extension(filename: str) -> str:
        """
        Get file extension from filename.
        
        Args:
            filename: Original filename
            
        Returns:
            Lowercase file extension without dot
        """
        try:
            if '.' not in filename:
                return ''
            
            extension = filename.rsplit('.', 1)[-1].lower()
            logger.debug(f"[DOCUMENT_SERVICE] Extracted extension '{extension}' from '{filename}'")
            return extension
            
        except Exception as e:
            logger.error(f"[DOCUMENT_SERVICE] Error extracting extension: {str(e)}")
            return ''
    
    @classmethod
    def get_file_type(cls, filename: str) -> str:
        """
        Get MIME type from filename.
        
        Args:
            filename: Original filename
            
        Returns:
            MIME type string
        """
        try:
            extension = cls.get_file_extension(filename)
            mime_type = cls.ALLOWED_EXTENSIONS.get(extension, 'application/octet-stream')
            
            logger.debug(f"[DOCUMENT_SERVICE] File type for '{filename}': {mime_type}")
            return mime_type
            
        except Exception as e:
            logger.error(f"[DOCUMENT_SERVICE] Error getting file type: {str(e)}")
            return 'application/octet-stream'
    
    @classmethod
    def validate_file_extension(cls, filename: str) -> Tuple[bool, Optional[str]]:
        """
        Validate if file extension is allowed.
        
        Args:
            filename: Original filename
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        try:
            extension = cls.get_file_extension(filename)
            
            if not extension:
                return False, "File must have an extension"
            
            if extension not in cls.ALLOWED_EXTENSIONS:
                allowed = ', '.join(cls.ALLOWED_EXTENSIONS.keys())
                return False, f"File type '.{extension}' not allowed. Allowed types: {allowed}"
            
            logger.debug(f"[DOCUMENT_SERVICE] File extension '{extension}' validated successfully")
            return True, None
            
        except Exception as e:
            logger.error(f"[DOCUMENT_SERVICE] Error validating extension: {str(e)}")
            return False, "Failed to validate file extension"
    
    @classmethod
    def validate_file_size(cls, file_size: int) -> Tuple[bool, Optional[str]]:
        """
        Validate if file size is within limit.
        
        Args:
            file_size: File size in bytes
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        try:
            if file_size <= 0:
                return False, "File is empty"
            
            if file_size > cls.MAX_FILE_SIZE:
                size_mb = file_size / (1024 * 1024)
                max_mb = cls.MAX_FILE_SIZE / (1024 * 1024)
                return False, f"File size ({size_mb:.2f}MB) exceeds limit of {max_mb}MB"
            
            logger.debug(f"[DOCUMENT_SERVICE] File size {file_size} bytes validated successfully")
            return True, None
            
        except Exception as e:
            logger.error(f"[DOCUMENT_SERVICE] Error validating file size: {str(e)}")
            return False, "Failed to validate file size"
    
    @classmethod
    def validate_file(
        cls,
        filename: str,
        file_size: int
    ) -> Tuple[bool, Optional[str]]:
        """
        Validate file extension and size.
        
        Args:
            filename: Original filename
            file_size: File size in bytes
            
        Returns:
            Tuple of (is_valid, error_message)
        """
        # Validate extension
        is_valid_ext, error_ext = cls.validate_file_extension(filename)
        if not is_valid_ext:
            return False, error_ext
        
        # Validate size
        is_valid_size, error_size = cls.validate_file_size(file_size)
        if not is_valid_size:
            return False, error_size
        
        logger.info(f"[DOCUMENT_SERVICE] File '{filename}' validated successfully")
        return True, None
    
    # ==================== FILE ENCODING/DECODING ====================
    
    @staticmethod
    def encode_file_to_base64(file_content: bytes) -> str:
        """
        Encode file content to base64 string.
        
        Args:
            file_content: Raw file bytes
            
        Returns:
            Base64 encoded string
        """
        try:
            encoded = base64.b64encode(file_content).decode('utf-8')
            logger.debug(f"[DOCUMENT_SERVICE] Encoded {len(file_content)} bytes to base64")
            return encoded
            
        except Exception as e:
            logger.error(f"[DOCUMENT_SERVICE] Error encoding to base64: {str(e)}")
            raise
    
    @staticmethod
    def decode_base64_to_file(encoded_content: str) -> bytes:
        """
        Decode base64 string to file bytes.
        
        Args:
            encoded_content: Base64 encoded string
            
        Returns:
            Raw file bytes
        """
        try:
            decoded = base64.b64decode(encoded_content)
            logger.debug(f"[DOCUMENT_SERVICE] Decoded base64 to {len(decoded)} bytes")
            return decoded
            
        except Exception as e:
            logger.error(f"[DOCUMENT_SERVICE] Error decoding base64: {str(e)}")
            raise
    
    @classmethod
    def create_data_uri(
        cls,
        file_content: bytes,
        filename: str
    ) -> str:
        """
        Create data URI with base64 encoded content.
        
        Args:
            file_content: Raw file bytes
            filename: Original filename
            
        Returns:
            Data URI string (data:mime/type;base64,...)
        """
        try:
            mime_type = cls.get_file_type(filename)
            encoded = cls.encode_file_to_base64(file_content)
            data_uri = f"data:{mime_type};base64,{encoded}"
            
            logger.info(f"[DOCUMENT_SERVICE] Created data URI for '{filename}'")
            return data_uri
            
        except Exception as e:
            logger.error(f"[DOCUMENT_SERVICE] Error creating data URI: {str(e)}")
            raise
    
    @staticmethod
    def parse_data_uri(data_uri: str) -> Tuple[str, bytes]:
        """
        Parse data URI to extract MIME type and file content.
        
        Args:
            data_uri: Data URI string
            
        Returns:
            Tuple of (mime_type, file_bytes)
        """
        try:
            # Format: data:mime/type;base64,encoded_content
            if not data_uri.startswith('data:'):
                raise ValueError("Invalid data URI format")
            
            # Split header and content
            header, encoded_content = data_uri.split(',', 1)
            
            # Extract MIME type
            mime_type = header.split(';')[0].replace('data:', '')
            
            # Decode content
            file_content = base64.b64decode(encoded_content)
            
            logger.debug(f"[DOCUMENT_SERVICE] Parsed data URI: {mime_type}, {len(file_content)} bytes")
            return mime_type, file_content
            
        except Exception as e:
            logger.error(f"[DOCUMENT_SERVICE] Error parsing data URI: {str(e)}")
            raise
    
    # ==================== DOCUMENT OPERATIONS ====================
    
    @classmethod
    def create_document_record(
        cls,
        filename: str,
        file_content: bytes,
        uploaded_by: str
    ) -> Dict[str, Any]:
        """
        Create document record for database storage.
        
        Args:
            filename: Original filename
            file_content: Raw file bytes
            uploaded_by: User ID who uploaded
            
        Returns:
            Document record dictionary
        """
        try:
            from utils.timezone import now_ist
            
            # Generate unique document ID
            doc_id = str(uuid.uuid4())
            
            # Get file metadata
            file_size = len(file_content)
            file_type = cls.get_file_type(filename)
            
            # Create data URI
            file_path = cls.create_data_uri(file_content, filename)
            
            # Create document record
            document = {
                "doc_id": doc_id,
                "filename": filename,
                "file_path": file_path,
                "file_size": file_size,
                "file_type": file_type,
                "uploaded_by": uploaded_by,
                "uploaded_at": now_ist()
            }
            
            logger.info(f"[DOCUMENT_SERVICE] Created document record: {filename} ({file_size} bytes)")
            return document
            
        except Exception as e:
            logger.error(f"[DOCUMENT_SERVICE] Error creating document record: {str(e)}")
            raise
    
    @staticmethod
    def generate_document_id() -> str:
        """
        Generate unique document ID.
        
        Returns:
            UUID string
        """
        return str(uuid.uuid4())
    
    @staticmethod
    def format_file_size(size_bytes: int) -> str:
        """
        Format file size in human-readable format.
        
        Args:
            size_bytes: File size in bytes
            
        Returns:
            Formatted string (e.g., "1.5 MB")
        """
        try:
            if size_bytes < 1024:
                return f"{size_bytes} B"
            elif size_bytes < 1024 * 1024:
                return f"{size_bytes / 1024:.2f} KB"
            else:
                return f"{size_bytes / (1024 * 1024):.2f} MB"
                
        except Exception as e:
            logger.error(f"[DOCUMENT_SERVICE] Error formatting file size: {str(e)}")
            return f"{size_bytes} bytes"
    
    # ==================== HELPER METHODS ====================
    
    @classmethod
    def get_allowed_extensions_list(cls) -> list:
        """
        Get list of allowed file extensions.
        
        Returns:
            List of allowed extensions
        """
        return list(cls.ALLOWED_EXTENSIONS.keys())
    
    @classmethod
    def get_max_file_size_mb(cls) -> float:
        """
        Get maximum file size in megabytes.
        
        Returns:
            Max file size in MB
        """
        return cls.MAX_FILE_SIZE / (1024 * 1024)
    
    @staticmethod
    def sanitize_filename(filename: str) -> str:
        """
        Sanitize filename by removing/replacing unsafe characters.
        
        Args:
            filename: Original filename
            
        Returns:
            Sanitized filename
        """
        try:
            # Remove unsafe characters
            unsafe_chars = ['/', '\\', ':', '*', '?', '"', '<', '>', '|']
            sanitized = filename
            
            for char in unsafe_chars:
                sanitized = sanitized.replace(char, '_')
            
            # Remove leading/trailing spaces and dots
            sanitized = sanitized.strip('. ')
            
            # Ensure filename is not empty
            if not sanitized:
                sanitized = "untitled"
            
            logger.debug(f"[DOCUMENT_SERVICE] Sanitized filename: '{filename}' -> '{sanitized}'")
            return sanitized
            
        except Exception as e:
            logger.error(f"[DOCUMENT_SERVICE] Error sanitizing filename: {str(e)}")
            return filename
    
    @classmethod
    def is_image_file(cls, filename: str) -> bool:
        """
        Check if file is an image.
        
        Args:
            filename: Filename to check
            
        Returns:
            True if image file, False otherwise
        """
        extension = cls.get_file_extension(filename)
        return extension in ['jpg', 'jpeg', 'png', 'gif']
    
    @classmethod
    def is_document_file(cls, filename: str) -> bool:
        """
        Check if file is a document.
        
        Args:
            filename: Filename to check
            
        Returns:
            True if document file, False otherwise
        """
        extension = cls.get_file_extension(filename)
        return extension in ['pdf', 'doc', 'docx', 'txt']
    
    @classmethod
    def is_spreadsheet_file(cls, filename: str) -> bool:
        """
        Check if file is a spreadsheet.
        
        Args:
            filename: Filename to check
            
        Returns:
            True if spreadsheet file, False otherwise
        """
        extension = cls.get_file_extension(filename)
        return extension in ['xls', 'xlsx', 'csv']