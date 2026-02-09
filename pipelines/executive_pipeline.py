"""
Executive Pipeline - Groups executive records by person and maps to companies.
"""

import os
import sys
import pandas as pd
from datetime import datetime
from typing import Dict, List, Tuple, Optional
from collections import defaultdict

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

logger = setup_logger("executive_pipeline")


class ExecutivePipeline:
    """Pipeline for processing executive/employee data and mapping people to companies."""
    
    def __init__(self, flagger: Optional[EdgeCaseFlagger] = None):
        """
        Initialize executive pipeline.
        
        Args:
            flagger: Optional edge case flagger for manual review
        """
        self.flagger = flagger or EdgeCaseFlagger()
        self.firebase_ref = None
        self.index_align = None
    
    def run(self, table_name: str = 'executives', 
            similarity_threshold: float = 75.0,
            uncertainty_threshold: float = 85.0,
            auto_approve_high_confidence: bool = True) -> bool:
        """
        Run the executive pipeline.
        
        Args:
            table_name: Name of the executives table in IndexAlign
            similarity_threshold: Minimum similarity to group records
            uncertainty_threshold: Threshold above which groups are auto-approved
            auto_approve_high_confidence: Whether to auto-approve high confidence groups
            
        Returns:
            True if pipeline completed successfully
        """
        logger.info("=" * 80)
        logger.info("EXECUTIVE PIPELINE")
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
            
            # Get executive records
            logger.info("Step 1: Retrieving executive records")
            df = self._get_executives(conn, table_name)
            if df is None or df.empty:
                logger.error("No executive records found")
                return False
            
            # Identify columns
            logger.info("Step 2: Identifying column names")
            name_col, title_col, address_col, company_col = self._identify_columns(df)
            if not name_col:
                logger.error("Could not identify name column")
                return False
            
            # Group records
            logger.info("Step 3: Grouping executive records by person")
            groups, uncertain_groups = self._group_records(
                df, name_col, title_col, address_col, company_col,
                similarity_threshold, uncertainty_threshold
            )
            
            # Flag edge cases
            logger.info("Step 4: Flagging edge cases")
            self._flag_edge_cases(groups, uncertain_groups, uncertainty_threshold)
            
            # Review and approve groups
            logger.info("Step 5: Reviewing groups")
            approved_groups = self._review_groups(
                groups, uncertain_groups, name_col, title_col, 
                address_col, company_col, auto_approve_high_confidence
            )
            
            # Upload approved groups
            if approved_groups:
                logger.info(f"Step 6: Uploading {len(approved_groups)} approved groups")
                self._upload_to_firebase(
                    groups, approved_groups, name_col, title_col,
                    address_col, company_col
                )
            
            # Export flagged cases
            self.flagger.export_flagged_cases("executive_flagged")
            
            logger.info("Executive pipeline completed successfully")
            return True
            
        except Exception as e:
            logger.error(f"Executive pipeline failed: {str(e)}")
            import traceback
            traceback.print_exc()
            return False
        finally:
            if self.index_align:
                self.index_align.close()
    
    def _get_executives(self, conn, table_name: str) -> Optional[pd.DataFrame]:
        """Retrieve executive records from database."""
        try:
            # Try to find the table
            with conn.cursor() as cursor:
                for possible_name in [table_name, 'executives', 'executive', 'execs']:
                    cursor.execute(f"SHOW TABLES LIKE '{possible_name}'")
                    if cursor.fetchone():
                        table_name = possible_name
                        break
                
                query = f"SELECT * FROM {table_name}"
                df = pd.read_sql(query, conn)
                logger.info(f"Retrieved {len(df)} executive records")
                return df
        except Exception as e:
            logger.error(f"Failed to retrieve executives: {str(e)}")
            return None
    
    def _identify_columns(self, df: pd.DataFrame) -> Tuple[Optional[str], Optional[str], Optional[str], Optional[str]]:
        """Identify column names for name, title, address, company."""
        name_variations = ['name', 'executive_name', 'person_name', 'full_name', 'first_name', 'last_name']
        title_variations = ['title', 'job_title', 'position', 'role', 'job']
        address_variations = ['address', 'location', 'city', 'state', 'address_line', 'street']
        company_variations = ['company', 'company_name', 'employer', 'firm', 'organization']
        
        name_col = title_col = address_col = company_col = None
        
        for col in df.columns:
            col_lower = str(col).lower()
            if not name_col and any(var in col_lower for var in name_variations):
                name_col = col
            if not title_col and any(var in col_lower for var in title_variations):
                title_col = col
            if not address_col and any(var in col_lower for var in address_variations):
                address_col = col
            if not company_col and any(var in col_lower for var in company_variations):
                company_col = col
        
        return name_col, title_col, address_col, company_col
    
    def _group_records(self, df: pd.DataFrame, name_col: str, title_col: str,
                      address_col: str, company_col: str,
                      similarity_threshold: float, uncertainty_threshold: float) -> Tuple[List[Dict], List[int]]:
        """Group executive records by person."""
        records = df.to_dict('records')
        grouped = set()
        groups = []
        uncertain_groups = []
        group_id = 0
        
        for i, record1 in enumerate(records):
            if i in grouped:
                continue
            
            current_group = [i]
            grouped.add(i)
            
            for j, record2 in enumerate(records):
                if j <= i or j in grouped:
                    continue
                
                similarity = EntityMatcher.calculate_executive_similarity(
                    record1, record2, name_col, title_col or name_col,
                    address_col or name_col, company_col or name_col
                )
                
                if similarity >= similarity_threshold:
                    current_group.append(j)
                    grouped.add(j)
            
            if len(current_group) > 1:
                companies = set()
                for idx in current_group:
                    company = EntityMatcher.normalize_string(records[idx].get(company_col, ""))
                    if company:
                        companies.add(company)
                
                # Calculate average similarity
                similarities = []
                for idx1 in current_group:
                    for idx2 in current_group:
                        if idx1 < idx2:
                            sim = EntityMatcher.calculate_executive_similarity(
                                records[idx1], records[idx2], name_col,
                                title_col or name_col, address_col or name_col,
                                company_col or name_col
                            )
                            similarities.append(sim)
                
                avg_similarity = sum(similarities) / len(similarities) if similarities else 0
                
                group_data = {
                    'group_id': group_id,
                    'record_indices': current_group,
                    'records': [records[idx] for idx in current_group],
                    'companies': list(companies),
                    'person_name': EntityMatcher.normalize_string(records[current_group[0]].get(name_col, "")),
                    'avg_similarity': avg_similarity
                }
                
                if similarity_threshold <= avg_similarity < uncertainty_threshold:
                    uncertain_groups.append(group_id)
                    group_data['confidence'] = 'uncertain'
                elif avg_similarity >= uncertainty_threshold:
                    group_data['confidence'] = 'high'
                else:
                    group_data['confidence'] = 'low'
                
                groups.append(group_data)
                group_id += 1
        
        logger.info(f"Found {len(groups)} groups with multiple records")
        logger.info(f"Uncertain groups: {len(uncertain_groups)}")
        logger.info(f"High confidence groups: {len([g for g in groups if g.get('confidence') == 'high'])}")
        
        return groups, uncertain_groups
    
    def _flag_edge_cases(self, groups: List[Dict], uncertain_groups: List[int], threshold: float):
        """Flag edge cases for manual review."""
        for group in groups:
            if group['group_id'] in uncertain_groups:
                self.flagger.flag_executive_uncertain_match(
                    group['group_id'], group['records'],
                    group['avg_similarity'], threshold - 10, threshold
                )
    
    def _review_groups(self, groups: List[Dict], uncertain_groups: List[int],
                      name_col: str, title_col: str, address_col: str, company_col: str,
                      auto_approve: bool) -> List[int]:
        """Review groups and return approved group IDs."""
        approved = []
        
        # Auto-approve high confidence groups
        if auto_approve:
            for group in groups:
                if group.get('confidence') == 'high':
                    approved.append(group['group_id'])
            logger.info(f"Auto-approved {len(approved)} high confidence groups")
        
        # Manual review for uncertain groups
        review_groups = [g for g in groups if g['group_id'] in uncertain_groups]
        if not review_groups:
            return approved
        
        logger.info(f"Manual review required for {len(review_groups)} uncertain groups")
        for group in review_groups:
            logger.info(f"Group {group['group_id'] + 1}: Similarity {group['avg_similarity']:.1f}%, "
                       f"Records: {len(group['records'])}, Companies: {', '.join(group['companies'][:3])}")
            
            response = input("  Approve this group? (yes/no/skip): ").lower().strip()
            if response in ['yes', 'y']:
                approved.append(group['group_id'])
        
        return approved
    
    def _upload_to_firebase(self, groups: List[Dict], approved_groups: List[int],
                           name_col: str, title_col: str, address_col: str, company_col: str):
        """Upload approved groups to Firebase."""
        executives_path = os.getenv('FIREBASE_EXECUTIVES_PATH', '/executives')
        person_companies_path = os.getenv('FIREBASE_PERSON_COMPANIES_PATH', '/person_companies')
        
        executives_ref = self.firebase_ref.child(executives_path.strip('/'))
        person_companies_ref = self.firebase_ref.child(person_companies_path.strip('/'))
        
        success_count = 0
        
        for group in groups:
            if group['group_id'] not in approved_groups:
                continue
            
            records = group['records']
            companies = group.get('companies', [])
            best_record = max(records, key=lambda r: sum(1 for v in r.values() if v and not pd.isna(v)))
            
            person_name = EntityMatcher.normalize_string(best_record.get(name_col, ""))
            person_name_display = best_record.get(name_col, "")
            
            consolidated = {
                'name': person_name_display,
                'address': best_record.get(address_col, ""),
                'companies': companies,
                'grouped_from': len(records),
                'all_variations': []
            }
            
            titles = set()
            for record in records:
                title = str(record.get(title_col, "")).strip()
                if title and title.lower() not in ['', 'nan', 'none']:
                    titles.add(title)
            if titles:
                consolidated['titles'] = list(titles)
            
            for record in records:
                consolidated['all_variations'].append({
                    'name': str(record.get(name_col, "")),
                    'title': str(record.get(title_col, "")),
                    'company': str(record.get(company_col, "")),
                    'address': str(record.get(address_col, ""))
                })
            
            name_key = person_name.replace(' ', '_').replace(',', '').replace('.', '')
            executives_ref.child(name_key).set(consolidated)
            
            for company in companies:
                company_key = EntityMatcher.normalize_string(company).replace(' ', '_').replace(',', '').replace('.', '')
                person_companies_ref.child(company_key).child(name_key).set({
                    'person_name': person_name_display,
                    'linked_at': datetime.now().isoformat()
                })
            
            success_count += 1
        
        logger.info(f"Uploaded {success_count} person groups to Firebase")
