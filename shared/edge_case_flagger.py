"""
Edge case detection and flagging utilities for manual review.
"""

import os
import json
from datetime import datetime
from typing import Dict, List, Any, Optional
from collections import defaultdict
from .logger import setup_logger

logger = setup_logger("edge_case_flagger")


class EdgeCaseFlagger:
    """Detects and flags edge cases for manual review."""
    
    def __init__(self, output_dir: str = "."):
        """
        Initialize edge case flagger.
        
        Args:
            output_dir: Directory to save flagged case files
        """
        self.output_dir = output_dir
        self.flagged_cases = defaultdict(list)
    
    def flag_executive_uncertain_match(
        self, group_id: int, records: List[Dict], 
        similarity_score: float, threshold_low: float = 75.0, 
        threshold_high: float = 85.0
    ) -> bool:
        """
        Flag executive groups with uncertain similarity scores.
        
        Args:
            group_id: Unique group identifier
            records: List of records in the group
            similarity_score: Average similarity score for the group
            threshold_low: Lower threshold for uncertainty
            threshold_high: Upper threshold for uncertainty
            
        Returns:
            True if flagged, False otherwise
        """
        if threshold_low <= similarity_score < threshold_high:
            self.flagged_cases['executive_uncertain'].append({
                'group_id': group_id,
                'records': records,
                'similarity_score': similarity_score,
                'type': 'uncertain_match'
            })
            return True
        return False
    
    def flag_unmatched_company(
        self, company_name: str, ticker: Optional[str] = None,
        match_attempts: Optional[List[Dict]] = None
    ):
        """
        Flag companies that couldn't be matched to Firebase.
        
        Args:
            company_name: Company name that couldn't be matched
            ticker: Optional ticker symbol
            match_attempts: Optional list of attempted matches with scores
        """
        self.flagged_cases['unmatched_companies'].append({
            'company_name': company_name,
            'ticker': ticker,
            'match_attempts': match_attempts or [],
            'type': 'unmatched_company'
        })
    
    def flag_company_issue_count(
        self, company_id: str, issue_count: int, expected_count: int = 8
    ):
        """
        Flag companies with incorrect issue counts.
        
        Args:
            company_id: Company ID
            issue_count: Actual issue count
            expected_count: Expected issue count (default: 8)
        """
        if issue_count != expected_count:
            self.flagged_cases['company_issue_counts'].append({
                'company_id': company_id,
                'issue_count': issue_count,
                'expected_count': expected_count,
                'type': 'incorrect_issue_count'
            })
    
    def flag_unmatched_politician(
        self, politician_name: str, match_attempts: Optional[List[Dict]] = None
    ):
        """
        Flag politicians that couldn't be matched to existing IDs.
        
        Args:
            politician_name: Politician name that couldn't be matched
            match_attempts: Optional list of attempted matches with scores
        """
        self.flagged_cases['unmatched_politicians'].append({
            'politician_name': politician_name,
            'match_attempts': match_attempts or [],
            'type': 'unmatched_politician'
        })
    
    def export_flagged_cases(self, prefix: str = "flagged_cases") -> Optional[str]:
        """
        Export all flagged cases to a JSON file.
        
        Args:
            prefix: Filename prefix
            
        Returns:
            Path to exported file, or None if no cases to export
        """
        if not any(self.flagged_cases.values()):
            return None
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = os.path.join(self.output_dir, f"{prefix}_{timestamp}.json")
        
        export_data = {
            "export_info": {
                "timestamp": datetime.now().isoformat(),
                "total_cases": sum(len(cases) for cases in self.flagged_cases.values())
            },
            "flagged_cases": dict(self.flagged_cases)
        }
        
        try:
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(export_data, f, indent=2, ensure_ascii=False, default=str)
            
            logger.info(f"Exported {export_data['export_info']['total_cases']} edge cases to: {filename}")
            return filename
        except Exception as e:
            logger.error(f"Failed to export flagged cases: {str(e)}")
            return None
    
    def get_summary(self) -> Dict[str, int]:
        """
        Get summary of flagged cases by type.
        
        Returns:
            Dictionary mapping case types to counts
        """
        return {
            case_type: len(cases) 
            for case_type, cases in self.flagged_cases.items()
        }
    
    def clear(self):
        """Clear all flagged cases."""
        self.flagged_cases.clear()
