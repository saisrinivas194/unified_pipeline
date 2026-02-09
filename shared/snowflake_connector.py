"""
Snowflake connection utilities for the unified pipeline system.
"""

import os
import sys
import snowflake.connector
from typing import Optional
from dotenv import load_dotenv
from .logger import setup_logger

load_dotenv()

logger = setup_logger("snowflake_connector")


class SnowflakeConnector:
    """Manages Snowflake database connections."""
    
    def __init__(self):
        self.conn = None
    
    def connect(self) -> Optional[snowflake.connector.SnowflakeConnection]:
        """
        Connect to Snowflake database.
        
        Returns:
            Snowflake connection object, or None if connection fails
        """
        try:
            account = os.getenv('SNOWFLAKE_ACCOUNT')
            user = os.getenv('SNOWFLAKE_USER')
            password = os.getenv('SNOWFLAKE_PASSWORD')
            warehouse = os.getenv('SNOWFLAKE_WAREHOUSE')
            database = os.getenv('SNOWFLAKE_DATABASE')
            schema = os.getenv('SNOWFLAKE_SCHEMA')
            role = os.getenv('SNOWFLAKE_ROLE')
            
            if not all([account, user, password, warehouse, database, schema]):
                raise ValueError("Missing required Snowflake configuration in environment variables")
            
            connection_params = {
                'account': account,
                'user': user,
                'password': password,
                'warehouse': warehouse,
                'database': database,
                'schema': schema
            }
            
            if role:
                connection_params['role'] = role
            
            self.conn = snowflake.connector.connect(**connection_params)
            logger.info("Snowflake connection established")
            return self.conn
            
        except Exception as e:
            logger.error(f"Failed to connect to Snowflake: {e}")
            return None
    
    def execute_query(self, query: str) -> list:
        """
        Execute a SQL query and return results as a list of dictionaries.
        
        Args:
            query: SQL query string
            
        Returns:
            List of dictionaries, where each dictionary represents a row
        """
        if not self.conn:
            self.connect()
        
        if not self.conn:
            raise Exception("Snowflake connection not available")
        
        cursor = self.conn.cursor()
        try:
            cursor.execute(query)
            columns = [desc[0] for desc in cursor.description]
            results = []
            for row in cursor.fetchall():
                results.append(dict(zip(columns, row)))
            return results
        finally:
            cursor.close()
    
    def close(self):
        """Close Snowflake connection."""
        if self.conn:
            self.conn.close()
            self.conn = None
            logger.info("Snowflake connection closed")
