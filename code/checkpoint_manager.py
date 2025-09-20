"""Checkpoint management for scraping progress."""
import json
from pathlib import Path
from typing import Dict, Optional
from datetime import datetime

class CheckpointManager:
    def __init__(self, checkpoint_file: str = "scraping_checkpoint.json"):
        self.checkpoint_file = Path(checkpoint_file)
        self.checkpoint_data = self._load_checkpoint()
        
    def _load_checkpoint(self) -> Dict:
        """Load the last checkpoint if it exists."""
        if self.checkpoint_file.exists():
            try:
                with open(self.checkpoint_file, 'r') as f:
                    return json.load(f)
            except json.JSONDecodeError:
                print("[WARNING] Corrupt checkpoint file, starting fresh")
                return self._create_initial_checkpoint()
        return self._create_initial_checkpoint()
    
    def _create_initial_checkpoint(self) -> Dict:
        """Create a fresh checkpoint structure."""
        return {
            "last_updated": datetime.now().isoformat(),
            "courts_completed": [],
            "current_court": None,
            "current_page": 1,
            "cases_processed": 0,
            "total_cases": 0
        }
    
    def save_checkpoint(self, court_name: str, current_page: int, cases_processed: int,
                       total_cases: Optional[int] = None) -> None:
        """Update the checkpoint with current progress."""
        self.checkpoint_data["last_updated"] = datetime.now().isoformat()
        self.checkpoint_data["current_court"] = court_name
        self.checkpoint_data["current_page"] = current_page
        self.checkpoint_data["cases_processed"] = cases_processed
        if total_cases is not None:
            self.checkpoint_data["total_cases"] = total_cases
            
        # Write checkpoint to file
        with open(self.checkpoint_file, 'w') as f:
            json.dump(self.checkpoint_data, f, indent=2)
            
    def mark_court_complete(self, court_name: str) -> None:
        """Mark a court as completed."""
        if court_name not in self.checkpoint_data["courts_completed"]:
            self.checkpoint_data["courts_completed"].append(court_name)
            self.checkpoint_data["current_court"] = None
            self.checkpoint_data["current_page"] = 1
            self.save_checkpoint(None, 1, self.checkpoint_data["cases_processed"])
            
    def is_court_completed(self, court_name: str) -> bool:
        """Check if a court has been completed."""
        return court_name in self.checkpoint_data["courts_completed"]
    
    def get_resume_point(self) -> tuple[Optional[str], int]:
        """Get the court and page number to resume from."""
        return (
            self.checkpoint_data["current_court"],
            self.checkpoint_data["current_page"]
        )
    
    def get_completed_courts(self) -> list[str]:
        """Get list of completed courts."""
        return self.checkpoint_data["courts_completed"]