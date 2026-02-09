"""
Company Issues Pipeline - Ingests company-level issue positions from IndexAlign.
"""

import os
import sys
import pandas as pd
from typing import Dict, Optional
from firebase_admin import db

# Handle imports - works both as package and standalone
try:
    from ..shared.firebase_connector import FirebaseConnector
    from ..shared.index_align_connector import IndexAlignConnector
    from ..shared.edge_case_flagger import EdgeCaseFlagger
    from ..shared.logger import setup_logger
except ImportError:
    # If relative imports fail, try absolute imports
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from shared.firebase_connector import FirebaseConnector
    from shared.index_align_connector import IndexAlignConnector
    from shared.edge_case_flagger import EdgeCaseFlagger
    from shared.logger import setup_logger

logger = setup_logger("company_issues_pipeline")


class CompanyIssuesPipeline:
    """Pipeline for processing company issue positions."""
    
    def __init__(self, flagger: Optional[EdgeCaseFlagger] = None):
        """
        Initialize company issues pipeline.
        
        Args:
            flagger: Optional edge case flagger for manual review
        """
        self.flagger = flagger or EdgeCaseFlagger()
        self.firebase_ref = None
        self.index_align = None
    
    def run(self, table_name: str = 'issues', expected_issues_per_company: int = 8) -> bool:
        """
        Run the company issues pipeline.
        
        Args:
            table_name: Name of the issues table in IndexAlign
            expected_issues_per_company: Expected number of issues per company (default: 8)
            
        Returns:
            True if pipeline completed successfully
        """
        print("=" * 80)
        print("COMPANY ISSUES PIPELINE")
        print("=" * 80)
        
        try:
            # Initialize connections
            self.firebase_ref = FirebaseConnector.initialize()
            if not self.firebase_ref:
                return False
            
            self.index_align = IndexAlignConnector()
            conn, tunnel = self.index_align.connect()
            if not conn:
                return False
            
            # Get issues data
            print("\nStep 1: Retrieving issues data...")
            df = self._get_issues_data(conn, table_name)
            if df is None or df.empty:
                print("ERROR: No issues data found")
                return False
            
            # Transform data
            print("\nStep 2: Transforming issues data...")
            issues_dict = self._transform_issues_data(df, expected_issues_per_company)
            if not issues_dict:
                print("ERROR: Data transformation failed")
                return False
            
            # Upload to Firebase
            print("\nStep 3: Uploading to Firebase...")
            self._upload_to_firebase(issues_dict)
            
            # Export flagged cases
            self.flagger.export_flagged_cases("company_issues_flagged")
            
            print("\nSUCCESS: Company issues pipeline completed")
            return True
            
        except Exception as e:
            print(f"\nERROR: Company issues pipeline failed: {str(e)}")
            import traceback
            traceback.print_exc()
            return False
        finally:
            if self.index_align:
                self.index_align.close()
    
    def _get_issues_data(self, conn, table_name: str) -> Optional[pd.DataFrame]:
        """Retrieve issues data from database."""
        try:
            query = f"SELECT * FROM {table_name}"
            df = pd.read_sql(query, conn)
            print(f"  Retrieved {len(df)} issue records")
            return df
        except Exception as e:
            print(f"  ERROR: Failed to retrieve issues: {str(e)}")
            return None
    
    def _transform_issues_data(self, df: pd.DataFrame, expected_count: int) -> Optional[Dict]:
        """Transform issues data for Firebase structure."""
        # Identify columns
        ticker_column = None
        issue_name_column = None
        against_column = None
        neutral_column = None
        pro_column = None
        
        for col in df.columns:
            col_lower = str(col).lower()
            if not ticker_column and any(x in col_lower for x in ['ticker', 'symbol']):
                ticker_column = col
            if not issue_name_column and any(x in col_lower for x in ['issue', 'issue_name', 'name']):
                issue_name_column = col
            if not against_column and 'against' in col_lower:
                against_column = col
            if not neutral_column and 'neutral' in col_lower:
                neutral_column = col
            if not pro_column and col_lower in ['pro', 'for']:
                pro_column = col
        
        if not all([ticker_column, issue_name_column, against_column, neutral_column, pro_column]):
            print("  ERROR: Missing required columns")
            print(f"  Available columns: {list(df.columns)}")
            return None
        
        issues_dict = {}
        ticker_to_company_id = {}
        skipped_tickers = set()
        
        for _, row in df.iterrows():
            ticker = str(row[ticker_column]).strip().upper()
            
            if pd.isna(row[ticker_column]) or ticker == 'NAN' or ticker == '':
                continue
            
            if ticker in skipped_tickers:
                continue
            
            # Get company_id from Firebase ticker mapping
            if ticker not in ticker_to_company_id:
                company_id = FirebaseConnector.get_company_id_from_ticker(ticker)
                if company_id:
                    ticker_to_company_id[ticker] = str(company_id)
                else:
                    skipped_tickers.add(ticker)
                    continue
            
            company_id = ticker_to_company_id[ticker]
            issue_name = str(row[issue_name_column]).strip()
            
            if pd.isna(row[issue_name_column]) or issue_name == '':
                continue
            
            if company_id not in issues_dict:
                issues_dict[company_id] = {}
            
            issues_dict[company_id][issue_name] = {
                'Against': float(row[against_column]) if pd.notna(row[against_column]) else 0.0,
                'Neutral': float(row[neutral_column]) if pd.notna(row[neutral_column]) else 0.0,
                'Pro': float(row[pro_column]) if pd.notna(row[pro_column]) else 0.0
            }
        
        # Flag companies with wrong issue counts
        for company_id, issues in issues_dict.items():
            issue_count = len(issues)
            if issue_count != expected_count:
                self.flagger.flag_company_issue_count(company_id, issue_count, expected_count)
        
        print(f"  Processed {len(issues_dict)} companies")
        print(f"  Skipped {len(skipped_tickers)} tickers (no mapping)")
        
        return issues_dict
    
    def _upload_to_firebase(self, issues_dict: Dict):
        """Upload issues data to Firebase."""
        issues_path = os.getenv('FIREBASE_ISSUES_PATH', '/issues')
        issues_ref = self.firebase_ref.child(issues_path.strip('/'))
        
        success_count = 0
        
        for company_id, company_issues in issues_dict.items():
            try:
                issues_ref.child(str(company_id)).set(company_issues)
                success_count += 1
            except Exception as e:
                print(f"  ERROR: Failed to upload issues for {company_id}: {str(e)}")
        
        print(f"  Uploaded issues for {success_count} companies")
