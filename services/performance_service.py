from datetime import datetime, date
from typing import List, Dict, Optional
from bson import ObjectId
from core.performance_config import config
import logging

logger = logging.getLogger(__name__)

class PerformanceCalculationService:
    def __init__(self, db):
        self.db = db
        self.config = config
    
    # ============= EXISTING TASK SCORING (Keep as is) =============
    
    async def calculate_task_points(self, user_id: str, period: str) -> Dict:
        """Calculate points from task completion for a user in a period"""
        
        start_date, end_date = self.config.get_period_dates()
        
        tasks = await self.db.tasks.find({
            "assigned_to": user_id,
            "status": "completed",
            "completed_at": {
                "$gte": start_date,
                "$lte": end_date
            }
        }).to_list(length=None)
        
        if not tasks:
            return {
                "points": 0.0,
                "total_tasks": 0,
                "before_due": 0,
                "on_time": 0,
                "late": 0
            }
        
        total_points = 0.0
        before_due_count = 0
        on_time_count = 0
        late_count = 0
        
        for task in tasks:
            completed_at = task.get("completed_at")
            due_date = task.get("due_date")
            
            if not due_date:
                total_points += self.config.TASK_POINTS["no_due_date"]
                on_time_count += 1
            else:
                completed_date = completed_at.date() if isinstance(completed_at, datetime) else completed_at
                due_date_only = due_date.date() if isinstance(due_date, datetime) else due_date
                
                if completed_date < due_date_only:
                    total_points += self.config.TASK_POINTS["before_due_date"]
                    before_due_count += 1
                elif completed_date == due_date_only:
                    total_points += self.config.TASK_POINTS["on_time"]
                    on_time_count += 1
                else:
                    total_points += self.config.TASK_POINTS["late"]
                    late_count += 1
        
        # Normalize to max weight (as percentage of 70-point task output)
        max_possible = len(tasks) * self.config.TASK_POINTS["before_due_date"]
        normalized_points = (total_points / max_possible) * (self.config.TASK_OUTPUT_WEIGHT * self.config.TASK_COMPLETION_WEIGHT / 100) if max_possible > 0 else 0
        
        return {
            "points": round(normalized_points, 2),
            "total_tasks": len(tasks),
            "before_due": before_due_count,
            "on_time": on_time_count,
            "late": late_count
        }
    
    async def calculate_checkpoint_points(self, user_id: str, period: str) -> Dict:
        """Calculate points from checkpoints completed"""
        
        start_date, end_date = self.config.get_period_dates()
        
        user_tasks = await self.db.tasks.find({
            "assigned_to": user_id,
            "status": "completed",
            "completed_at": {
                "$gte": start_date,
                "$lte": end_date
            }
        }).to_list(length=None)
        
        if not user_tasks:
            return {
                "points": 0.0,
                "total_checkpoints": 0,
                "ahead": 0,
                "on_time": 0,
                "late": 0
            }
        
        project_ids = list(set(task["project_id"] for task in user_tasks))
        
        total_points = 0.0
        ahead_count = 0
        on_time_count = 0
        late_count = 0
        checkpoint_count = 0
        
        for project_id in project_ids:
            project = await self.db.projects.find_one({"_id": ObjectId(project_id)})
            if not project:
                continue
            
            checkpoints = project.get("checkpoints", [])
            
            for cp in checkpoints:
                completed_at = cp.get("completed_at")
                if not completed_at or cp["status"] != "completed":
                    continue
                
                if not (start_date <= completed_at <= end_date):
                    continue
                
                checkpoint_count += 1
                target_date = cp.get("target_date")
                
                if not target_date:
                    total_points += self.config.CHECKPOINT_POINTS["no_target_date"]
                    on_time_count += 1
                else:
                    completed_date = completed_at.date() if isinstance(completed_at, datetime) else completed_at
                    target_date_only = target_date.date() if isinstance(target_date, datetime) else target_date
                    
                    if completed_date < target_date_only:
                        total_points += self.config.CHECKPOINT_POINTS["ahead_of_schedule"]
                        ahead_count += 1
                    elif completed_date == target_date_only:
                        total_points += self.config.CHECKPOINT_POINTS["on_time"]
                        on_time_count += 1
                    else:
                        total_points += self.config.CHECKPOINT_POINTS["late"]
                        late_count += 1
        
        max_possible = checkpoint_count * self.config.CHECKPOINT_POINTS["ahead_of_schedule"]
        normalized_points = (total_points / max_possible) * (self.config.TASK_OUTPUT_WEIGHT * self.config.CHECKPOINT_PROGRESS_WEIGHT / 100) if max_possible > 0 else 0
        
        return {
            "points": round(normalized_points, 2),
            "total_checkpoints": checkpoint_count,
            "ahead": ahead_count,
            "on_time": on_time_count,
            "late": late_count
        }
    
    async def calculate_quality_points(self, user_id: str, period: str) -> Dict:
        """Calculate points from review quality"""
        
        start_date, end_date = self.config.get_period_dates()
        
        tasks = await self.db.tasks.find({
            "assigned_to": user_id,
            "status": "completed",
            "completed_at": {
                "$gte": start_date,
                "$lte": end_date
            }
        }).to_list(length=None)
        
        if not tasks:
            return {
                "points": 0.0,
                "first_review": 0,
                "one_revision": 0,
                "multiple_revisions": 0
            }
        
        total_points = 0.0
        first_review_count = 0
        one_revision_count = 0
        multiple_revision_count = 0
        
        for task in tasks:
            revision_count = await self.db.audit_logs.count_documents({
                "action_type": "task_reviewed",
                "details.task_id": str(task["_id"]),
                "details.review_status": "revision_needed"
            })
            
            if revision_count == 0:
                total_points += self.config.QUALITY_POINTS["first_review"]
                first_review_count += 1
            elif revision_count == 1:
                total_points += self.config.QUALITY_POINTS["one_revision"]
                one_revision_count += 1
            else:
                total_points += self.config.QUALITY_POINTS["multiple_revisions"]
                multiple_revision_count += 1
        
        max_possible = len(tasks) * self.config.QUALITY_POINTS["first_review"]
        normalized_points = (total_points / max_possible) * (self.config.TASK_OUTPUT_WEIGHT * self.config.QUALITY_REVIEW_WEIGHT / 100) if max_possible > 0 else 0
        
        return {
            "points": round(normalized_points, 2),
            "first_review": first_review_count,
            "one_revision": one_revision_count,
            "multiple_revisions": multiple_revision_count
        }
    
    # ============= NEW: ACTIVITY SCORING (30 points) =============
    
    def is_productive_app(self, app_name: str) -> bool:
        """Check if app is in productive list"""
        app_lower = app_name.lower()
        return any(prod.lower() in app_lower for prod in self.config.PRODUCTIVE_APPS)
    
    async def calculate_activity_score(self, user_id: str, period: str) -> Dict:
        """
        Calculate activity score (30 points max) based on:
        1. Total hours logged (15 points)
        2. Productive app percentage (15 points)
        """
        
        start_date, end_date = self.config.get_period_dates()
        
        logger.info(f"Calculating activity score for user {user_id}, period {period}")
        
        # Get all activity snapshots for this period
        activities = await self.db.activities.find({
            "employee_id": user_id,
            "recorded_at": {
                "$gte": start_date,
                "$lte": end_date
            }
        }).sort("recorded_at", 1).to_list(length=None)
        
        if not activities:
            logger.info(f"No activity data found for user {user_id}")
            return {
                "points": 0.0,
                "total_hours": 0.0,
                "productive_hours": 0.0,
                "productive_percentage": 0.0,
                "hours_score": 0.0,
                "productivity_score": 0.0,
                "insufficient_data": True
            }
        
        # Get latest snapshot for cumulative totals
        latest_activity = activities[-1]
        total_active_seconds = latest_activity.get("active_time_seconds", 0)
        total_active_hours = total_active_seconds / 3600
        
        # Aggregate application time from all snapshots
        app_time_map = {}
        for activity in activities:
            for app in activity.get("applications", []):
                app_name = app.get("application", "Unknown")
                time_spent = app.get("time_spent_seconds", 0)
                app_time_map[app_name] = app_time_map.get(app_name, 0) + time_spent
        
        # Calculate productive vs unproductive time
        productive_seconds = 0
        unproductive_seconds = 0
        
        for app_name, time_seconds in app_time_map.items():
            if self.is_productive_app(app_name):
                productive_seconds += time_seconds
            else:
                unproductive_seconds += time_seconds
        
        productive_hours = productive_seconds / 3600
        total_app_time = productive_seconds + unproductive_seconds
        productive_percentage = (productive_seconds / total_app_time * 100) if total_app_time > 0 else 0.0
        
        # Check minimum threshold
        if total_active_hours < self.config.MIN_ACTIVITY_HOURS_FOR_SCORING:
            logger.info(f"User {user_id} has insufficient activity hours: {total_active_hours}")
            return {
                "points": 0.0,
                "total_hours": round(total_active_hours, 2),
                "productive_hours": round(productive_hours, 2),
                "productive_percentage": round(productive_percentage, 2),
                "hours_score": 0.0,
                "productivity_score": 0.0,
                "insufficient_data": True
            }
        
        # ============= SCORING LOGIC =============
        
        # 1. Hours Score (15 points max)
        # Scale: MIN_MONTHLY_HOURS (120h) = 0 points, EXCELLENT_MONTHLY_HOURS (160h) = 15 points
        hours_ratio = min(
            (total_active_hours - self.config.MIN_MONTHLY_HOURS) / 
            (self.config.EXCELLENT_MONTHLY_HOURS - self.config.MIN_MONTHLY_HOURS),
            1.0
        )
        hours_score = max(0, hours_ratio * 15)  # 15 points max
        
        # 2. Productivity Score (15 points max)
        # Scale: MIN_PRODUCTIVE_PERCENTAGE (50%) = 0 points, EXCELLENT_PRODUCTIVE_PERCENTAGE (80%) = 15 points
        if productive_percentage < self.config.MIN_PRODUCTIVE_PERCENTAGE:
            productivity_score = 0.0
        else:
            productivity_ratio = min(
                (productive_percentage - self.config.MIN_PRODUCTIVE_PERCENTAGE) / 
                (self.config.EXCELLENT_PRODUCTIVE_PERCENTAGE - self.config.MIN_PRODUCTIVE_PERCENTAGE),
                1.0
            )
            productivity_score = productivity_ratio * 15  # 15 points max
        
        # Total activity score
        total_activity_points = hours_score + productivity_score
        
        logger.info(f"Activity score for {user_id}: {total_activity_points:.2f} (Hours: {hours_score:.2f}, Productivity: {productivity_score:.2f})")
        
        return {
            "points": round(total_activity_points, 2),
            "total_hours": round(total_active_hours, 2),
            "productive_hours": round(productive_hours, 2),
            "productive_percentage": round(productive_percentage, 2),
            "hours_score": round(hours_score, 2),
            "productivity_score": round(productivity_score, 2),
            "insufficient_data": False
        }
    
    # ============= INTEGRATED TOTAL SCORE (70% Tasks + 30% Activity) =============
    
    async def calculate_total_score(self, user_id: str, period: str) -> Dict:
        """Calculate integrated performance score (70% task output + 30% activity)"""
        
        logger.info(f"Calculating INTEGRATED performance for user {user_id}, period {period}")
        
        # Get task output components (70% total)
        task_data = await self.calculate_task_points(user_id, period)
        checkpoint_data = await self.calculate_checkpoint_points(user_id, period)
        quality_data = await self.calculate_quality_points(user_id, period)
        
        # Get activity score (30% total)
        activity_data = await self.calculate_activity_score(user_id, period)
        
        # Check minimum thresholds
        if task_data["total_tasks"] < self.config.MIN_TASKS_FOR_SCORING:
            logger.info(f"User {user_id} has insufficient tasks ({task_data['total_tasks']})")
            return {
                "total_points": 0.0,
                "task_output_points": 0.0,
                "activity_points": 0.0,
                "color_tier": "unranked",
                "task_data": task_data,
                "checkpoint_data": checkpoint_data,
                "quality_data": quality_data,
                "activity_data": activity_data,
                "insufficient_activity": True,
                "reason": "Insufficient completed tasks"
            }
        
        if activity_data.get("insufficient_data"):
            logger.info(f"User {user_id} has insufficient activity data")
            return {
                "total_points": 0.0,
                "task_output_points": 0.0,
                "activity_points": 0.0,
                "color_tier": "unranked",
                "task_data": task_data,
                "checkpoint_data": checkpoint_data,
                "quality_data": quality_data,
                "activity_data": activity_data,
                "insufficient_activity": True,
                "reason": "Insufficient activity hours"
            }
        
        # Calculate task output score (70 points max)
        task_output_points = (
            task_data["points"] + 
            checkpoint_data["points"] + 
            quality_data["points"]
        )
        
        # Activity score (30 points max)
        activity_points = activity_data["points"]
        
        # Total score (100 points max)
        total_points = task_output_points + activity_points
        
        logger.info(f"User {user_id} final score: {total_points:.2f} (Task: {task_output_points:.2f} + Activity: {activity_points:.2f})")
        
        return {
            "total_points": round(total_points, 2),
            "task_output_points": round(task_output_points, 2),
            "activity_points": round(activity_points, 2),
            "task_data": task_data,
            "checkpoint_data": checkpoint_data,
            "quality_data": quality_data,
            "activity_data": activity_data,
            "insufficient_activity": False
        }
    
    # ============= COLOR TIER ASSIGNMENT (Keep same logic) =============
    
    async def assign_color_tiers(self, period: str) -> List[Dict]:
        """Calculate scores for all active employees and assign color tiers"""
        
        logger.info(f"Assigning color tiers for period {period}")
        
        employees = await self.db.users.find({
            "role": {"$in": ["employee", "team_lead"]},
            "is_active": True
        }).to_list(length=None)
        
        if not employees:
            return []
        
        scores = []
        for employee in employees:
            user_id = str(employee["_id"])
            score_data = await self.calculate_total_score(user_id, period)
            
            if not score_data.get("insufficient_activity"):
                scores.append({
                    "user_id": user_id,
                    "total_points": score_data["total_points"],
                    "task_output_points": score_data["task_output_points"],
                    "activity_points": score_data["activity_points"],
                    "task_data": score_data["task_data"],
                    "checkpoint_data": score_data["checkpoint_data"],
                    "quality_data": score_data["quality_data"],
                    "activity_data": score_data["activity_data"]
                })
        
        if not scores:
            logger.info("No employees with sufficient activity")
            return []
        
        # Sort by total points (descending)
        scores.sort(key=lambda x: x["total_points"], reverse=True)
        
        total_employees = len(scores)
        
        # Assign tiers based on percentile
        for idx, score in enumerate(scores):
            percentile = ((total_employees - idx) / total_employees) * 100
            score["tier_percentile"] = round(percentile, 2)
            
            if percentile >= (100 - self.config.COLOR_TIERS["elite"]["percentile_top"]):
                score["color_tier"] = "elite"
            elif percentile >= (100 - self.config.COLOR_TIERS["standard"]["percentile_top"]):
                score["color_tier"] = "standard"
            elif percentile >= (100 - self.config.COLOR_TIERS["support"]["percentile_top"]):
                score["color_tier"] = "support"
            else:
                score["color_tier"] = "below_average"
        
        # Save to database
        for score in scores:
            await self.save_performance_score(score, period)
        
        logger.info(f"Assigned tiers to {len(scores)} employees")
        return scores
    
    async def save_performance_score(self, score_data: Dict, period: str):
        """Save or update integrated performance score"""
        
        existing = await self.db.performance_scores.find_one({
            "user_id": score_data["user_id"],
            "period": period
        })
        
        performance_record = {
            "user_id": score_data["user_id"],
            "period": period,
            
            # Overall scores
            "total_points": score_data["total_points"],
            "task_output_points": score_data["task_output_points"],
            "activity_points": score_data["activity_points"],
            
            # Task breakdown
            "task_completion_points": score_data["task_data"]["points"],
            "checkpoint_progress_points": score_data["checkpoint_data"]["points"],
            "quality_review_points": score_data["quality_data"]["points"],
            
            # Task statistics
            "total_tasks_completed": score_data["task_data"]["total_tasks"],
            "tasks_before_due": score_data["task_data"]["before_due"],
            "tasks_on_time": score_data["task_data"]["on_time"],
            "tasks_late": score_data["task_data"]["late"],
            
            "total_checkpoints_completed": score_data["checkpoint_data"]["total_checkpoints"],
            "checkpoints_ahead": score_data["checkpoint_data"]["ahead"],
            "checkpoints_on_time": score_data["checkpoint_data"]["on_time"],
            "checkpoints_late": score_data["checkpoint_data"]["late"],
            
            "first_review_approvals": score_data["quality_data"]["first_review"],
            "one_revision_approvals": score_data["quality_data"]["one_revision"],
            "multiple_revision_approvals": score_data["quality_data"]["multiple_revisions"],
            
            # Activity statistics
            "activity_total_hours": score_data["activity_data"]["total_hours"],
            "activity_productive_hours": score_data["activity_data"]["productive_hours"],
            "activity_productive_percentage": score_data["activity_data"]["productive_percentage"],
            "activity_hours_score": score_data["activity_data"]["hours_score"],
            "activity_productivity_score": score_data["activity_data"]["productivity_score"],
            
            # Tier assignment
            "color_tier": score_data["color_tier"],
            "tier_percentile": score_data["tier_percentile"],
            
            "last_calculated": datetime.utcnow(),
            "calculation_version": "2.0"  # Updated version for integrated system
        }
        
        if existing:
            performance_record["updated_at"] = datetime.utcnow()
            await self.db.performance_scores.update_one(
                {"_id": existing["_id"]},
                {"$set": performance_record}
            )
        else:
            performance_record["created_at"] = datetime.utcnow()
            await self.db.performance_scores.insert_one(performance_record)