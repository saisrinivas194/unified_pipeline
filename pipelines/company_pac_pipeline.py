"""
Company PAC Pipeline - Ingests PAC donation data from IndexAlign and stores in Firebase.
"""

import os
import sys
import pandas as pd
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from firebase_admin import db

# Handle imports - works both as package and standalone
try:
    from ..shared.firebase_connector import FirebaseConnector
    from ..shared.index_align_connector import IndexAlignConnector
    from ..shared.entity_matcher import EntityMatcher
    from ..shared.edge_case_flagger import EdgeCaseFlagger
    from ..shared.logger import setup_logger
except ImportError:
    # If relative imports fail, try absolute imports
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from shared.firebase_connector import FirebaseConnector
    from shared.index_align_connector import IndexAlignConnector
    from shared.entity_matcher import EntityMatcher
    from shared.edge_case_flagger import EdgeCaseFlagger
    from shared.logger import setup_logger

logger = setup_logger("company_pac_pipeline")


class CompanyPACPipeline:
    """Pipeline for processing company PAC donation data."""
    
    def __init__(self, flagger: Optional[EdgeCaseFlagger] = None):
        """
        Initialize company PAC pipeline.
        
        Args:
            flagger: Optional edge case flagger for manual review
        """
        self.flagger = flagger or EdgeCaseFlagger()
        self.firebase_ref = None
        self.index_align = None
    
    def run(self, table_name: str = 'pac_donations') -> bool:
        """
        Run the company PAC pipeline.
        
        Args:
            table_name: Name of the PAC donations table in IndexAlign
            
        Returns:
            True if pipeline completed successfully
        """
        logger.info("=" * 80)
        logger.info("COMPANY PAC PIPELINE")
        logger.info("=" * 80)
        
        try:
            # Initialize connections
            self.firebase_ref = FirebaseConnector.initialize()
            if not self.firebase_ref:
                return False
            
            self.index_align = IndexAlignConnector()
            conn, tunnel = self.index_align.connect()
            if not conn:
                return False
            
            # Get PAC data
            logger.info("Step 1: Retrieving PAC donation data")
            df = self._get_pac_data(conn, table_name)
            if df is None or df.empty:
                logger.error("No PAC data found")
                return False
            
            # Identify columns
            logger.info("Step 2: Identifying column names")
            company_col, amount_col, ticker_col = self._identify_columns(df)
            if not company_col or not amount_col:
                logger.error("Could not identify required columns")
                return False
            
            # Process and match companies
            logger.info("Step 3: Processing and matching companies")
            pac_data = self._process_pac_data(df, company_col, amount_col, ticker_col)
            
            # Upload to Firebase
            logger.info("Step 4: Uploading to Firebase")
            self._upload_to_firebase(pac_data)
            
            # Export flagged cases
            self.flagger.export_flagged_cases("company_pac_flagged")
            
            logger.info("Company PAC pipeline completed successfully")
            return True
            
        except Exception as e:
            logger.error(f"Company PAC pipeline failed: {str(e)}")
            import traceback
            traceback.print_exc()
            return False
        finally:
            if self.index_align:
                self.index_align.close()
    
    def _get_pac_data(self, conn, table_name: str) -> Optional[pd.DataFrame]:
        """Retrieve PAC donation data from database."""
        try:
            with conn.cursor() as cursor:
                # Try to find the table
                for possible_name in [table_name, 'pac', 'pac_donations', 'company_pac']:
                    cursor.execute(f"SHOW TABLES LIKE '{possible_name}'")
                    if cursor.fetchone():
                        table_name = possible_name
                        break
                
                query = f"SELECT * FROM {table_name}"
                df = pd.read_sql(query, conn)
                logger.info(f"Retrieved {len(df)} PAC donation records")
            return df
        except Exception as e:
            logger.error(f"Failed to retrieve PAC data: {str(e)}")
            return None
    
    def _identify_columns(self, df: pd.DataFrame) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        """Identify column names for company, amount, and ticker."""
        company_variations = ['company', 'company_name', 'employer', 'firm', 'organization']
        amount_variations = ['amount', 'donation', 'contribution', 'value', 'total']
        ticker_variations = ['ticker', 'ticker_symbol', 'symbol', 'stock_symbol']
        
        company_col = amount_col = ticker_col = None
        
        for col in df.columns:
            col_lower = str(col).lower()
            if not company_col and any(var in col_lower for var in company_variations):
                company_col = col
            if not amount_col and any(var in col_lower for var in amount_variations):
                amount_col = col
            if not ticker_col and any(var in col_lower for var in ticker_variations):
                ticker_col = col
        
        return company_col, amount_col, ticker_col
    
    def _process_pac_data(self, df: pd.DataFrame, company_col: str,
                          amount_col: str, ticker_col: Optional[str]) -> Dict[str, Dict]:
        """Process PAC data and match companies to Firebase company IDs."""
        pac_data = {}
        unmatched = []
        
        for _, row in df.iterrows():
            company_name = str(row[company_col]).strip()
            amount = pd.to_numeric(row[amount_col], errors='coerce')
            
            if pd.isna(amount) or amount <= 0:
                continue
            
            ticker = None
            if ticker_col and ticker_col in row:
                ticker = str(row[ticker_col]).strip().upper()
            
            # Try to get company_id
            company_id = None
            
            # First try ticker mapping
            if ticker:
                company_id = FirebaseConnector.get_company_id_from_ticker(ticker)
            
            # If no ticker match, try company name matching
            if not company_id:
                company_id = self._match_company_name(company_name)
            
            if company_id:
                if company_id not in pac_data:
                    pac_data[company_id] = {
                        'donations': [],
                        'total_amount': 0.0
                    }
                
                pac_data[company_id]['donations'].append({
                    'amount': float(amount),
                    'company_name': company_name,
                    'ticker': ticker,
                    'date': datetime.now().isoformat()
                })
                pac_data[company_id]['total_amount'] += float(amount)
            else:
                unmatched.append({
                    'company_name': company_name,
                    'ticker': ticker,
                    'amount': float(amount)
                })
                self.flagger.flag_unmatched_company(company_name, ticker)
        
        logger.info(f"Matched {len(pac_data)} companies")
        logger.info(f"Unmatched: {len(unmatched)} companies")
        
        return pac_data
    
    def _match_company_name(self, company_name: str) -> Optional[str]:
        """Match company name to Firebase company ID using fuzzy matching."""
        if not self.firebase_ref or not company_name:
            return None
        
        try:
            # Try to load companies from Firebase
            # Note: This assumes companies are stored at /companies or /brands
            # Adjust the path based on your Firebase structure
            companies_paths = ['/companies', '/brands', '/company']
            companies_data = None
            
            for path in companies_paths:
                try:
                    companies_ref = self.firebase_ref.child(path.strip('/'))
                    companies_data = companies_ref.get()
                    if companies_data:
                        break
                except:
                    continue
            
            if not companies_data:
                return None
            
            # Normalize input name
            normalized_input = EntityMatcher.normalize_string(company_name)
            if not normalized_input:
                return None
            
            best_match = None
            best_score = 0.0
            threshold = float(os.getenv('FUZZY_MATCH_THRESHOLD', '85.0'))
            
            # Try to match against company names
            for company_id, company_data in companies_data.items():
                if not isinstance(company_data, dict):
                    continue
                
                # Try different possible name fields
                for name_field in ['name', 'company_name', 'brand_name', 'display_name']:
                    company_name_field = company_data.get(name_field)
                    if not company_name_field:
                        continue
                    
                    normalized_company = EntityMatcher.normalize_string(str(company_name_field))
                    if not normalized_company:
                        continue
                    
                    # Calculate similarity
                    score = EntityMatcher.calculate_company_similarity(normalized_input, normalized_company)
                    
                    # Exact match
                    if normalized_input == normalized_company:
                        return str(company_id)
                    
                    # Fuzzy match
                    if score > best_score and score >= threshold:
                        best_score = score
                        best_match = str(company_id)
            
            return best_match
            
        except Exception as e:
            logger.warning(f"Failed to match company name '{company_name}': {str(e)}")
            return None
    
    def _upload_to_firebase(self, pac_data: Dict[str, Dict]):
        """Upload PAC data to Firebase."""
        pac_path = os.getenv('FIREBASE_COMPANY_PAC_PATH', '/company_pac')
        pac_ref = self.firebase_ref.child(pac_path.strip('/'))
        
        success_count = 0
        
        for company_id, data in pac_data.items():
            try:
                data['last_updated'] = datetime.now().isoformat()
                pac_ref.child(company_id).set(data)
                success_count += 1
            except Exception as e:
                logger.error(f"Failed to upload PAC data for {company_id}: {str(e)}")
        
        logger.info(f"Uploaded PAC data for {success_count} companies")
