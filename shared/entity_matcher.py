"""
Entity matching utilities for fuzzy matching and normalization.
"""

import re
from typing import Dict, Optional, Tuple
from rapidfuzz import fuzz
from difflib import SequenceMatcher


class EntityMatcher:
    """Utilities for matching and normalizing entities."""
    
    @staticmethod
    def normalize_string(s: str) -> str:
        """
        Normalize string for comparison.
        
        Args:
            s: Input string
            
        Returns:
            Normalized string
        """
        if not s or s is None:
            return ""
        s = str(s).strip().lower()
        s = ' '.join(s.split())
        return s
    
    @staticmethod
    def normalize_person_name(name: str) -> str:
        """
        Normalize person name for comparison.
        
        Args:
            name: Person name
            
        Returns:
            Normalized name
        """
        if not name:
            return ""
        s = name.lower().strip().replace(",", " ").replace(".", " ").replace("'", " ")
        s = " ".join(s.split())
        # Drop common suffixes/titles
        drop = {"jr", "sr", "ii", "iii", "iv", "sen", "senator", "rep", 
                "representative", "gov", "governor", "mr", "mrs", "ms", "dr"}
        tokens = [t for t in s.replace("-", " ").split() if t and t not in drop]
        return " ".join(tokens)
    
    @staticmethod
    def token_sort_key(s: str) -> str:
        """
        Create a token-sorted key for order-insensitive comparison.
        
        Args:
            s: Input string
            
        Returns:
            Token-sorted string
        """
        tokens = [t for t in s.split() if t]
        tokens.sort()
        return " ".join(tokens)
    
    @staticmethod
    def calculate_name_similarity(name1: str, name2: str) -> float:
        """
        Calculate similarity score between two names.
        
        Args:
            name1: First name
            name2: Second name
            
        Returns:
            Similarity score (0-100)
        """
        norm1 = EntityMatcher.normalize_person_name(name1)
        norm2 = EntityMatcher.normalize_person_name(name2)
        
        if not norm1 or not norm2:
            return 0.0
        
        # Use token sort ratio for better matching
        raw_score = fuzz.token_sort_ratio(norm1, norm2)
        tok_score = fuzz.token_sort_ratio(
            EntityMatcher.token_sort_key(norm1),
            EntityMatcher.token_sort_key(norm2)
        )
        
        return max(raw_score, tok_score)
    
    @staticmethod
    def calculate_company_similarity(company1: str, company2: str) -> float:
        """
        Calculate similarity score between two company names.
        
        Args:
            company1: First company name
            company2: Second company name
            
        Returns:
            Similarity score (0-100)
        """
        norm1 = EntityMatcher.normalize_string(company1)
        norm2 = EntityMatcher.normalize_string(company2)
        
        if not norm1 or not norm2:
            return 0.0
        
        # Use multiple matching strategies
        ratio_score = fuzz.ratio(norm1, norm2)
        token_score = fuzz.token_sort_ratio(norm1, norm2)
        partial_score = fuzz.partial_ratio(norm1, norm2)
        
        return max(ratio_score, token_score, partial_score)
    
    @staticmethod
    def calculate_executive_similarity(
        record1: Dict, record2: Dict,
        name_col: str, title_col: str, address_col: str, company_col: str
    ) -> float:
        """
        Calculate weighted similarity score between two executive records.
        
        Args:
            record1: First executive record
            record2: Second executive record
            name_col: Column name for person name
            title_col: Column name for job title
            address_col: Column name for address
            company_col: Column name for company
            
        Returns:
            Weighted similarity score (0-100)
        """
        scores = []
        weights = []
        
        # Name similarity (weight: 0.5) - Most important
        name1 = EntityMatcher.normalize_string(record1.get(name_col, ""))
        name2 = EntityMatcher.normalize_string(record2.get(name_col, ""))
        if name1 and name2:
            name_score = fuzz.token_sort_ratio(name1, name2)
            scores.append(name_score)
            weights.append(0.5)
        
        # Address similarity (weight: 0.25)
        address1 = EntityMatcher.normalize_string(record1.get(address_col, ""))
        address2 = EntityMatcher.normalize_string(record2.get(address_col, ""))
        if address1 and address2:
            address_score = fuzz.token_sort_ratio(address1, address2)
            scores.append(address_score)
            weights.append(0.25)
        
        # Title similarity (weight: 0.15)
        title1 = EntityMatcher.normalize_string(record1.get(title_col, ""))
        title2 = EntityMatcher.normalize_string(record2.get(title_col, ""))
        if title1 and title2:
            title_score = fuzz.token_sort_ratio(title1, title2)
            scores.append(title_score)
            weights.append(0.15)
        
        # Company similarity (weight: 0.1) - Least important
        company1 = EntityMatcher.normalize_string(record1.get(company_col, ""))
        company2 = EntityMatcher.normalize_string(record2.get(company_col, ""))
        if company1 and company2:
            company_score = fuzz.ratio(company1, company2)
            scores.append(company_score)
            weights.append(0.1)
        
        # Calculate weighted average
        if not scores:
            return 0.0
        
        total_weight = sum(weights)
        if total_weight == 0:
            return 0.0
        
        weighted_score = sum(s * w for s, w in zip(scores, weights)) / total_weight
        return weighted_score
