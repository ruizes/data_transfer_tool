from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import create_engine, Column, Integer, String, DateTime, Text, Boolean
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from datetime import datetime
from typing import Optional, Dict, Any, List
import json
import logging
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
import importlib.util

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="数据迁移工具后端服务")

origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SQLALCHEMY_DATABASE_URL = "sqlite:///./data_transfer.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

BATCH_SIZE = 1000
MAX_WORKERS = 4

active_migrations = {}
migration_lock = threading.Lock()


class DataSource(Base):
    __tablename__ = "data_sources"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), index=True, unique=True, nullable=False)
    type = Column(String(20), nullable=False)
    host = Column(String(100), nullable=False)
    port = Column(Integer, nullable=False)
    database = Column(String(100), nullable=False)
    username = Column(String(100), nullable=False)
    password = Column(String(100), nullable=False)
    create_time = Column(DateTime, default=datetime.utcnow)
    update_time = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class MigrationTask(Base):
    __tablename__ = "migration_tasks"
    
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), index=True, unique=True, nullable=False)
    source_id = Column(Integer, nullable=False)
    target_id = Column(Integer, nullable=False)
    source_table = Column(String(200))
    target_table = Column(String(200))
    table_names = Column(Text)
    migrate_structure = Column(Boolean, default=True)
    migrate_records = Column(Boolean, default=True)
    filter_condition = Column(Text)
    mapping_config = Column(Text)
    status = Column(String(20), default="pending")
    progress = Column(Integer, default=0)
    total_rows = Column(Integer, default=0)
    processed_rows = Column(Integer, default=0)
    create_time = Column(DateTime, default=datetime.utcnow)
    update_time = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    started_at = Column(DateTime)
    completed_at = Column(DateTime)
    log = Column(Text)


Base.metadata.create_all(bind=engine)


class DataSourceCreate(BaseModel):
    name: str
    type: str
    host: str
    port: int
    database: str
    username: str
    password: str


class DataSourceUpdate(BaseModel):
    name: Optional[str] = None
    type: Optional[str] = None
    host: Optional[str] = None
    port: Optional[int] = None
    database: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None


class MigrationTaskCreate(BaseModel):
    name: str
    source_id: int
    target_id: int
    source_table: Optional[str] = None
    target_table: Optional[str] = None
    table_names: Optional[str] = None
    migrate_structure: bool = True
    migrate_records: bool = True
    filter_condition: Optional[str] = None
    mapping_config: Optional[str] = None


class MigrationTaskUpdate(BaseModel):
    name: Optional[str] = None
    source_id: Optional[int] = None
    target_id: Optional[int] = None
    source_table: Optional[str] = None
    target_table: Optional[str] = None
    table_names: Optional[str] = None
    migrate_structure: Optional[bool] = None
    migrate_records: Optional[bool] = None
    filter_condition: Optional[str] = None
    mapping_config: Optional[str] = None
    status: Optional[str] = None
    progress: Optional[int] = None
    log: Optional[str] = None


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class FieldTransformer:
    """字段转换器"""
    
    @staticmethod
    def transform_row(row: Dict[str, Any], mapping_config: Optional[Dict]) -> Dict[str, Any]:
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
        if value is None:
            return None
        
        if transform == 'UPPERCASE':
            return str(value).upper() if value else value
        elif transform == 'LOWERCASE':
            return str(value).lower() if value else value
        elif transform == 'TRIM':
            return str(value).strip() if value else value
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
    
    def __init__(self, db_type: str, host: str, port: int, 
                 database: str, username: str, password: str):
        self.db_type = db_type
        self.host = host
        self.port = port
        self.database = database
        self.username = username
        self.password = password
        self._thread_pool = ThreadPoolExecutor(max_workers=4)
    
    def get_connection(self):
        """获取数据库连接"""
        if self.db_type == 'mysql':
            if importlib.util.find_spec('pymysql'):
                import pymysql
                return pymysql.connect(
                    host=self.host,
                    port=self.port,
                    user=self.username,
                    password=self.password,
                    database=self.database,
                    charset='utf8mb4',
                    connect_timeout=10
                )
            else:
                raise ImportError("pymysql 模块未安装，请运行: pip install pymysql")
        
        elif self.db_type == 'sqlserver':
            if importlib.util.find_spec('pyodbc'):
                import pyodbc
                conn_str = (
                    f"DRIVER={{ODBC Driver 17 for SQL Server}};"
                    f"SERVER={self.host},{self.port};"
                    f"DATABASE={self.database};"
                    f"UID={self.username};"
                    f"PWD={self.password};"
                    f"Connection Timeout=10;"
                )
                return pyodbc.connect(conn_str)
            else:
                raise ImportError("pyodbc 模块未安装，请运行: pip install pyodbc")
        
        elif self.db_type == 'sqlite':
            if importlib.util.find_spec('sqlite3'):
                import sqlite3
                return sqlite3.connect(self.database)
            else:
                raise ImportError("sqlite3 模块不可用")
        
        raise ValueError(f"不支持的数据库类型: {self.db_type}")
    
    def test_connection(self) -> bool:
        """测试数据库连接"""
        try:
            conn = self.get_connection()
            conn.close()
            return True
        except Exception as e:
            logger.error(f"数据库连接测试失败: {str(e)}")
            return False
    
    def get_tables(self) -> List[Dict[str, Any]]:
        """获取数据库中的所有表"""
        try:
            tables = []
            conn = self.get_connection()
            cursor = conn.cursor()
            
            if self.db_type == 'mysql':
                cursor.execute("SHOW TABLES")
                result = cursor.fetchall()
                tables = [{"name": table[0], "type": "table"} for table in result]
            
            elif self.db_type == 'sqlserver':
                cursor.execute("SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_TYPE = 'BASE TABLE'")
                result = cursor.fetchall()
                tables = [{"name": table[0], "type": "table"} for table in result]
            
            elif self.db_type == 'sqlite':
                cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
                result = cursor.fetchall()
                tables = [{"name": table[0], "type": "table"} for table in result]
            
            cursor.close()
            conn.close()
            return tables
            
        except Exception as e:
            logger.error(f"获取表列表失败: {str(e)}")
            return []
    
    def get_table_schema(self, table_name: str) -> List[Dict[str, Any]]:
        """获取表结构"""
        try:
            schema = []
            conn = self.get_connection()
            cursor = conn.cursor()
            
            if self.db_type == 'mysql':
                cursor.execute(f"DESCRIBE {table_name}")
                result = cursor.fetchall()
                for row in result:
                    schema.append({
                        "column_name": row[0],
                        "data_type": row[1],
                        "is_nullable": row[2] == "YES",
                        "default_value": row[4],
                        "is_primary_key": row[3] == "PRI"
                    })
            
            elif self.db_type == 'sqlserver':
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
            
            elif self.db_type == 'sqlite':
                cursor.execute(f"PRAGMA table_info({table_name})")
                result = cursor.fetchall()
                for row in result:
                    schema.append({
                        "column_name": row[1],
                        "data_type": row[2],
                        "is_nullable": not row[3],
                        "default_value": row[4],
                        "is_primary_key": bool(row[5])
                    })
            
            cursor.close()
            conn.close()
            return schema
            
        except Exception as e:
            logger.error(f"获取表结构失败: {str(e)}")
            return []
    
    def get_table_count(self, table_name: str, filter_condition: Optional[str] = None) -> int:
        """获取表记录数"""
        try:
            count = 0
            conn = self.get_connection()
            cursor = conn.cursor()
            
            query = f"SELECT COUNT(*) FROM {table_name}"
            if filter_condition:
                query += f" WHERE {filter_condition}"
            
            cursor.execute(query)
            result = cursor.fetchone()
            count = result[0] if result else 0
            
            cursor.close()
            conn.close()
            return count
            
        except Exception as e:
            logger.error(f"获取表记录数失败: {str(e)}")
            return 0
    
    def fetch_data_batch(self, table_name: str, offset: int, limit: int, 
                         filter_condition: Optional[str] = None,
                         columns: Optional[List[str]] = None) -> tuple:
        """
        批量读取数据
        返回: (数据列表, 列名列表)
        """
        try:
            data = []
            column_names = []
            conn = self.get_connection()
            cursor = conn.cursor()
            
            if columns:
                columns_str = ", ".join(columns)
            else:
                columns_str = "*"
            
            if self.db_type == 'mysql':
                query = f"SELECT {columns_str} FROM {table_name}"
                if filter_condition:
                    query += f" WHERE {filter_condition}"
                query += f" LIMIT {limit} OFFSET {offset}"
                
                cursor.execute(query)
                result = cursor.fetchall()
                
                if cursor.description:
                    column_names = [desc[0] for desc in cursor.description]
                
                for row in result:
                    row_dict = {}
                    for i, col in enumerate(column_names):
                        row_dict[col] = row[i]
                    data.append(row_dict)
            
            elif self.db_type == 'sqlserver':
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
            
            elif self.db_type == 'sqlite':
                query = f"SELECT {columns_str} FROM {table_name}"
                if filter_condition:
                    query += f" WHERE {filter_condition}"
                query += f" LIMIT {limit} OFFSET {offset}"
                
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
            
        except Exception as e:
            logger.error(f"批量读取数据失败: {str(e)}")
            return [], []
    
    def insert_data_batch(self, table_name: str, data: List[Dict[str, Any]], 
                          column_names: List[str]) -> int:
        """
        批量插入数据
        返回: 插入的记录数
        """
        if not data or not column_names:
            return 0
        
        try:
            inserted_count = 0
            conn = self.get_connection()
            cursor = conn.cursor()
            
            if self.db_type == 'mysql':
                columns_str = ", ".join(column_names)
                placeholders = ", ".join(["%s"] * len(column_names))
                query = f"INSERT INTO {table_name} ({columns_str}) VALUES ({placeholders})"
                
                values_list = []
                for row in data:
                    values = [row.get(col) for col in column_names]
                    values_list.append(values)
                
                cursor.executemany(query, values_list)
                inserted_count = cursor.rowcount
                conn.commit()
            
            elif self.db_type == 'sqlserver':
                columns_str = ", ".join(column_names)
                placeholders = ", ".join(["?"] * len(column_names))
                query = f"INSERT INTO {table_name} ({columns_str}) VALUES ({placeholders})"
                
                for row in data:
                    values = [row.get(col) for col in column_names]
                    cursor.execute(query, values)
                
                conn.commit()
                inserted_count = len(data)
            
            elif self.db_type == 'sqlite':
                columns_str = ", ".join(column_names)
                placeholders = ", ".join(["?"] * len(column_names))
                query = f"INSERT INTO {table_name} ({columns_str}) VALUES ({placeholders})"
                
                for row in data:
                    values = [row.get(col) for col in column_names]
                    cursor.execute(query, values)
                
                conn.commit()
                inserted_count = len(data)
            
            cursor.close()
            conn.close()
            return inserted_count
            
        except Exception as e:
            logger.error(f"批量插入数据失败: {str(e)}")
            raise


class MigrationProgress:
    """迁移进度跟踪器"""
    
    def __init__(self, task_id: int):
        self.task_id = task_id
        self._lock = threading.Lock()
        self._processed_rows = 0
        self._total_rows = 0
        self._status = "pending"
        self._error_message = None
        self._is_cancelled = False
        self._logs = []
    
    def add_log(self, message: str):
        with self._lock:
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self._logs.append(f"[{timestamp}] {message}")
            logger.info(f"[任务 {self.task_id}] {message}")
    
    def get_logs(self) -> str:
        with self._lock:
            return "\n".join(self._logs)
    
    def increment_processed(self, count: int):
        with self._lock:
            self._processed_rows += count
    
    def get_progress(self) -> Dict[str, Any]:
        with self._lock:
            progress = 0
            if self._total_rows > 0:
                progress = int((self._processed_rows / self._total_rows) * 100)
            return {
                "processed_rows": self._processed_rows,
                "total_rows": self._total_rows,
                "progress": progress,
                "status": self._status,
                "error_message": self._error_message,
                "is_cancelled": self._is_cancelled,
                "logs": self.get_logs()
            }
    
    def set_total_rows(self, total: int):
        with self._lock:
            self._total_rows = total
    
    def set_status(self, status: str):
        with self._lock:
            self._status = status
    
    def set_error(self, error: str):
        with self._lock:
            self._error_message = error
    
    def cancel(self):
        with self._lock:
            self._is_cancelled = True
    
    def is_cancelled(self) -> bool:
        with self._lock:
            return self._is_cancelled


def execute_migration_batch(
    source_conn: DatabaseConnection,
    target_conn: DatabaseConnection,
    source_table: str,
    target_table: str,
    source_columns: List[str],
    target_columns: List[str],
    filter_condition: Optional[str],
    mapping_config: Optional[Dict],
    offset: int,
    limit: int,
    progress: MigrationProgress
) -> int:
    """
    执行单批次数据迁移
    这个函数在线程池中执行
    """
    if progress.is_cancelled():
        return 0
    
    data, _ = source_conn.fetch_data_batch(
        table_name=source_table,
        offset=offset,
        limit=limit,
        filter_condition=filter_condition,
        columns=source_columns
    )
    
    if not data:
        return 0
    
    if progress.is_cancelled():
        return 0
    
    if mapping_config:
        transformed_data = []
        for row in data:
            transformed_row = FieldTransformer.transform_row(row, mapping_config)
            if transformed_row:
                transformed_data.append(transformed_row)
        data = transformed_data
    
    if progress.is_cancelled():
        return 0
    
    if data:
        try:
            inserted = target_conn.insert_data_batch(
                table_name=target_table,
                data=data,
                column_names=target_columns
            )
            progress.increment_processed(inserted)
            progress.add_log(f"批次 {offset}-{offset+limit}: 已迁移 {inserted} 条记录")
            return inserted
        except Exception as e:
            progress.add_log(f"批次 {offset}-{offset+limit} 迁移失败: {str(e)}")
            raise
    
    return 0


def execute_migration_task(
    task_id: int,
    source_ds: DataSource,
    target_ds: DataSource,
    source_table: str,
    target_table: str,
    filter_condition: Optional[str],
    mapping_config_str: Optional[str]
):
    """
    执行完整的数据迁移任务
    这个函数在后台线程中执行
    """
    progress = MigrationProgress(task_id)
    
    with migration_lock:
        active_migrations[task_id] = progress
    
    try:
        progress.add_log(f"开始执行迁移任务 {task_id}")
        progress.set_status("running")
        
        mapping_config = None
        if mapping_config_str:
            try:
                mapping_config = json.loads(mapping_config_str)
                progress.add_log(f"已加载字段映射配置: {mapping_config_str}")
            except Exception as e:
                progress.add_log(f"解析字段映射配置失败: {str(e)}，将使用默认映射")
        
        source_conn = DatabaseConnection(
            db_type=source_ds.type,
            host=source_ds.host,
            port=source_ds.port,
            database=source_ds.database,
            username=source_ds.username,
            password=source_ds.password
        )
        
        target_conn = DatabaseConnection(
            db_type=target_ds.type,
            host=target_ds.host,
            port=target_ds.port,
            database=target_ds.database,
            username=target_ds.username,
            password=target_ds.password
        )
        
        progress.add_log("测试源数据源连接...")
        if not source_conn.test_connection():
            raise Exception("源数据源连接失败")
        progress.add_log("源数据源连接成功")
        
        progress.add_log("测试目标数据源连接...")
        if not target_conn.test_connection():
            raise Exception("目标数据源连接失败")
        progress.add_log("目标数据源连接成功")
        
        progress.add_log(f"获取源表 {source_table} 的记录数...")
        total_rows = source_conn.get_table_count(source_table, filter_condition)
        progress.set_total_rows(total_rows)
        progress.add_log(f"源表 {source_table} 共有 {total_rows} 条记录需要迁移")
        
        if filter_condition:
            progress.add_log(f"使用过滤条件: {filter_condition}")
        
        if total_rows == 0:
            progress.add_log("没有数据需要迁移")
            progress.set_status("completed")
            _update_task_status(task_id, "completed", 100, 0, 0, progress.get_logs())
            return
        
        progress.add_log(f"获取源表 {source_table} 的表结构...")
        source_schema = source_conn.get_table_schema(source_table)
        source_columns = [col['column_name'] for col in source_schema]
        progress.add_log(f"源表字段: {', '.join(source_columns)}")
        
        if mapping_config and mapping_config.get('mappings'):
            target_columns = [m.get('target', m.get('source')) for m in mapping_config.get('mappings')]
            progress.add_log(f"使用映射后的目标字段: {', '.join(target_columns)}")
        else:
            target_columns = source_columns
            progress.add_log(f"使用默认字段映射: {', '.join(target_columns)}")
        
        progress.add_log(f"开始并发迁移数据，并发线程数: {MAX_WORKERS}，批次大小: {BATCH_SIZE}")
        
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            futures = []
            for offset in range(0, total_rows, BATCH_SIZE):
                if progress.is_cancelled():
                    progress.add_log("迁移任务已被取消")
                    break
                
                limit = min(BATCH_SIZE, total_rows - offset)
                future = executor.submit(
                    execute_migration_batch,
                    source_conn=source_conn,
                    target_conn=target_conn,
                    source_table=source_table,
                    target_table=target_table,
                    source_columns=source_columns,
                    target_columns=target_columns,
                    filter_condition=filter_condition,
                    mapping_config=mapping_config,
                    offset=offset,
                    limit=limit,
                    progress=progress
                )
                futures.append(future)
            
            for future in as_completed(futures):
                if progress.is_cancelled():
                    break
                try:
                    future.result()
                except Exception as e:
                    progress.add_log(f"迁移批次失败: {str(e)}")
                    progress.set_error(str(e))
                    progress.set_status("failed")
                    _update_task_status(task_id, "failed", progress.get_progress()['progress'], 
                                        progress.get_progress()['processed_rows'], total_rows,
                                        progress.get_logs() + f"\n错误: {str(e)}")
                    return
        
        final_progress = progress.get_progress()
        
        if progress.is_cancelled():
            progress.add_log("迁移任务已被取消")
            progress.set_status("cancelled")
            _update_task_status(task_id, "cancelled", final_progress['progress'],
                                final_progress['processed_rows'], total_rows, progress.get_logs())
        else:
            progress.add_log(f"迁移任务完成！共迁移 {final_progress['processed_rows']} 条记录")
            progress.set_status("completed")
            _update_task_status(task_id, "completed", 100,
                                final_progress['processed_rows'], total_rows, progress.get_logs())
    
    except Exception as e:
        logger.error(f"迁移任务执行失败: {str(e)}", exc_info=True)
        progress.add_log(f"迁移任务执行失败: {str(e)}")
        progress.set_error(str(e))
        progress.set_status("failed")
        _update_task_status(task_id, "failed", progress.get_progress()['progress'],
                            progress.get_progress()['processed_rows'], progress.get_progress()['total_rows'],
                            progress.get_logs() + f"\n错误: {str(e)}")
    
    finally:
        with migration_lock:
            if task_id in active_migrations:
                del active_migrations[task_id]


def _update_task_status(task_id: int, status: str, progress: int, 
                        processed_rows: int, total_rows: int, log: str):
    """更新任务状态到数据库"""
    try:
        db = SessionLocal()
        task = db.query(MigrationTask).filter(MigrationTask.id == task_id).first()
        if task:
            task.status = status
            task.progress = progress
            task.processed_rows = processed_rows
            task.total_rows = total_rows
            task.log = log
            if status in ["completed", "failed", "cancelled"]:
                task.completed_at = datetime.utcnow()
            db.commit()
        db.close()
    except Exception as e:
        logger.error(f"更新任务状态失败: {str(e)}")


@app.post("/api/data_sources/", response_model=dict)
def create_data_source(source: DataSourceCreate, db: Session = Depends(get_db)):
    if source.type not in ["mysql", "sqlserver", "sqlite"]:
        raise HTTPException(status_code=400, detail="不支持的数据库类型，仅支持mysql、sqlserver和sqlite")
    
    if db.query(DataSource).filter(DataSource.name == source.name).first():
        raise HTTPException(status_code=400, detail="数据源名称已存在")
    
    db_source = DataSource(**source.dict())
    db.add(db_source)
    db.commit()
    db.refresh(db_source)
    return {"id": db_source.id, "name": db_source.name, "message": "数据源创建成功"}


@app.get("/api/data_sources/", response_model=list[dict])
def get_data_sources(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    sources = db.query(DataSource).offset(skip).limit(limit).all()
    return [{"id": s.id, "name": s.name, "type": s.type, "host": s.host, "port": s.port, 
             "database": s.database, "create_time": s.create_time} for s in sources]


@app.get("/api/data_sources/{source_id}", response_model=dict)
def get_data_source(source_id: int, db: Session = Depends(get_db)):
    source = db.query(DataSource).filter(DataSource.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="数据源不存在")
    return {"id": source.id, "name": source.name, "type": source.type, "host": source.host, 
            "port": source.port, "database": source.database, "username": source.username, 
            "create_time": source.create_time}


@app.put("/api/data_sources/{source_id}", response_model=dict)
def update_data_source(source_id: int, source: DataSourceUpdate, db: Session = Depends(get_db)):
    db_source = db.query(DataSource).filter(DataSource.id == source_id).first()
    if not db_source:
        raise HTTPException(status_code=404, detail="数据源不存在")
    
    if source.name and source.name != db_source.name:
        if db.query(DataSource).filter(DataSource.name == source.name).first():
            raise HTTPException(status_code=400, detail="数据源名称已存在")
    
    update_data = source.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_source, key, value)
    
    db.commit()
    db.refresh(db_source)
    return {"id": db_source.id, "name": db_source.name, "message": "数据源更新成功"}


@app.delete("/api/data_sources/{source_id}", response_model=dict)
def delete_data_source(source_id: int, db: Session = Depends(get_db)):
    source = db.query(DataSource).filter(DataSource.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="数据源不存在")
    
    db.delete(source)
    db.commit()
    return {"id": source_id, "message": "数据源删除成功"}


@app.post("/api/data_sources/{source_id}/test", response_model=dict)
def test_data_source(source_id: int, db: Session = Depends(get_db)):
    source = db.query(DataSource).filter(DataSource.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="数据源不存在")
    
    conn = DatabaseConnection(
        db_type=source.type,
        host=source.host,
        port=source.port,
        database=source.database,
        username=source.username,
        password=source.password
    )
    
    if conn.test_connection():
        return {"success": True, "message": "连接测试成功"}
    else:
        raise HTTPException(status_code=400, detail="连接测试失败")


@app.post("/api/data_sources/{source_id}/tables", response_model=list[dict])
def get_data_source_tables(source_id: int, db: Session = Depends(get_db)):
    source = db.query(DataSource).filter(DataSource.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="数据源不存在")
    
    conn = DatabaseConnection(
        db_type=source.type,
        host=source.host,
        port=source.port,
        database=source.database,
        username=source.username,
        password=source.password
    )
    
    tables = conn.get_tables()
    
    for table in tables:
        try:
            count = conn.get_table_count(table['name'])
            table['rows'] = count
        except:
            table['rows'] = 0
        table['size'] = 'N/A'
        table['comment'] = ''
    
    return tables


@app.post("/api/data_sources/{source_id}/tables/{table_name}/schema", response_model=list[dict])
def get_table_schema_api(source_id: int, table_name: str, db: Session = Depends(get_db)):
    source = db.query(DataSource).filter(DataSource.id == source_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="数据源不存在")
    
    conn = DatabaseConnection(
        db_type=source.type,
        host=source.host,
        port=source.port,
        database=source.database,
        username=source.username,
        password=source.password
    )
    
    schema = conn.get_table_schema(table_name)
    return schema


@app.post("/api/migration_tasks/", response_model=dict)
def create_migration_task(task: MigrationTaskCreate, db: Session = Depends(get_db)):
    source = db.query(DataSource).filter(DataSource.id == task.source_id).first()
    target = db.query(DataSource).filter(DataSource.id == task.target_id).first()
    if not source:
        raise HTTPException(status_code=404, detail="源数据源不存在")
    if not target:
        raise HTTPException(status_code=404, detail="目标数据源不存在")
    
    if db.query(MigrationTask).filter(MigrationTask.name == task.name).first():
        raise HTTPException(status_code=400, detail="任务名称已存在")
    
    db_task = MigrationTask(**task.dict())
    db.add(db_task)
    db.commit()
    db.refresh(db_task)
    return {"id": db_task.id, "name": db_task.name, "message": "迁移任务创建成功"}


@app.get("/api/migration_tasks/", response_model=list[dict])
def get_migration_tasks(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    tasks = db.query(MigrationTask).offset(skip).limit(limit).all()
    return [{"id": t.id, "name": t.name, "source_id": t.source_id, "target_id": t.target_id,
             "source_table": t.source_table, "target_table": t.target_table,
             "table_names": t.table_names, "migrate_structure": t.migrate_structure,
             "migrate_records": t.migrate_records, "filter_condition": t.filter_condition,
             "mapping_config": t.mapping_config, "status": t.status, "progress": t.progress,
             "total_rows": t.total_rows, "processed_rows": t.processed_rows,
             "create_time": t.create_time, "started_at": t.started_at, "completed_at": t.completed_at} for t in tasks]


@app.get("/api/migration_tasks/{task_id}", response_model=dict)
def get_migration_task(task_id: int, db: Session = Depends(get_db)):
    with migration_lock:
        if task_id in active_migrations:
            progress = active_migrations[task_id]
            progress_data = progress.get_progress()
            
            task = db.query(MigrationTask).filter(MigrationTask.id == task_id).first()
            if task:
                return {
                    "id": task.id,
                    "name": task.name,
                    "source_id": task.source_id,
                    "target_id": task.target_id,
                    "source_table": task.source_table,
                    "target_table": task.target_table,
                    "table_names": task.table_names,
                    "migrate_structure": task.migrate_structure,
                    "migrate_records": task.migrate_records,
                    "filter_condition": task.filter_condition,
                    "mapping_config": task.mapping_config,
                    "status": progress_data['status'],
                    "progress": progress_data['progress'],
                    "total_rows": progress_data['total_rows'],
                    "processed_rows": progress_data['processed_rows'],
                    "log": progress_data['logs'],
                    "create_time": task.create_time,
                    "started_at": task.started_at,
                    "completed_at": task.completed_at,
                    "error_message": progress_data['error_message']
                }
    
    task = db.query(MigrationTask).filter(MigrationTask.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="迁移任务不存在")
    return {"id": task.id, "name": task.name, "source_id": task.source_id, "target_id": task.target_id,
            "source_table": task.source_table, "target_table": task.target_table,
            "table_names": task.table_names, "migrate_structure": task.migrate_structure,
            "migrate_records": task.migrate_records, "filter_condition": task.filter_condition,
            "mapping_config": task.mapping_config, "status": task.status, "progress": task.progress,
            "total_rows": task.total_rows, "processed_rows": task.processed_rows,
            "log": task.log, "create_time": task.create_time,
            "started_at": task.started_at, "completed_at": task.completed_at}


@app.put("/api/migration_tasks/{task_id}", response_model=dict)
def update_migration_task(task_id: int, task: MigrationTaskUpdate, db: Session = Depends(get_db)):
    db_task = db.query(MigrationTask).filter(MigrationTask.id == task_id).first()
    if not db_task:
        raise HTTPException(status_code=404, detail="迁移任务不存在")
    
    if task.name and task.name != db_task.name:
        if db.query(MigrationTask).filter(MigrationTask.name == task.name).first():
            raise HTTPException(status_code=400, detail="任务名称已存在")
    
    if task.status and task.status not in ["pending", "running", "completed", "failed", "cancelled"]:
        raise HTTPException(status_code=400, detail="不支持的任务状态")
    
    update_data = task.dict(exclude_unset=True)
    for key, value in update_data.items():
        setattr(db_task, key, value)
    
    db.commit()
    db.refresh(db_task)
    return {"id": db_task.id, "name": db_task.name, "message": "迁移任务更新成功"}


@app.delete("/api/migration_tasks/{task_id}", response_model=dict)
def delete_migration_task(task_id: int, db: Session = Depends(get_db)):
    task = db.query(MigrationTask).filter(MigrationTask.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="迁移任务不存在")
    
    db.delete(task)
    db.commit()
    return {"id": task_id, "message": "迁移任务删除成功"}


@app.post("/api/migration_tasks/{task_id}/start", response_model=dict)
def start_migration_task(task_id: int, db: Session = Depends(get_db)):
    task = db.query(MigrationTask).filter(MigrationTask.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="迁移任务不存在")
    
    if task.status not in ["pending", "failed", "cancelled"]:
        raise HTTPException(status_code=400, detail="只有待执行、失败或已取消状态的任务才能启动")
    
    with migration_lock:
        if task_id in active_migrations:
            raise HTTPException(status_code=400, detail="任务已经在运行中")
    
    source = db.query(DataSource).filter(DataSource.id == task.source_id).first()
    target = db.query(DataSource).filter(DataSource.id == task.target_id).first()
    
    if not source or not target:
        raise HTTPException(status_code=404, detail="源数据源或目标数据源不存在")
    
    task.status = "running"
    task.progress = 0
    task.processed_rows = 0
    task.started_at = datetime.utcnow()
    task.log = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] 任务已开始执行..."
    
    if task.filter_condition:
        task.log += f"\n过滤条件: {task.filter_condition}"
    
    if task.mapping_config:
        task.log += f"\n字段映射: {task.mapping_config}"
    
    db.commit()
    db.refresh(task)
    
    source_table = task.source_table
    target_table = task.target_table or source_table
    
    migration_thread = threading.Thread(
        target=execute_migration_task,
        args=(task_id, source, target, source_table, target_table, 
              task.filter_condition, task.mapping_config),
        daemon=True
    )
    migration_thread.start()
    
    return {"id": task.id, "status": task.status, "progress": task.progress, 
            "log": task.log, "message": "迁移任务已启动"}


@app.post("/api/migration_tasks/{task_id}/stop", response_model=dict)
def stop_migration_task(task_id: int, db: Session = Depends(get_db)):
    task = db.query(MigrationTask).filter(MigrationTask.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="迁移任务不存在")
    
    with migration_lock:
        if task_id in active_migrations:
            active_migrations[task_id].cancel()
            active_migrations[task_id].add_log("用户请求取消任务...")
    
    if task.status == "running":
        task.status = "cancelled"
        task.completed_at = datetime.utcnow()
        db.commit()
    
    return {"id": task.id, "status": "cancelled", "message": "迁移任务已停止"}


@app.get("/api/migration_tasks/{task_id}/progress", response_model=dict)
def get_task_progress(task_id: int, db: Session = Depends(get_db)):
    with migration_lock:
        if task_id in active_migrations:
            progress = active_migrations[task_id]
            progress_data = progress.get_progress()
            
            task = db.query(MigrationTask).filter(MigrationTask.id == task_id).first()
            if task:
                return {
                    "task_id": task.id,
                    "status": progress_data['status'],
                    "progress": progress_data['progress'],
                    "total_rows": progress_data['total_rows'],
                    "processed_rows": progress_data['processed_rows'],
                    "started_at": task.started_at,
                    "completed_at": task.completed_at,
                    "error_message": progress_data['error_message'],
                    "logs": progress_data['logs']
                }
    
    task = db.query(MigrationTask).filter(MigrationTask.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="迁移任务不存在")
    
    return {
        "task_id": task.id,
        "status": task.status,
        "progress": task.progress,
        "total_rows": task.total_rows,
        "processed_rows": task.processed_rows,
        "started_at": task.started_at,
        "completed_at": task.completed_at,
        "error_message": None,
        "logs": task.log or ""
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8100)
