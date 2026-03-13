"""
Base Repository Pattern
Provides common database operations with error handling and logging.
Reusable across all entities (messages, users, tasks, etc.)
"""

from typing import Optional, List, Dict, Any, TypeVar, Generic
from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase, AsyncIOMotorCollection
from datetime import datetime
import logging

# Generic type for model responses
T = TypeVar('T')

logger = logging.getLogger(__name__)


class DatabaseError(Exception):
    """Custom exception for database operations"""
    pass


class BaseRepository(Generic[T]):
    """
    Base repository with common CRUD operations.
    
    Usage:
        class MessageRepository(BaseRepository[Message]):
            def __init__(self, db: AsyncIOMotorDatabase):
                super().__init__(db, "messages")
    """
    
    def __init__(self, db: AsyncIOMotorDatabase, collection_name: str):
        """
        Initialize repository with database and collection name.
        
        Args:
            db: MongoDB database instance
            collection_name: Name of the collection
        """
        self.db = db
        self.collection_name = collection_name
        self.collection: AsyncIOMotorCollection = db[collection_name]
        logger.info(f"Initialized {self.__class__.__name__} for collection '{collection_name}'")
    
    # ==================== HELPER METHODS ====================
    
    def _validate_object_id(self, id_string: str) -> ObjectId:
        """
        Validate and convert string to ObjectId.
        
        Args:
            id_string: String representation of ObjectId
            
        Returns:
            ObjectId instance
            
        Raises:
            DatabaseError: If ID is invalid
        """
        try:
            return ObjectId(id_string)
        except Exception as e:
            logger.error(f"Invalid ObjectId: {id_string} - {str(e)}")
            raise DatabaseError(f"Invalid ID format: {id_string}")
    
    def _convert_id_to_string(self, document: Dict[str, Any]) -> Dict[str, Any]:
        """
        Convert ObjectId to string in document.
        
        Args:
            document: MongoDB document
            
        Returns:
            Document with string IDs
        """
        if document and "_id" in document:
            document["_id"] = str(document["_id"])
        return document
    
    # ==================== CREATE OPERATIONS ====================
    
    async def create(self, data: Dict[str, Any]) -> str:
        """
        Create a new document.
        
        Args:
            data: Document data
            
        Returns:
            Created document ID as string
            
        Raises:
            DatabaseError: If creation fails
        """
        try:
            # Add timestamp if not present
            if "created_at" not in data:
                from utils.timezone import now_ist
                data["created_at"] = now_ist()
            
            result = await self.collection.insert_one(data)
            doc_id = str(result.inserted_id)
            
            logger.info(f"Created document in {self.collection_name}: {doc_id}")
            return doc_id
            
        except Exception as e:
            logger.error(f"Error creating document in {self.collection_name}: {str(e)}")
            raise DatabaseError(f"Failed to create document: {str(e)}")
    
    async def create_many(self, documents: List[Dict[str, Any]]) -> List[str]:
        """
        Create multiple documents.
        
        Args:
            documents: List of document data
            
        Returns:
            List of created document IDs
            
        Raises:
            DatabaseError: If creation fails
        """
        try:
            if not documents:
                return []
            
            # Add timestamps
            from utils.timezone import now_ist
            for doc in documents:
                if "created_at" not in doc:
                    doc["created_at"] = now_ist()
            
            result = await self.collection.insert_many(documents)
            doc_ids = [str(id) for id in result.inserted_ids]
            
            logger.info(f"Created {len(doc_ids)} documents in {self.collection_name}")
            return doc_ids
            
        except Exception as e:
            logger.error(f"Error creating documents in {self.collection_name}: {str(e)}")
            raise DatabaseError(f"Failed to create documents: {str(e)}")
    
    # ==================== READ OPERATIONS ====================
    
    async def find_by_id(self, doc_id: str) -> Optional[Dict[str, Any]]:
        """
        Find document by ID.
        
        Args:
            doc_id: Document ID
            
        Returns:
            Document or None if not found
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            object_id = self._validate_object_id(doc_id)
            document = await self.collection.find_one({"_id": object_id})
            
            if document:
                logger.debug(f"Found document in {self.collection_name}: {doc_id}")
                return self._convert_id_to_string(document)
            
            logger.debug(f"Document not found in {self.collection_name}: {doc_id}")
            return None
            
        except DatabaseError:
            raise
        except Exception as e:
            logger.error(f"Error finding document in {self.collection_name}: {str(e)}")
            raise DatabaseError(f"Failed to find document: {str(e)}")
    
    async def find_one(self, filter_query: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Find one document by filter.
        
        Args:
            filter_query: MongoDB filter query
            
        Returns:
            Document or None
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            document = await self.collection.find_one(filter_query)
            
            if document:
                return self._convert_id_to_string(document)
            return None
            
        except Exception as e:
            logger.error(f"Error in find_one for {self.collection_name}: {str(e)}")
            raise DatabaseError(f"Failed to find document: {str(e)}")
    
    async def find_many(
        self,
        filter_query: Dict[str, Any] = None,
        sort: List[tuple] = None,
        limit: int = None,
        skip: int = None
    ) -> List[Dict[str, Any]]:
        """
        Find multiple documents.
        
        Args:
            filter_query: MongoDB filter query
            sort: Sort criteria [(field, direction)]
            limit: Maximum number of documents
            skip: Number of documents to skip
            
        Returns:
            List of documents
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            if filter_query is None:
                filter_query = {}
            
            cursor = self.collection.find(filter_query)
            
            if sort:
                cursor = cursor.sort(sort)
            if skip:
                cursor = cursor.skip(skip)
            if limit:
                cursor = cursor.limit(limit)
            
            documents = await cursor.to_list(length=None)
            
            # Convert IDs to strings
            return [self._convert_id_to_string(doc) for doc in documents]
            
        except Exception as e:
            logger.error(f"Error in find_many for {self.collection_name}: {str(e)}")
            raise DatabaseError(f"Failed to find documents: {str(e)}")
    
    async def count_documents(self, filter_query: Dict[str, Any] = None) -> int:
        """
        Count documents matching filter.
        
        Args:
            filter_query: MongoDB filter query
            
        Returns:
            Document count
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            if filter_query is None:
                filter_query = {}
            
            count = await self.collection.count_documents(filter_query)
            return count
            
        except Exception as e:
            logger.error(f"Error counting documents in {self.collection_name}: {str(e)}")
            raise DatabaseError(f"Failed to count documents: {str(e)}")
    
    async def exists(self, filter_query: Dict[str, Any]) -> bool:
        """
        Check if document exists.
        
        Args:
            filter_query: MongoDB filter query
            
        Returns:
            True if exists, False otherwise
        """
        try:
            count = await self.collection.count_documents(filter_query, limit=1)
            return count > 0
        except Exception as e:
            logger.error(f"Error checking existence in {self.collection_name}: {str(e)}")
            raise DatabaseError(f"Failed to check existence: {str(e)}")
    
    # ==================== UPDATE OPERATIONS ====================
    
    async def update_by_id(
        self,
        doc_id: str,
        update_data: Dict[str, Any],
        upsert: bool = False
    ) -> bool:
        """
        Update document by ID.
        
        Args:
            doc_id: Document ID
            update_data: Update operations (e.g., {"$set": {...}})
            upsert: Create if not exists
            
        Returns:
            True if updated, False otherwise
            
        Raises:
            DatabaseError: If update fails
        """
        try:
            object_id = self._validate_object_id(doc_id)
            
            # Add updated_at timestamp
            from utils.timezone import now_ist
            if "$set" in update_data:
                update_data["$set"]["updated_at"] = now_ist()
            else:
                update_data["$set"] = {"updated_at": now_ist()}
            
            result = await self.collection.update_one(
                {"_id": object_id},
                update_data,
                upsert=upsert
            )
            
            if result.modified_count > 0 or result.upserted_id:
                logger.info(f"Updated document in {self.collection_name}: {doc_id}")
                return True
            
            logger.debug(f"No changes for document in {self.collection_name}: {doc_id}")
            return False
            
        except DatabaseError:
            raise
        except Exception as e:
            logger.error(f"Error updating document in {self.collection_name}: {str(e)}")
            raise DatabaseError(f"Failed to update document: {str(e)}")
    
    async def update_many(
        self,
        filter_query: Dict[str, Any],
        update_data: Dict[str, Any]
    ) -> int:
        """
        Update multiple documents.
        
        Args:
            filter_query: Filter for documents to update
            update_data: Update operations
            
        Returns:
            Number of documents modified
            
        Raises:
            DatabaseError: If update fails
        """
        try:
            # Add updated_at timestamp
            from utils.timezone import now_ist
            if "$set" in update_data:
                update_data["$set"]["updated_at"] = now_ist()
            else:
                update_data["$set"] = {"updated_at": now_ist()}
            
            result = await self.collection.update_many(filter_query, update_data)
            
            logger.info(f"Updated {result.modified_count} documents in {self.collection_name}")
            return result.modified_count
            
        except Exception as e:
            logger.error(f"Error updating documents in {self.collection_name}: {str(e)}")
            raise DatabaseError(f"Failed to update documents: {str(e)}")
    
    # ==================== DELETE OPERATIONS ====================
    
    async def delete_by_id(self, doc_id: str, soft_delete: bool = True) -> bool:
        """
        Delete document by ID (soft or hard delete).
        
        Args:
            doc_id: Document ID
            soft_delete: If True, mark as deleted; if False, remove from DB
            
        Returns:
            True if deleted, False otherwise
            
        Raises:
            DatabaseError: If deletion fails
        """
        try:
            object_id = self._validate_object_id(doc_id)
            
            if soft_delete:
                # Soft delete
                from utils.timezone import now_ist
                result = await self.collection.update_one(
                    {"_id": object_id},
                    {
                        "$set": {
                            "is_deleted": True,
                            "deleted_at": now_ist()
                        }
                    }
                )
                success = result.modified_count > 0
                action = "soft deleted"
            else:
                # Hard delete
                result = await self.collection.delete_one({"_id": object_id})
                success = result.deleted_count > 0
                action = "deleted"
            
            if success:
                logger.info(f"{action.capitalize()} document in {self.collection_name}: {doc_id}")
            
            return success
            
        except DatabaseError:
            raise
        except Exception as e:
            logger.error(f"Error deleting document in {self.collection_name}: {str(e)}")
            raise DatabaseError(f"Failed to delete document: {str(e)}")
    
    async def delete_many(
        self,
        filter_query: Dict[str, Any],
        soft_delete: bool = True
    ) -> int:
        """
        Delete multiple documents.
        
        Args:
            filter_query: Filter for documents to delete
            soft_delete: If True, mark as deleted; if False, remove from DB
            
        Returns:
            Number of documents deleted
            
        Raises:
            DatabaseError: If deletion fails
        """
        try:
            if soft_delete:
                # Soft delete
                from utils.timezone import now_ist
                result = await self.collection.update_many(
                    filter_query,
                    {
                        "$set": {
                            "is_deleted": True,
                            "deleted_at": now_ist()
                        }
                    }
                )
                count = result.modified_count
                action = "soft deleted"
            else:
                # Hard delete
                result = await self.collection.delete_many(filter_query)
                count = result.deleted_count
                action = "deleted"
            
            logger.info(f"{action.capitalize()} {count} documents in {self.collection_name}")
            return count
            
        except Exception as e:
            logger.error(f"Error deleting documents in {self.collection_name}: {str(e)}")
            raise DatabaseError(f"Failed to delete documents: {str(e)}")
    
    # ==================== AGGREGATION ====================
    
    async def aggregate(self, pipeline: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Run aggregation pipeline.
        
        Args:
            pipeline: MongoDB aggregation pipeline
            
        Returns:
            Aggregation results
            
        Raises:
            DatabaseError: If aggregation fails
        """
        try:
            cursor = self.collection.aggregate(pipeline)
            results = await cursor.to_list(length=None)
            
            logger.debug(f"Aggregation completed in {self.collection_name}: {len(results)} results")
            return results
            
        except Exception as e:
            logger.error(f"Error in aggregation for {self.collection_name}: {str(e)}")
            raise DatabaseError(f"Failed to run aggregation: {str(e)}")
    
    async def distinct(self, field: str, filter_query: Dict[str, Any] = None) -> List[Any]:
        """
        Get distinct values for a field.
        
        Args:
            field: Field name
            filter_query: Optional filter
            
        Returns:
            List of distinct values
            
        Raises:
            DatabaseError: If query fails
        """
        try:
            if filter_query is None:
                filter_query = {}
            
            values = await self.collection.distinct(field, filter_query)
            return values
            
        except Exception as e:
            logger.error(f"Error getting distinct values in {self.collection_name}: {str(e)}")
            raise DatabaseError(f"Failed to get distinct values: {str(e)}")