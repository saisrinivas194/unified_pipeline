"""
IndexAlign database connection utilities for the unified pipeline system.
"""

import os
import pymysql
from sshtunnel import SSHTunnelForwarder
from typing import Optional, Tuple
from dotenv import load_dotenv
from .logger import setup_logger

load_dotenv()

logger = setup_logger("index_align_connector")


class IndexAlignConnector:
    """Manages IndexAlign database connections via SSH tunnel."""
    
    def __init__(self):
        self.tunnel = None
        self.conn = None
    
    def connect(self) -> Tuple[Optional[pymysql.Connection], Optional[SSHTunnelForwarder]]:
        """
        Connect to Index Align database via SSH tunnel.
        
        Returns:
            Tuple of (database connection, SSH tunnel), or (None, None) if connection fails
        """
        try:
            ssh_host = os.getenv('INDEX_ALIGN_SSH_HOST')
            ssh_user = os.getenv('INDEX_ALIGN_SSH_USER')
            ssh_port = int(os.getenv('INDEX_ALIGN_SSH_PORT', '22'))
            
            db_host = os.getenv('INDEX_ALIGN_DB_HOST')
            db_port = int(os.getenv('INDEX_ALIGN_DB_PORT', '3306'))
            db_name = os.getenv('INDEX_ALIGN_DB_NAME')
            db_user = os.getenv('INDEX_ALIGN_DB_USER')
            db_password = os.getenv('INDEX_ALIGN_DB_PASSWORD')
            
            logger.info(f"Setting up SSH tunnel to {ssh_host}")
            
            ssh_key_path = os.getenv('INDEX_ALIGN_SSH_KEY_PATH')
            
            if ssh_key_path and os.path.exists(ssh_key_path):
                with open(ssh_key_path, 'r') as key_file:
                    ssh_key = key_file.read()
                tunnel = SSHTunnelForwarder(
                    (ssh_host, ssh_port),
                    ssh_username=ssh_user,
                    ssh_pkey=ssh_key,
                    remote_bind_address=(db_host, db_port),
                    local_bind_address=('127.0.0.1', 0)
                )
            else:
                tunnel = SSHTunnelForwarder(
                    (ssh_host, ssh_port),
                    ssh_username=ssh_user,
                    ssh_password=os.getenv('INDEX_ALIGN_SSH_PASSWORD'),
                    remote_bind_address=(db_host, db_port),
                    local_bind_address=('127.0.0.1', 0)
                )
            
            tunnel.start()
            logger.info(f"SSH tunnel established (local port: {tunnel.local_bind_port})")
            
            conn = pymysql.connect(
                host='127.0.0.1',
                port=tunnel.local_bind_port,
                user=db_user,
                password=db_password,
                database=db_name,
                charset='utf8mb4',
                cursorclass=pymysql.cursors.DictCursor
            )
            logger.info("Index Align database connection established")
            
            self.tunnel = tunnel
            self.conn = conn
            return conn, tunnel
            
        except Exception as e:
            logger.error(f"Index Align database connection failed: {str(e)}")
            return None, None
    
    def close(self):
        """Close database connection and SSH tunnel."""
        if self.conn:
            self.conn.close()
            self.conn = None
            logger.info("Database connection closed")
        if self.tunnel:
            self.tunnel.stop()
            self.tunnel = None
            logger.info("SSH tunnel closed")
