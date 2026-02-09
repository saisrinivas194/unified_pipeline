"""
Politician Issues Pipeline - Ingests politician issue ratings from Snowflake.
"""

import os
import sys
from typing import Dict, List, Optional
from firebase_admin import db

# Handle imports - works both as package and standalone
try:
    from ..shared.firebase_connector import FirebaseConnector
    from ..shared.snowflake_connector import SnowflakeConnector
    from ..shared.entity_matcher import EntityMatcher
    from ..shared.edge_case_flagger import EdgeCaseFlagger
except ImportError:
    # If relative imports fail, try absolute imports
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from shared.firebase_connector import FirebaseConnector
    from shared.snowflake_connector import SnowflakeConnector
    from shared.entity_matcher import EntityMatcher
    from shared.edge_case_flagger import EdgeCaseFlagger


class PoliticianMapping:
    """Manages politician name to ID mappings."""
    
    def __init__(self, mapping_file: str = "politician_mapping.json"):
        import json
        self.mapping_file = mapping_file
        self.mappings = self._load_mappings()
    
    def _load_mappings(self) -> Dict[str, str]:
        import json
        import os
        if os.path.exists(self.mapping_file):
            try:
                with open(self.mapping_file, 'r') as f:
                    return json.load(f)
            except:
                return {}
        return {}
    
    def _save_mappings(self):
        import json
        with open(self.mapping_file, 'w') as f:
            json.dump(self.mappings, f, indent=2)
    
    def get_politician_id(self, politician_name: str) -> Optional[str]:
        """Get politician ID from mapping file."""
        normalized = EntityMatcher.normalize_person_name(politician_name)
        for stored_name, pid in self.mappings.items():
            if EntityMatcher.normalize_person_name(stored_name) == normalized:
                return pid
        return None
    
    def add_mapping(self, politician_name: str, politician_id: str):
        """Add a new mapping."""
        self.mappings[politician_name] = politician_id
        self._save_mappings()


class PoliticianIssuesPipeline:
    """Pipeline for processing politician issue ratings."""
    
    def __init__(self, flagger: Optional[EdgeCaseFlagger] = None):
        """
        Initialize politician issues pipeline.
        
        Args:
            flagger: Optional edge case flagger for manual review
        """
        self.flagger = flagger or EdgeCaseFlagger()
        self.firebase_ref = None
        self.snowflake = None
        self.politician_mapping = PoliticianMapping()
        self.politicians_index = {}
    
    def run(self, view_name: Optional[str] = None) -> bool:
        """
        Run the politician issues pipeline.
        
        Args:
            view_name: Snowflake view name (defaults to env var)
            
        Returns:
            True if pipeline completed successfully
        """
        print("=" * 80)
        print("POLITICIAN ISSUES PIPELINE")
        print("=" * 80)
        
        try:
            # Initialize connections
            self.firebase_ref = FirebaseConnector.initialize()
            if not self.firebase_ref:
                return False
            
            self.snowflake = SnowflakeConnector()
            if not self.snowflake.connect():
                return False
            
            # Load politicians index
            print("\nStep 1: Loading politicians index...")
            self._load_politicians_index()
            
            # Build and execute query
            print("\nStep 2: Fetching data from Snowflake...")
            if not view_name:
                view_name = os.getenv('SNOWFLAKE_VIEW', 
                                     'ANALYTICS.MRT_ADMIN.CANDIDATE_ISSUE_RATINGS__CURRENT')
            
            query = self._build_unpivot_query(view_name)
            issues_data = self.snowflake.execute_query(query)
            
            if not issues_data:
                print("ERROR: No data retrieved from Snowflake")
                return False
            
            # Process and transform data
            print("\nStep 3: Processing and transforming data...")
            politician_issues = self._process_issues_data(issues_data)
            
            # Upload to Firebase
            print("\nStep 4: Uploading to Firebase...")
            self._upload_to_firebase(politician_issues)
            
            # Export flagged cases
            self.flagger.export_flagged_cases("politician_issues_flagged")
            
            print("\nSUCCESS: Politician issues pipeline completed")
            return True
            
        except Exception as e:
            print(f"\nERROR: Politician issues pipeline failed: {str(e)}")
            import traceback
            traceback.print_exc()
            return False
        finally:
            if self.snowflake:
                self.snowflake.close()
    
    def _load_politicians_index(self):
        """Load existing politicians from Firebase for matching."""
        try:
            politicians_path = os.getenv('FIREBASE_POLITICIANS_PATH', '/politicians')
            snap = db.reference(politicians_path).get() or {}
            
            if not isinstance(snap, dict):
                return
            
            for politician_id, payload in snap.items():
                if not isinstance(payload, dict):
                    continue
                name = (payload.get("name") or payload.get("full_name") or 
                       payload.get("politician_name") or payload.get("display_name"))
                if isinstance(name, str) and name.strip():
                    normalized = EntityMatcher.normalize_person_name(name)
                    self.politicians_index[normalized] = politician_id
            
            print(f"  Loaded {len(self.politicians_index)} politicians for matching")
        except Exception as e:
            print(f"  WARNING: Failed to load politicians index: {str(e)}")
    
    def _build_unpivot_query(self, view_name: str) -> str:
        """Build UNPIVOT query for Snowflake."""
        return f"""
SELECT
  CANDIDATE_NAME_FIRST_LAST AS POLITICIAN_NAME,
  ISSUE_COL,
  ISSUE_VALUE
FROM {view_name}
UNPIVOT(ISSUE_VALUE FOR ISSUE_COL IN (
  ABORTION_REPRODUCTIVE_RIGHTS,
  DEFENSE_SPENDING,
  ENVIRONMENT_REGULATIONS_RENEWABLE_ENERGY,
  GUN_CONTROL,
  UNIVERSAL_HEALTHCARE,
  STRONGER_IMMIGRATION_CONTROL,
  EDUCATION_SPENDING,
  SOCIAL_MEDIA_REGULATION,
  RAISING_MINIMUM_WAGE,
  AFFORDABLE_HOUSING_SPENDING,
  FAMILY_MEDICAL_LEAVE_BENEFITS,
  MILITARY_AID_TO_UKRAINE,
  UNION_SUPPORT,
  SOCIAL_SECURITY_MEDICARE_EXPANSION,
  WORKPLACE_SAFETY,
  LGBTQ_RIGHTS,
  DEI,
  ISRAEL
))
""".strip()
    
    def _process_issues_data(self, issues_data: List[Dict]) -> Dict[str, Dict[str, int]]:
        """Process issues data and map to politician IDs."""
        politician_issues = {}
        threshold = float(os.getenv('POLITICIAN_MATCH_THRESHOLD', '0.92'))
        
        for row in issues_data:
            politician_name = row.get('POLITICIAN_NAME')
            issue_col = row.get('ISSUE_COL')
            issue_value = row.get('ISSUE_VALUE')
            
            if not politician_name or not issue_col:
                continue
            
            # Get or create politician ID
            politician_id = self._get_or_create_politician_id(politician_name, threshold)
            
            if politician_id not in politician_issues:
                politician_issues[politician_id] = {}
            
            # Transform issue value
            issue_name = self._issue_column_to_display_name(str(issue_col))
            transformed_value = self._transform_issue_value(issue_value)
            politician_issues[politician_id][issue_name] = transformed_value
        
        print(f"  Processed issues for {len(politician_issues)} politicians")
        return politician_issues
    
    def _get_or_create_politician_id(self, politician_name: str, threshold: float) -> str:
        """Get existing politician ID or create a new one."""
        # Check mapping file
        politician_id = self.politician_mapping.get_politician_id(politician_name)
        if politician_id:
            return politician_id
        
        # Check Firebase index
        normalized = EntityMatcher.normalize_person_name(politician_name)
        if normalized in self.politicians_index:
            politician_id = self.politicians_index[normalized]
            self.politician_mapping.add_mapping(politician_name, politician_id)
            return politician_id
        
        # Fuzzy match against index
        best_id = None
        best_score = 0.0
        
        for cand_norm, cand_id in self.politicians_index.items():
            score = EntityMatcher.calculate_name_similarity(politician_name, cand_norm) / 100.0
            if score > best_score and score >= threshold:
                best_score = score
                best_id = cand_id
        
        if best_id:
            self.politician_mapping.add_mapping(politician_name, best_id)
            return best_id
        
        # Generate new ID
        politician_id = normalized.replace("'", "").replace(".", "").replace(" ", "_")
        self.politician_mapping.add_mapping(politician_name, politician_id)
        self.flagger.flag_unmatched_politician(politician_name)
        
        return politician_id
    
    def _transform_issue_value(self, value) -> int:
        """Transform issue value to standardized format (1, 0, -1)."""
        if value is None:
            return 0
        
        if isinstance(value, str):
            value_lower = value.lower().strip()
            if value_lower in ['pro', '1', 'yes', 'support', 'for']:
                return 1
            elif value_lower in ['anti', '-1', 'no', 'oppose', 'against']:
                return -1
            else:
                return 0
        
        if isinstance(value, (int, float)):
            if value > 0:
                return 1
            elif value < 0:
                return -1
            else:
                return 0
        
        return 0
    
    def _issue_column_to_display_name(self, col: str) -> str:
        """Convert Snowflake column name to display name."""
        special = {
            "ABORTION_REPRODUCTIVE_RIGHTS": "Abortion & Reproductive Rights",
            "ENVIRONMENT_REGULATIONS_RENEWABLE_ENERGY": "Environment Regulations & Renewable Energy",
            "SOCIAL_SECURITY_MEDICARE_EXPANSION": "Social Security & Medicare Expansion",
            "LGBTQ_RIGHTS": "LGBTQ Rights",
            "DEI": "DEI",
            "ISRAEL": "Israel",
        }
        if col in special:
            return special[col]
        
        parts = col.split("_")
        return " ".join(p.capitalize() if p else p for p in parts)
    
    def _upload_to_firebase(self, politician_issues: Dict[str, Dict[str, int]]):
        """Upload politician issues to Firebase."""
        issues_path = os.getenv('FIREBASE_POLITICIAN_ISSUES_PATH', '/politician_issues')
        issues_ref = self.firebase_ref.child(issues_path.strip('/'))
        
        try:
            issues_ref.set(politician_issues)
            print(f"  Uploaded issues for {len(politician_issues)} politicians")
        except Exception as e:
            print(f"  ERROR: Failed to upload to Firebase: {str(e)}")
            raise
