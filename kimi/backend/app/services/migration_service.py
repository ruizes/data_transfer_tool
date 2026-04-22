import asyncio
import json
import logging
from datetime import datetime
from typing import Optional, Dict, Any, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete
from concurrent.futures import ThreadPoolExecutor
import threading

from app.models.models import MigrationTask, TaskStatus, DataSource
from app.schemas.schemas import MigrationTaskCreate, MigrationTaskUpdate
from app.services.database_service import DatabaseConnection, FieldTransformer

logger = logging.getLogger(__name__)

BATCH_SIZE = 1000
MAX_WORKERS = 4


class MigrationProgress:
    """迁移进度跟踪器"""
    
    def __init__(self):
        self._lock = threading.Lock()
        self._processed_rows = 0
        self._total_rows = 0
        self._status = TaskStatus.PENDING
        self._error_message = None
        self._is_cancelled = False
    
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
                "is_cancelled": self._is_cancelled
            }
    
    def set_total_rows(self, total: int):
        with self._lock:
            self._total_rows = total
    
    def set_status(self, status: TaskStatus):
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


class MigrationTaskService:
    """数据迁移任务管理服务"""
    
    _active_tasks: Dict[int, MigrationProgress] = {}
    
    @staticmethod
    async def create_task(db: AsyncSession, task: MigrationTaskCreate) -> MigrationTask:
        """创建迁移任务"""
        db_task = MigrationTask(**task.dict())
        db.add(db_task)
        await db.commit()
        await db.refresh(db_task)
        return db_task
    
    @staticmethod
    async def get_task(db: AsyncSession, task_id: int) -> Optional[MigrationTask]:
        """获取单个迁移任务"""
        result = await db.execute(select(MigrationTask).where(MigrationTask.id == task_id))
        return result.scalar_one_or_none()
    
    @staticmethod
    async def get_tasks(db: AsyncSession, skip: int = 0, limit: int = 100) -> List[MigrationTask]:
        """获取迁移任务列表"""
        result = await db.execute(select(MigrationTask).offset(skip).limit(limit))
        return result.scalars().all()
    
    @staticmethod
    async def update_task(db: AsyncSession, task_id: int, task_update: MigrationTaskUpdate) -> Optional[MigrationTask]:
        """更新迁移任务"""
        result = await db.execute(select(MigrationTask).where(MigrationTask.id == task_id))
        db_task = result.scalar_one_or_none()
        
        if not db_task:
            return None
        
        update_data = task_update.dict(exclude_unset=True)
        for field, value in update_data.items():
            setattr(db_task, field, value)
        
        await db.commit()
        await db.refresh(db_task)
        return db_task
    
    @staticmethod
    async def delete_task(db: AsyncSession, task_id: int) -> bool:
        """删除迁移任务"""
        result = await db.execute(delete(MigrationTask).where(MigrationTask.id == task_id))
        await db.commit()
        return result.rowcount > 0
    
    @staticmethod
    async def start_task(db: AsyncSession, task_id: int) -> bool:
        """启动迁移任务"""
        task = await MigrationTaskService.get_task(db, task_id)
        if not task or task.status != TaskStatus.PENDING:
            return False
        
        task.status = TaskStatus.RUNNING
        task.started_at = datetime.now()
        task.progress = 0
        task.processed_rows = 0
        await db.commit()
        
        progress = MigrationProgress()
        MigrationTaskService._active_tasks[task_id] = progress
        
        asyncio.create_task(MigrationTaskService._execute_task(db, task_id, progress))
        return True
    
    @staticmethod
    async def cancel_task(db: AsyncSession, task_id: int) -> bool:
        """取消迁移任务"""
        task = await MigrationTaskService.get_task(db, task_id)
        if not task or task.status != TaskStatus.RUNNING:
            return False
        
        if task_id in MigrationTaskService._active_tasks:
            MigrationTaskService._active_tasks[task_id].cancel()
        
        task.status = TaskStatus.CANCELLED
        task.completed_at = datetime.now()
        await db.commit()
        return True
    
    @staticmethod
    async def _execute_task(db: AsyncSession, task_id: int, progress: MigrationProgress):
        """执行迁移任务"""
        try:
            async with db.begin():
                result = await db.execute(select(MigrationTask).where(MigrationTask.id == task_id))
                task = result.scalar_one_or_none()
                
                if not task or task.status != TaskStatus.RUNNING:
                    return
                
                source_result = await db.execute(select(DataSource).where(DataSource.id == task.source_id))
                source_ds = source_result.scalar_one_or_none()
                
                target_result = await db.execute(select(DataSource).where(DataSource.id == task.target_id))
                target_ds = target_result.scalar_one_or_none()
                
                if not source_ds or not target_ds:
                    task.status = TaskStatus.FAILED
                    task.error_message = "源数据源或目标数据源不存在"
                    task.completed_at = datetime.now()
                    await db.commit()
                    if task_id in MigrationTaskService._active_tasks:
                        del MigrationTaskService._active_tasks[task_id]
                    return
                
                source_conn = DatabaseConnection(
                    db_type=source_ds.db_type,
                    host=source_ds.host,
                    port=source_ds.port,
                    database=source_ds.database,
                    username=source_ds.username,
                    password=source_ds.password
                )
                
                target_conn = DatabaseConnection(
                    db_type=target_ds.db_type,
                    host=target_ds.host,
                    port=target_ds.port,
                    database=target_ds.database,
                    username=target_ds.username,
                    password=target_ds.password
                )
                
                if not await source_conn.test_connection():
                    task.status = TaskStatus.FAILED
                    task.error_message = "源数据源连接失败"
                    task.completed_at = datetime.now()
                    await db.commit()
                    if task_id in MigrationTaskService._active_tasks:
                        del MigrationTaskService._active_tasks[task_id]
                    return
                
                if not await target_conn.test_connection():
                    task.status = TaskStatus.FAILED
                    task.error_message = "目标数据源连接失败"
                    task.completed_at = datetime.now()
                    await db.commit()
                    if task_id in MigrationTaskService._active_tasks:
                        del MigrationTaskService._active_tasks[task_id]
                    return
                
                filter_condition = task.filter_condition
                mapping_config = None
                if task.mapping_config:
                    try:
                        mapping_config = json.loads(task.mapping_config)
                    except Exception as e:
                        logger.warning(f"解析字段映射配置失败: {str(e)}")
                
                total_rows = await source_conn.get_table_count(task.source_table, filter_condition)
                task.total_rows = total_rows
                progress.set_total_rows(total_rows)
                await db.commit()
                
                if total_rows == 0:
                    task.status = TaskStatus.COMPLETED
                    task.progress = 100
                    task.completed_at = datetime.now()
                    await db.commit()
                    if task_id in MigrationTaskService._active_tasks:
                        del MigrationTaskService._active_tasks[task_id]
                    return
                
                source_schema = await source_conn.get_table_schema(task.source_table)
                source_columns = [col['column_name'] for col in source_schema]
                
                if mapping_config and mapping_config.get('mappings'):
                    target_columns = [m.get('target', m.get('source')) for m in mapping_config.get('mappings')]
                else:
                    target_columns = source_columns
                
                await MigrationTaskService._migrate_data_concurrent(
                    source_conn=source_conn,
                    target_conn=target_conn,
                    source_table=task.source_table,
                    target_table=task.target_table,
                    source_columns=source_columns,
                    target_columns=target_columns,
                    filter_condition=filter_condition,
                    mapping_config=mapping_config,
                    total_rows=total_rows,
                    progress=progress,
                    db=db,
                    task=task
                )
                
                if progress.is_cancelled():
                    task.status = TaskStatus.CANCELLED
                else:
                    task.status = TaskStatus.COMPLETED
                
                task.progress = 100
                task.processed_rows = progress.get_progress()['processed_rows']
                task.completed_at = datetime.now()
                await db.commit()
                
                source_conn.close()
                target_conn.close()
                
                if task_id in MigrationTaskService._active_tasks:
                    del MigrationTaskService._active_tasks[task_id]
                
        except Exception as e:
            logger.error(f"迁移任务执行失败: {str(e)}", exc_info=True)
            try:
                async with db.begin():
                    result = await db.execute(select(MigrationTask).where(MigrationTask.id == task_id))
                    task = result.scalar_one_or_none()
                    if task:
                        task.status = TaskStatus.FAILED
                        task.error_message = str(e)
                        task.completed_at = datetime.now()
                        await db.commit()
            except Exception as inner_e:
                logger.error(f"更新任务状态失败: {str(inner_e)}")
            
            if task_id in MigrationTaskService._active_tasks:
                del MigrationTaskService._active_tasks[task_id]
    
    @staticmethod
    async def _migrate_data_concurrent(
        source_conn: DatabaseConnection,
        target_conn: DatabaseConnection,
        source_table: str,
        target_table: str,
        source_columns: List[str],
        target_columns: List[str],
        filter_condition: Optional[str],
        mapping_config: Optional[Dict],
        total_rows: int,
        progress: MigrationProgress,
        db: AsyncSession,
        task: MigrationTask
    ):
        """并发迁移数据"""
        semaphore = asyncio.Semaphore(MAX_WORKERS)
        
        async def process_batch(offset: int, limit: int):
            if progress.is_cancelled():
                return 0
            
            async with semaphore:
                if progress.is_cancelled():
                    return 0
                
                data, _ = await source_conn.fetch_data_batch(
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
                    inserted = await target_conn.insert_data_batch(
                        table_name=target_table,
                        data=data,
                        column_names=target_columns
                    )
                    progress.increment_processed(inserted)
                    
                    current_progress = progress.get_progress()
                    
                    try:
                        async with db.begin():
                            task.progress = current_progress['progress']
                            task.processed_rows = current_progress['processed_rows']
                            await db.commit()
                    except Exception as e:
                        logger.warning(f"更新进度失败: {str(e)}")
                    
                    return inserted
                
                return 0
        
        tasks = []
        for offset in range(0, total_rows, BATCH_SIZE):
            if progress.is_cancelled():
                break
            
            limit = min(BATCH_SIZE, total_rows - offset)
            task_coro = process_batch(offset, limit)
            tasks.append(task_coro)
            
            if len(tasks) >= MAX_WORKERS * 2:
                await asyncio.gather(*tasks)
                tasks = []
                
                if progress.is_cancelled():
                    break
        
        if tasks and not progress.is_cancelled():
            await asyncio.gather(*tasks)
    
    @staticmethod
    async def get_task_progress(db: AsyncSession, task_id: int) -> Optional[Dict[str, Any]]:
        """获取任务进度"""
        if task_id in MigrationTaskService._active_tasks:
            active_progress = MigrationTaskService._active_tasks[task_id]
            progress_data = active_progress.get_progress()
            
            task = await MigrationTaskService.get_task(db, task_id)
            if task:
                return {
                    "task_id": task.id,
                    "status": progress_data['status'],
                    "progress": progress_data['progress'],
                    "total_rows": progress_data['total_rows'],
                    "processed_rows": progress_data['processed_rows'],
                    "started_at": task.started_at,
                    "completed_at": task.completed_at,
                    "error_message": progress_data['error_message'] or task.error_message
                }
        
        task = await MigrationTaskService.get_task(db, task_id)
        if not task:
            return None
        
        return {
            "task_id": task.id,
            "status": task.status,
            "progress": task.progress,
            "total_rows": task.total_rows,
            "processed_rows": task.processed_rows,
            "started_at": task.started_at,
            "completed_at": task.completed_at,
            "error_message": task.error_message
        }
