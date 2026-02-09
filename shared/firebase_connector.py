"""
Firebase connection utilities for the unified pipeline system.
"""

import os
import firebase_admin
from firebase_admin import credentials, db
from typing import Optional
from dotenv import load_dotenv
from .logger import setup_logger

load_dotenv()

logger = setup_logger("firebase_connector")


class FirebaseConnector:
    """Manages Firebase Realtime Database connections."""
    
    _initialized = False
    
    @classmethod
    def initialize(cls) -> Optional[db.Reference]:
        """
        Initialize Firebase Admin SDK and return database reference.
        
        Returns:
            Firebase database reference, or None if initialization fails
        """
        try:
            if not firebase_admin._apps:
                private_key = os.getenv('FIREBASE_PRIVATE_KEY')
                if not private_key:
                    raise ValueError("FIREBASE_PRIVATE_KEY environment variable is not set")
                
                cred_info = {
                    "type": "service_account",
                    "project_id": os.getenv('FIREBASE_PROJECT_ID'),
                    "private_key_id": os.getenv('FIREBASE_PRIVATE_KEY_ID'),
                    "private_key": private_key.replace('\\n', '\n'),
                    "client_email": os.getenv('FIREBASE_CLIENT_EMAIL'),
                    "client_id": os.getenv('FIREBASE_CLIENT_ID'),
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://accounts.google.com/o/oauth2/token"
                }
                cred = credentials.Certificate(cred_info)
                
                database_url = os.getenv('FIREBASE_DATABASE_URL')
                if not database_url:
                    # Fallback to default URL format
                    project_id = os.getenv('FIREBASE_PROJECT_ID')
                    database_url = f"https://{project_id}-default-rtdb.firebaseio.com/"
                
                firebase_admin.initialize_app(cred, {'databaseURL': database_url})
            
            ref = db.reference()
            cls._initialized = True
            return ref
            
        except Exception as e:
            logger.error(f"Firebase initialization failed: {str(e)}")
            return None
    
    @classmethod
    def get_reference(cls, path: str = "/") -> Optional[db.Reference]:
        """
        Get Firebase reference for a specific path.
        
        Args:
            path: Firebase path (default: "/")
            
        Returns:
            Firebase database reference, or None if not initialized
        """
        if not cls._initialized:
            ref = cls.initialize()
            if not ref:
                return None
        
        return db.reference(path)
    
    @classmethod
    def get_company_id_from_ticker(cls, ticker: str) -> Optional[str]:
        """
        Get company_id from ticker using the /tickers mapping in Firebase.
        
        Args:
            ticker: Ticker symbol
            
        Returns:
            Company ID if found, None otherwise
        """
        try:
            tickers_path = os.getenv('FIREBASE_TICKERS_PATH', '/tickers')
            ticker_ref = cls.get_reference(tickers_path)
            if not ticker_ref:
                return None
            
            company_id = ticker_ref.child(ticker.upper()).get()
            return str(company_id) if company_id else None
        except Exception as e:
            logger.warning(f"Failed to lookup company_id for ticker {ticker}: {str(e)}")
            return None
