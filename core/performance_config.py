"""
Performance scoring configuration for SMC.
Combines task output (70%) with activity tracking (30%)
"""

from datetime import datetime

class PerformanceConfig:
    """Performance calculation configuration"""
    
    # ============= CALCULATION PERIOD =============
    CALCULATION_PERIOD = "monthly"  # "daily", "weekly", "monthly"
    
    # ============= COMPONENT WEIGHTS =============
    TASK_OUTPUT_WEIGHT = 70  # 70% from task/checkpoint/quality
    ACTIVITY_SCORE_WEIGHT = 30  # 30% from activity tracking
    
    # ============= TASK OUTPUT BREAKDOWN (70 points total) =============
    # These are percentages of the 70-point task output component
    TASK_COMPLETION_WEIGHT = 50  # 50% of 70 = 35 points
    CHECKPOINT_PROGRESS_WEIGHT = 30  # 30% of 70 = 21 points
    QUALITY_REVIEW_WEIGHT = 20  # 20% of 70 = 14 points
    
    # ============= TASK COMPLETION SCORING =============
    TASK_POINTS = {
        "before_due_date": 50,
        "on_time": 30,
        "late": 0,
        "no_due_date": 30
    }
    
    # ============= CHECKPOINT PROGRESS SCORING =============
    CHECKPOINT_POINTS = {
        "ahead_of_schedule": 30,
        "on_time": 20,
        "late": 10,
        "no_target_date": 20
    }
    
    # ============= QUALITY/REVIEW SCORING =============
    QUALITY_POINTS = {
        "first_review": 20,
        "one_revision": 10,
        "multiple_revisions": 5
    }
    
    # ============= ACTIVITY SCORING (30 points) =============
    # Productive apps list (customize for your marketing team)
    PRODUCTIVE_APPS = [
        # Design & Creative
        "photoshop", "illustrator", "indesign", "premiere", "after effects",
        "canva", "figma", "sketch", "adobe xd",
        
        # Marketing & Analytics
        "google analytics", "semrush", "ahrefs", "hubspot", "mailchimp",
        "hootsuite", "buffer", "sprout social",
        
        # Development & Code
        "code.exe", "visual studio", "pycharm", "webstorm", "sublime",
        "atom", "vs code", "vscode",
        
        # Office & Productivity
        "word", "excel", "powerpoint", "outlook", "onenote",
        "google docs", "google sheets", "notion", "trello", "asana",
        "slack", "teams", "zoom",
        
        # Browsers (work-related sites)
        "github.com", "stackoverflow.com", "linkedin.com"
    ]
    
    # Time-based activity thresholds (monthly)
    MIN_MONTHLY_HOURS = 120  # Minimum expected hours (30 days × 4 hours/day)
    EXCELLENT_MONTHLY_HOURS = 160  # Excellent activity (30 days × 5.3 hours/day)
    
    # Productive time percentage thresholds
    MIN_PRODUCTIVE_PERCENTAGE = 50  # Minimum 50% time on productive apps
    EXCELLENT_PRODUCTIVE_PERCENTAGE = 80  # 80%+ is excellent
    
    # ============= COLOR TIER PERCENTILES =============
    COLOR_TIERS = {
        "elite": {
            "name": "Elite",
            "color": "green",
            "emoji": "🟢",
            "percentile_top": 10,
            "description": "Outstanding Performance"
        },
        "standard": {
            "name": "Standard",
            "color": "blue",
            "emoji": "🔵",
            "percentile_top": 70,
            "description": "Solid Performance"
        },
        "support": {
            "name": "Support",
            "color": "yellow",
            "emoji": "🟡",
            "percentile_top": 95,
            "description": "Needs Improvement"
        },
        "below_average": {
            "name": "Below Average",
            "color": "orange",
            "emoji": "🟠",
            "percentile_top": 100,
            "description": "Requires Attention"
        }
    }
    
    # ============= MINIMUM ACTIVITY THRESHOLD =============
    MIN_TASKS_FOR_SCORING = 1
    MIN_ACTIVITY_HOURS_FOR_SCORING = 40  # Minimum 40 hours logged in month
    
    # ============= SCORING PERIOD =============
    @staticmethod
    def get_current_period():
        """Get current scoring period (year-month)"""
        now = datetime.now()
        return f"{now.year}-{now.month:02d}"
    
    @staticmethod
    def get_period_dates():
        """Get start and end dates for current period"""
        now = datetime.now()
        if PerformanceConfig.CALCULATION_PERIOD == "monthly":
            from calendar import monthrange
            start_date = datetime(now.year, now.month, 1)
            last_day = monthrange(now.year, now.month)[1]
            end_date = datetime(now.year, now.month, last_day, 23, 59, 59)
            return start_date, end_date
        return None, None

config = PerformanceConfig()