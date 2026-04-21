from datetime import datetime
from typing import Dict

# Global tracker for user activity
LAST_INTERACTIONS: Dict[str, datetime] = {}

def update_activity(user_id: str):
    LAST_INTERACTIONS[user_id] = datetime.utcnow()
