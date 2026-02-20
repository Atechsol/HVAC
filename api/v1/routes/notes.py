from fastapi import APIRouter, Depends, HTTPException, status
from api.v1.deps import get_current_user, get_database
from schemas.note import NoteCreate, NoteUpdate, NoteResponse, NoteSearchResponse
from bson import ObjectId
from typing import List, Optional
from datetime import datetime
from utils.timezone import now_ist, get_ist_date_string, parse_ist_datetime

router = APIRouter(prefix="/notes", tags=["Personal Notes"])

# ============= HELPER FUNCTIONS =============

async def get_task_details(task_id: str, db):
    """Get task details"""
    try:
        return await db.tasks.find_one({"_id": ObjectId(task_id)})
    except:
        return None

async def get_project_details(project_id: str, db):
    """Get project details"""
    try:
        return await db.projects.find_one({"_id": ObjectId(project_id)})
    except:
        return None

async def build_note_response(note: dict, db) -> NoteResponse:
    """Build note response with context details"""
    
    task_title = None
    if note.get("task_id"):
        task = await get_task_details(note["task_id"], db)
        task_title = task["title"] if task else None
    
    project_name = None
    if note.get("project_id"):
        project = await get_project_details(note["project_id"], db)
        project_name = project["project_name"] if project else None
    
    return NoteResponse(
        id=str(note["_id"]),
        user_id=note["user_id"],
        title=note["title"],
        content=note["content"],
        task_id=note.get("task_id"),
        task_title=task_title,
        project_id=note.get("project_id"),
        project_name=project_name,
        tags=note.get("tags", []),
        category=note.get("category"),
        is_pinned=note.get("is_pinned", False),
        created_at=note["created_at"],
        updated_at=note.get("updated_at")
    )

# ============= NOTE CRUD =============

@router.post("/", response_model=NoteResponse, status_code=status.HTTP_201_CREATED)
async def create_note(
    note_data: NoteCreate,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Create a personal note (all users can create their own notes)"""
    
    # Verify task/project access if linked
    if note_data.task_id:
        task = await get_task_details(note_data.task_id, db)
        if not task:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Task not found"
            )
        # Verify user has access to this task
        if current_user["role"] == "employee":
            if task["assigned_to"] != str(current_user["_id"]):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You don't have access to this task"
                )
    
    if note_data.project_id:
        project = await get_project_details(note_data.project_id, db)
        if not project:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Project not found"
            )
        # Verify user has access to this project
        if current_user["role"] == "team_lead":
            if project["assigned_to_team_lead"] != str(current_user["_id"]):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You don't have access to this project"
                )
        elif current_user["role"] == "employee":
            # Employee must have tasks in this project
            has_task = await db.tasks.find_one({
                "project_id": note_data.project_id,
                "assigned_to": str(current_user["_id"])
            })
            if not has_task:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You don't have access to this project"
                )
    
    # Create note
    new_note = {
        "user_id": str(current_user["_id"]),
        "title": note_data.title,
        "content": note_data.content,
        "task_id": note_data.task_id,
        "project_id": note_data.project_id,
        "tags": note_data.tags,
        "category": note_data.category,
        "is_pinned": note_data.is_pinned,
        "created_at": now_ist(),
        "updated_at": None,
        "is_deleted": False,
        "deleted_at": None
    }
    
    result = await db.notes.insert_one(new_note)
    note_id = str(result.inserted_id)
    
    # Create audit log
    await db.audit_logs.insert_one({
        "action_type": "note_created",
        "performed_by": str(current_user["_id"]),
        "user_role": current_user["role"],
        "details": {
            "note_id": note_id,
            "title": note_data.title,
            "has_tags": len(note_data.tags) > 0
        },
        "timestamp": now_ist()
    })
    
    created_note = await db.notes.find_one({"_id": result.inserted_id})
    return await build_note_response(created_note, db)

@router.get("/my-notes", response_model=List[NoteResponse])
async def get_my_notes(
    category: Optional[str] = None,
    tag: Optional[str] = None,
    pinned_only: bool = False,
    task_id: Optional[str] = None,
    project_id: Optional[str] = None,
    limit: int = 100,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Get all notes for current user (PERSONAL ONLY).
    Users can only see their own notes.
    """
    
    query = {
        "user_id": str(current_user["_id"]),
        "is_deleted": False
    }
    
    if category:
        query["category"] = category
    
    if tag:
        query["tags"] = tag
    
    if pinned_only:
        query["is_pinned"] = True
    
    if task_id:
        query["task_id"] = task_id
    
    if project_id:
        query["project_id"] = project_id
    
    # Sort: pinned first, then by updated/created date
    notes = await db.notes.find(query).sort([
        ("is_pinned", -1),
        ("updated_at", -1),
        ("created_at", -1)
    ]).limit(limit).to_list(length=None)
    
    result = []
    for note in notes:
        result.append(await build_note_response(note, db))
    
    return result

@router.get("/{note_id}", response_model=NoteResponse)
async def get_note_details(
    note_id: str,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get specific note details (user can only access their own notes)"""
    
    try:
        note = await db.notes.find_one({"_id": ObjectId(note_id)})
    except:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid note ID"
        )
    
    if not note:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Note not found"
        )
    
    # Verify ownership
    if note["user_id"] != str(current_user["_id"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only access your own notes"
        )
    
    return await build_note_response(note, db)

@router.patch("/{note_id}", response_model=NoteResponse)
async def update_note(
    note_id: str,
    note_data: NoteUpdate,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Update note (user can only update their own notes)"""
    
    try:
        note = await db.notes.find_one({"_id": ObjectId(note_id)})
    except:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid note ID"
        )
    
    if not note:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Note not found"
        )
    
    # Verify ownership
    if note["user_id"] != str(current_user["_id"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only update your own notes"
        )
    
    # Build update data
    update_data = {}
    
    if note_data.title is not None:
        update_data["title"] = note_data.title
    
    if note_data.content is not None:
        update_data["content"] = note_data.content
    
    if note_data.task_id is not None:
        # Verify task access if changing
        if note_data.task_id:
            task = await get_task_details(note_data.task_id, db)
            if not task:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Task not found"
                )
        update_data["task_id"] = note_data.task_id
    
    if note_data.project_id is not None:
        # Verify project access if changing
        if note_data.project_id:
            project = await get_project_details(note_data.project_id, db)
            if not project:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail="Project not found"
                )
        update_data["project_id"] = note_data.project_id
    
    if note_data.tags is not None:
        update_data["tags"] = note_data.tags
    
    if note_data.category is not None:
        update_data["category"] = note_data.category
    
    if note_data.is_pinned is not None:
        update_data["is_pinned"] = note_data.is_pinned
    
    if update_data:
        update_data["updated_at"] = now_ist()
        await db.notes.update_one(
            {"_id": ObjectId(note_id)},
            {"$set": update_data}
        )
        
        # Create audit log
        await db.audit_logs.insert_one({
            "action_type": "note_updated",
            "performed_by": str(current_user["_id"]),
            "user_role": current_user["role"],
            "details": {
                "note_id": note_id,
                "updated_fields": list(update_data.keys())
            },
            "timestamp": now_ist()
        })
    
    # Get updated note
    updated_note = await db.notes.find_one({"_id": ObjectId(note_id)})
    return await build_note_response(updated_note, db)

@router.delete("/{note_id}")
async def delete_note(
    note_id: str,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Soft delete note (user can only delete their own notes)"""
    
    try:
        note = await db.notes.find_one({"_id": ObjectId(note_id)})
    except:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid note ID"
        )
    
    if not note:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Note not found"
        )
    
    # Verify ownership
    if note["user_id"] != str(current_user["_id"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only delete your own notes"
        )
    
    await db.notes.update_one(
        {"_id": ObjectId(note_id)},
        {"$set": {"is_deleted": True, "deleted_at": now_ist()}}
    )
    
    # Create audit log
    await db.audit_logs.insert_one({
        "action_type": "note_deleted",
        "performed_by": str(current_user["_id"]),
        "user_role": current_user["role"],
        "details": {
            "note_id": note_id,
            "note_title": note["title"]
        },
        "timestamp": now_ist()
    })
    
    return {"message": "Note deleted successfully"}

# ============= NOTE SEARCH & FILTERING =============

@router.get("/search/query", response_model=NoteSearchResponse)
async def search_notes(
    q: str,
    category: Optional[str] = None,
    tag: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """
    Search user's personal notes by title or content.
    Full-text search within user's own notes only.
    """
    
    if not q or len(q.strip()) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Search query must be at least 2 characters"
        )
    
    # Build query
    query = {
        "user_id": str(current_user["_id"]),
        "is_deleted": False,
        "$or": [
            {"title": {"$regex": q, "$options": "i"}},
            {"content": {"$regex": q, "$options": "i"}}
        ]
    }
    
    if category:
        query["category"] = category
    
    if tag:
        query["tags"] = tag
    
    # Count total results
    total = await db.notes.count_documents(query)
    
    # Paginate
    skip = (page - 1) * page_size
    notes = await db.notes.find(query).sort([
        ("is_pinned", -1),
        ("updated_at", -1)
    ]).skip(skip).limit(page_size).to_list(length=None)
    
    result = []
    for note in notes:
        result.append(await build_note_response(note, db))
    
    return NoteSearchResponse(
        notes=result,
        total=total,
        page=page,
        page_size=page_size
    )

@router.get("/tags/list")
async def get_my_tags(
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get list of all unique tags used by current user"""
    
    tags = await db.notes.distinct("tags", {
        "user_id": str(current_user["_id"]),
        "is_deleted": False
    })
    
    # Count notes per tag
    tag_counts = []
    for tag in tags:
        count = await db.notes.count_documents({
            "user_id": str(current_user["_id"]),
            "tags": tag,
            "is_deleted": False
        })
        tag_counts.append({"tag": tag, "count": count})
    
    # Sort by count descending
    tag_counts.sort(key=lambda x: x["count"], reverse=True)
    
    return {"tags": tag_counts}

@router.get("/categories/list")
async def get_my_categories(
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get list of all categories used by current user"""
    
    categories = await db.notes.distinct("category", {
        "user_id": str(current_user["_id"]),
        "is_deleted": False,
        "category": {"$ne": None}
    })
    
    # Count notes per category
    category_counts = []
    for category in categories:
        count = await db.notes.count_documents({
            "user_id": str(current_user["_id"]),
            "category": category,
            "is_deleted": False
        })
        category_counts.append({"category": category, "count": count})
    
    # Sort by count descending
    category_counts.sort(key=lambda x: x["count"], reverse=True)
    
    return {"categories": category_counts}

@router.patch("/{note_id}/pin")
async def toggle_note_pin(
    note_id: str,
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Toggle pin status of a note"""
    
    try:
        note = await db.notes.find_one({"_id": ObjectId(note_id)})
    except:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid note ID"
        )
    
    if not note:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Note not found"
        )
    
    # Verify ownership
    if note["user_id"] != str(current_user["_id"]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only pin your own notes"
        )
    
    new_pin_status = not note.get("is_pinned", False)
    
    await db.notes.update_one(
        {"_id": ObjectId(note_id)},
        {"$set": {"is_pinned": new_pin_status, "updated_at": now_ist()}}
    )
    
    return {
        "message": f"Note {'pinned' if new_pin_status else 'unpinned'}",
        "is_pinned": new_pin_status
    }

@router.get("/stats/summary")
async def get_notes_stats(
    current_user: dict = Depends(get_current_user),
    db = Depends(get_database)
):
    """Get statistics about user's notes"""
    
    total_notes = await db.notes.count_documents({
        "user_id": str(current_user["_id"]),
        "is_deleted": False
    })
    
    pinned_notes = await db.notes.count_documents({
        "user_id": str(current_user["_id"]),
        "is_pinned": True,
        "is_deleted": False
    })
    
    # Count by category
    categories = await db.notes.distinct("category", {
        "user_id": str(current_user["_id"]),
        "is_deleted": False,
        "category": {"$ne": None}
    })
    
    # Count linked notes
    task_linked = await db.notes.count_documents({
        "user_id": str(current_user["_id"]),
        "task_id": {"$ne": None},
        "is_deleted": False
    })
    
    project_linked = await db.notes.count_documents({
        "user_id": str(current_user["_id"]),
        "project_id": {"$ne": None},
        "is_deleted": False
    })
    
    # Most used tags
    all_tags = await db.notes.distinct("tags", {
        "user_id": str(current_user["_id"]),
        "is_deleted": False
    })
    
    return {
        "total_notes": total_notes,
        "pinned_notes": pinned_notes,
        "total_categories": len(categories),
        "total_tags": len(all_tags),
        "task_linked_notes": task_linked,
        "project_linked_notes": project_linked
    }