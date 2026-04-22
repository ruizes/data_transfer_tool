import aiomysql
import aiosqlite
import pyodbc
from typing import Optional, Dict, Any, List, Tuple
from sqlalchemy import text
import json
import logging
import asyncio
from concurrent.futures import ThreadPoolExecutor
from app.models.models import DatabaseType

logger = logging.getLogger(__name__)


class FieldTransformer:
    """字段转换器"""
    
    @staticmethod
    def transform_row(row: Dict[str, Any], mapping_config: Optional[Dict]) -> Dict[str, Any]:
        """
        转换单行数据
        mapping_config 格式:
        {
            "mappings": [
                {"source": "old_field", "target": "new_field"},
                {"source": "field1", "target": "field2", "transform": "UPPERCASE"},
                {"source": "date_field", "target": "formatted_date", "transform": "DATE_FORMAT:%Y-%m-%d"}
            ]
        }
        """
        if not mapping_config or not mapping_config.get('mappings'):
            return row
        
        result = {}
        mappings = mapping_config.get('mappings', [])
        
        for mapping in mappings:
            source_field = mapping.get('source')
            target_field = mapping.get('target', source_field)
            transform = mapping.get('transform')
            
            if source_field in row:
                value = row[source_field]
                
                if transform:
                    value = FieldTransformer._apply_transform(value, transform)
                
                result[target_field] = value
        
        return result
    
    @staticmethod
    def _apply_transform(value: Any, transform: str) -> Any:
        """应用转换规则"""
        if value is None:
            return None
        
        if transform == 'UPPERCASE':
            return str(value).upper() if value else value
        elif transform == 'LOWERCASE':
            return str(value).lower() if value else value
        elif transform == 'TRIM':
            return str(value).strip() if value else value
        elif transform.startswith('DATE_FORMAT:'):
            format_str = transform[len('DATE_FORMAT:'):]
            try:
                if hasattr(value, 'strftime'):
                    return value.strftime(format_str)
                return value
            except:
                return value
        elif transform.startswith('PREFIX:'):
            prefix = transform[len('PREFIX:'):]
            return prefix + str(value) if value else value
        elif transform.startswith('SUFFIX:'):
            suffix = transform[len('SUFFIX:'):]
            return str(value) + suffix if value else value
        elif transform == 'TO_INT':
            try:
                return int(float(value)) if value else None
            except:
                return value
        elif transform == 'TO_FLOAT':
            try:
                return float(value) if value else None
            except:
                return value
        elif transform == 'TO_STRING':
            return str(value) if value is not None else None
        
        return value


class DatabaseConnection:
    """数据库连接管理器"""
    
    def __init__(self, db_type: DatabaseType, host: str, port: int, 
                 database: str, username: str, password: str):
        self.db_type = db_type
        self.host = host
        self.port = port
        self.database = database
        self.username = username
        self.password = password
        self.connection = None
        self._thread_pool = ThreadPoolExecutor(max_workers=4)
    
    async def test_connection(self) -> bool:
        """测试数据库连接"""
        try:
            if self.db_type == DatabaseType.MYSQL:
                conn = await aiomysql.connect(
                    host=self.host,
                    port=self.port,
                    user=self.username,
                    password=self.password,
                    db=self.database,
                    connect_timeout=10
                )
                conn.close()
                return True
                
            elif self.db_type == DatabaseType.SQLSERVER:
                conn_str = (
                    f"DRIVER={{ODBC Driver 17 for SQL Server}};"
                    f"SERVER={self.host},{self.port};"
                    f"DATABASE={self.database};"
                    f"UID={self.username};"
                    f"PWD={self.password};"
                    f"Connection Timeout=10;"
                )
                conn = pyodbc.connect(conn_str)
                conn.close()
                return True
                
            elif self.db_type == DatabaseType.SQLITE:
                conn = await aiosqlite.connect(self.database)
                await conn.close()
                return True
                
        except Exception as e:
            logger.error(f"数据库连接测试失败: {str(e)}")
            return False
    
    async def get_tables(self) -> List[Dict[str, Any]]:
        """获取数据库中的所有表"""
        try:
            tables = []
            
            if self.db_type == DatabaseType.MYSQL:
                conn = await aiomysql.connect(
                    host=self.host,
                    port=self.port,
                    user=self.username,
                    password=self.password,
                    db=self.database
                )
                async with conn.cursor() as cursor:
                    await cursor.execute("SHOW TABLES")
                    result = await cursor.fetchall()
                    tables = [{"name": table[0], "type": "table"} for table in result]
                conn.close()
                
            elif self.db_type == DatabaseType.SQLSERVER:
                conn_str = (
                    f"DRIVER={{ODBC Driver 17 for SQL Server}};"
                    f"SERVER={self.host},{self.port};"
                    f"DATABASE={self.database};"
                    f"UID={self.username};"
                    f"PWD={self.password};"
                )
                conn = pyodbc.connect(conn_str)
                cursor = conn.cursor()
                cursor.execute("SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_TYPE = 'BASE TABLE'")
                result = cursor.fetchall()
                tables = [{"name": table[0], "type": "table"} for table in result]
                cursor.close()
                conn.close()
                
            elif self.db_type == DatabaseType.SQLITE:
                conn = await aiosqlite.connect(self.database)
                async with conn.execute("SELECT name FROM sqlite_master WHERE type='table'") as cursor:
                    result = await cursor.fetchall()
                    tables = [{"name": table[0], "type": "table"} for table in result]
                await conn.close()
            
            return tables
            
        except Exception as e:
            logger.error(f"获取表列表失败: {str(e)}")
            return []
    
    async def get_table_schema(self, table_name: str) -> List[Dict[str, Any]]:
        """获取表结构"""
        try:
            schema = []
            
            if self.db_type == DatabaseType.MYSQL:
                conn = await aiomysql.connect(
                    host=self.host,
                    port=self.port,
                    user=self.username,
                    password=self.password,
                    db=self.database
                )
                async with conn.cursor() as cursor:
                    await cursor.execute(f"DESCRIBE {table_name}")
                    result = await cursor.fetchall()
                    for row in result:
                        schema.append({
                            "column_name": row[0],
                            "data_type": row[1],
                            "is_nullable": row[2] == "YES",
                            "default_value": row[4],
                            "is_primary_key": row[3] == "PRI"
                        })
                conn.close()
                
            elif self.db_type == DatabaseType.SQLSERVER:
                conn_str = (
                    f"DRIVER={{ODBC Driver 17 for SQL Server}};"
                    f"SERVER={self.host},{self.port};"
                    f"DATABASE={self.database};"
                    f"UID={self.username};"
                    f"PWD={self.password};"
                )
                conn = pyodbc.connect(conn_str)
                cursor = conn.cursor()
                cursor.execute(f"""
                    SELECT COLUMN_NAME, DATA_TYPE, IS_NULLABLE, COLUMN_DEFAULT 
                    FROM INFORMATION_SCHEMA.COLUMNS 
                    WHERE TABLE_NAME = '{table_name}'
                """)
                result = cursor.fetchall()
                for row in result:
                    schema.append({
                        "column_name": row[0],
                        "data_type": row[1],
                        "is_nullable": row[2] == "YES",
                        "default_value": row[3],
                        "is_primary_key": False
                    })
                cursor.close()
                conn.close()
                
            elif self.db_type == DatabaseType.SQLITE:
                conn = await aiosqlite.connect(self.database)
                async with conn.execute(f"PRAGMA table_info({table_name})") as cursor:
                    result = await cursor.fetchall()
                    for row in result:
                        schema.append({
                            "column_name": row[1],
                            "data_type": row[2],
                            "is_nullable": not row[3],
                            "default_value": row[4],
                            "is_primary_key": bool(row[5])
                        })
                await conn.close()
            
            return schema
            
        except Exception as e:
            logger.error(f"获取表结构失败: {str(e)}")
            return []
    
    async def get_table_count(self, table_name: str, filter_condition: Optional[str] = None) -> int:
        """获取表记录数"""
        try:
            count = 0
            
            if self.db_type == DatabaseType.MYSQL:
                conn = await aiomysql.connect(
                    host=self.host,
                    port=self.port,
                    user=self.username,
                    password=self.password,
                    db=self.database
                )
                async with conn.cursor() as cursor:
                    query = f"SELECT COUNT(*) FROM {table_name}"
                    if filter_condition:
                        query += f" WHERE {filter_condition}"
                    await cursor.execute(query)
                    result = await cursor.fetchone()
                    count = result[0] if result else 0
                conn.close()
                
            elif self.db_type == DatabaseType.SQLSERVER:
                conn_str = (
                    f"DRIVER={{ODBC Driver 17 for SQL Server}};"
                    f"SERVER={self.host},{self.port};"
                    f"DATABASE={self.database};"
                    f"UID={self.username};"
                    f"PWD={self.password};"
                )
                conn = pyodbc.connect(conn_str)
                cursor = conn.cursor()
                query = f"SELECT COUNT(*) FROM {table_name}"
                if filter_condition:
                    query += f" WHERE {filter_condition}"
                cursor.execute(query)
                result = cursor.fetchone()
                count = result[0] if result else 0
                cursor.close()
                conn.close()
                
            elif self.db_type == DatabaseType.SQLITE:
                conn = await aiosqlite.connect(self.database)
                query = f"SELECT COUNT(*) FROM {table_name}"
                if filter_condition:
                    query += f" WHERE {filter_condition}"
                async with conn.execute(query) as cursor:
                    result = await cursor.fetchone()
                    count = result[0] if result else 0
                await conn.close()
            
            return count
            
        except Exception as e:
            logger.error(f"获取表记录数失败: {str(e)}")
            return 0
    
    async def fetch_data_batch(self, table_name: str, offset: int, limit: int, 
                                 filter_condition: Optional[str] = None,
                                 columns: Optional[List[str]] = None) -> Tuple[List[Dict[str, Any]], List[str]]:
        """
        批量读取数据
        返回: (数据列表, 列名列表)
        """
        try:
            data = []
            column_names = []
            
            if columns:
                columns_str = ", ".join(columns)
            else:
                columns_str = "*"
            
            if self.db_type == DatabaseType.MYSQL:
                conn = await aiomysql.connect(
                    host=self.host,
                    port=self.port,
                    user=self.username,
                    password=self.password,
                    db=self.database,
                    cursorclass=aiomysql.DictCursor
                )
                async with conn.cursor() as cursor:
                    query = f"SELECT {columns_str} FROM {table_name}"
                    if filter_condition:
                        query += f" WHERE {filter_condition}"
                    query += f" LIMIT {limit} OFFSET {offset}"
                    
                    await cursor.execute(query)
                    result = await cursor.fetchall()
                    
                    if result:
                        column_names = list(result[0].keys()) if isinstance(result[0], dict) else []
                    
                    for row in result:
                        if isinstance(row, dict):
                            data.append(dict(row))
                        else:
                            data.append(row)
                conn.close()
                
            elif self.db_type == DatabaseType.SQLSERVER:
                def _sync_fetch():
                    conn_str = (
                        f"DRIVER={{ODBC Driver 17 for SQL Server}};"
                        f"SERVER={self.host},{self.port};"
                        f"DATABASE={self.database};"
                        f"UID={self.username};"
                        f"PWD={self.password};"
                    )
                    conn = pyodbc.connect(conn_str)
                    cursor = conn.cursor()
                    
                    if filter_condition:
                        query = f"""
                            SELECT {columns_str} FROM (
                                SELECT {columns_str}, ROW_NUMBER() OVER (ORDER BY (SELECT NULL)) AS RowNum
                                FROM {table_name}
                                WHERE {filter_condition}
                            ) AS SubQuery
                            WHERE RowNum > {offset} AND RowNum <= {offset + limit}
                        """
                    else:
                        query = f"""
                            SELECT {columns_str} FROM (
                                SELECT {columns_str}, ROW_NUMBER() OVER (ORDER BY (SELECT NULL)) AS RowNum
                                FROM {table_name}
                            ) AS SubQuery
                            WHERE RowNum > {offset} AND RowNum <= {offset + limit}
                        """
                    
                    cursor.execute(query)
                    result = cursor.fetchall()
                    
                    if cursor.description:
                        column_names = [desc[0] for desc in cursor.description]
                    
                    for row in result:
                        row_dict = {}
                        for i, col in enumerate(column_names):
                            row_dict[col] = row[i]
                        data.append(row_dict)
                    
                    cursor.close()
                    conn.close()
                    return data, column_names
                
                loop = asyncio.get_event_loop()
                data, column_names = await loop.run_in_executor(self._thread_pool, _sync_fetch)
                
            elif self.db_type == DatabaseType.SQLITE:
                conn = await aiosqlite.connect(self.database)
                conn.row_factory = aiosqlite.Row
                
                query = f"SELECT {columns_str} FROM {table_name}"
                if filter_condition:
                    query += f" WHERE {filter_condition}"
                query += f" LIMIT {limit} OFFSET {offset}"
                
                async with conn.execute(query) as cursor:
                    result = await cursor.fetchall()
                    
                    if result and cursor.description:
                        column_names = [desc[0] for desc in cursor.description]
                    
                    for row in result:
                        if hasattr(row, 'keys'):
                            data.append(dict(row))
                        else:
                            row_dict = {}
                            for i, col in enumerate(column_names):
                                row_dict[col] = row[i]
                            data.append(row_dict)
                await conn.close()
            
            return data, column_names
            
        except Exception as e:
            logger.error(f"批量读取数据失败: {str(e)}")
            return [], []
    
    async def insert_data_batch(self, table_name: str, data: List[Dict[str, Any]], 
                                  column_names: List[str]) -> int:
        """
        批量插入数据
        返回: 插入的记录数
        """
        if not data or not column_names:
            return 0
        
        try:
            inserted_count = 0
            
            if self.db_type == DatabaseType.MYSQL:
                conn = await aiomysql.connect(
                    host=self.host,
                    port=self.port,
                    user=self.username,
                    password=self.password,
                    db=self.database
                )
                async with conn.cursor() as cursor:
                    columns_str = ", ".join(column_names)
                    placeholders = ", ".join(["%s"] * len(column_names))
                    query = f"INSERT INTO {table_name} ({columns_str}) VALUES ({placeholders})"
                    
                    values_list = []
                    for row in data:
                        values = [row.get(col) for col in column_names]
                        values_list.append(values)
                    
                    await cursor.executemany(query, values_list)
                    inserted_count = cursor.rowcount
                    await conn.commit()
                conn.close()
                
            elif self.db_type == DatabaseType.SQLSERVER:
                def _sync_insert():
                    conn_str = (
                        f"DRIVER={{ODBC Driver 17 for SQL Server}};"
                        f"SERVER={self.host},{self.port};"
                        f"DATABASE={self.database};"
                        f"UID={self.username};"
                        f"PWD={self.password};"
                    )
                    conn = pyodbc.connect(conn_str)
                    cursor = conn.cursor()
                    
                    columns_str = ", ".join(column_names)
                    placeholders = ", ".join(["?"] * len(column_names))
                    query = f"INSERT INTO {table_name} ({columns_str}) VALUES ({placeholders})"
                    
                    for row in data:
                        values = [row.get(col) for col in column_names]
                        cursor.execute(query, values)
                    
                    conn.commit()
                    count = len(data)
                    cursor.close()
                    conn.close()
                    return count
                
                loop = asyncio.get_event_loop()
                inserted_count = await loop.run_in_executor(self._thread_pool, _sync_insert)
                
            elif self.db_type == DatabaseType.SQLITE:
                conn = await aiosqlite.connect(self.database)
                
                columns_str = ", ".join(column_names)
                placeholders = ", ".join(["?"] * len(column_names))
                query = f"INSERT INTO {table_name} ({columns_str}) VALUES ({placeholders})"
                
                for row in data:
                    values = [row.get(col) for col in column_names]
                    await conn.execute(query, values)
                
                await conn.commit()
                inserted_count = len(data)
                await conn.close()
            
            return inserted_count
            
        except Exception as e:
            logger.error(f"批量插入数据失败: {str(e)}")
            return 0
    
    def close(self):
        """关闭资源"""
        if self._thread_pool:
            self._thread_pool.shutdown(wait=False)
