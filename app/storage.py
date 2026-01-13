
import sqlite3
import os
from datetime import datetime, timezone
from typing import Optional, List, Tuple, Dict, Any
from contextlib import contextmanager

from .config import get_settings


class Database:
    
    def __init__(self):
        self.settings = get_settings()
        self._ensure_directory()
    
    def _ensure_directory(self):
       
        db_path = self.settings.db_path
        db_dir = os.path.dirname(db_path)
        if db_dir and not os.path.exists(db_dir):
            os.makedirs(db_dir, exist_ok=True)
    
    @contextmanager
    def get_connection(self):
        
        conn = sqlite3.connect(self.settings.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()
    
    def init_schema(self):
       
        with self.get_connection() as conn:
            conn.execute()
            conn.execute()
            conn.execute()
            conn.commit()
    
    def is_ready(self) -> bool:
        
        try:
            with self.get_connection() as conn:
                cursor = conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name='messages'"
                )
                return cursor.fetchone() is not None
        except Exception:
            return False
    
    def insert_message(
        self,
        message_id: str,
        from_msisdn: str,
        to_msisdn: str,
        ts: str,
        text: Optional[str]
    ) -> Tuple[bool, bool]:

        created_at = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        
        with self.get_connection() as conn:
            try:
                conn.execute(
                    (message_id, from_msisdn, to_msisdn, ts, text, created_at)
                )
                conn.commit()
                return True, False  
            except sqlite3.IntegrityError:
              
                return True, True  
    
    def get_messages(
        self,
        limit: int = 50,
        offset: int = 0,
        from_filter: Optional[str] = None,
        since: Optional[str] = None,
        q: Optional[str] = None
    ) -> Tuple[List[Dict[str, Any]], int]:
        
        conditions = []
        params = []
        
        if from_filter:
            conditions.append("from_msisdn = ?")
            params.append(from_filter)
        
        if since:
            conditions.append("ts >= ?")
            params.append(since)
        
        if q:
            conditions.append("text LIKE ?")
            params.append(f"%{q}%")
        
        where_clause = ""
        if conditions:
            where_clause = "WHERE " + " AND ".join(conditions)
        
        with self.get_connection() as conn:
            
            count_query = f"SELECT COUNT(*) as cnt FROM messages {where_clause}"
            cursor = conn.execute(count_query, params)
            total = cursor.fetchone()["cnt"]
            
            
            data_query = f"""
                SELECT message_id, from_msisdn, to_msisdn, ts, text
                FROM messages
                {where_clause}
                ORDER BY ts ASC, message_id ASC
                LIMIT ? OFFSET ?
            """
            cursor = conn.execute(data_query, params + [limit, offset])
            rows = cursor.fetchall()
            
            messages = [
                {
                    "message_id": row["message_id"],
                    "from": row["from_msisdn"],
                    "to": row["to_msisdn"],
                    "ts": row["ts"],
                    "text": row["text"]
                }
                for row in rows
            ]
            
            return messages, total
    
    def get_stats(self) -> Dict[str, Any]:
        with self.get_connection() as conn:
            
            cursor = conn.execute("SELECT COUNT(*) as cnt FROM messages")
            total_messages = cursor.fetchone()["cnt"]
            
            
            cursor = conn.execute("SELECT COUNT(DISTINCT from_msisdn) as cnt FROM messages")
            senders_count = cursor.fetchone()["cnt"]
            
            
            cursor = conn.execute()
            messages_per_sender = [
                {"from": row["from_msisdn"], "count": row["cnt"]}
                for row in cursor.fetchall()
            ]
            
            
            cursor = conn.execute("SELECT MIN(ts) as first_ts, MAX(ts) as last_ts FROM messages")
            row = cursor.fetchone()
            first_message_ts = row["first_ts"]
            last_message_ts = row["last_ts"]
            
            return {
                "total_messages": total_messages,
                "senders_count": senders_count,
                "messages_per_sender": messages_per_sender,
                "first_message_ts": first_message_ts,
                "last_message_ts": last_message_ts
            }



db = Database()
