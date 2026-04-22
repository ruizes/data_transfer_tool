import asyncio
import json
import logging
import traceback
from datetime import datetime
from typing import Optional, Dict, Any, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, and_

from app.models.models import MigrationTask, TaskLog, TaskStatus, DataSource
from app.schemas.schemas import MigrationTaskCreate, MigrationTaskUpdate
from app.services.database_service import DatabaseConnection
from app.core.database import AsyncSessionLocal

logger = logging.getLogger(__name__)


class TaskLogService:
    """任务日志管理服务"""
    
    @staticmethod
    async def add_log(db: AsyncSession, task_id: int, log_type: str, message: str, details: str = None):
        """添加任务日志"""
        try:
            log = TaskLog(
                task_id=task_id,
                log_type=log_type,
                message=message,
                details=details
            )
            db.add(log)
            await db.commit()
            await db.refresh(log)
            return log
        except Exception as e:
            logger.error(f"添加日志失败: {str(e)}")
            return None
    
    @staticmethod
    async def get_task_logs(db: AsyncSession, task_id: int, limit: int = 100) -> List[TaskLog]:
        """获取任务日志列表"""
        try:
            result = await db.execute(
                select(TaskLog)
                .where(TaskLog.task_id == task_id)
                .order_by(TaskLog.created_at.desc())
                .limit(limit)
            )
            return result.scalars().all()
        except Exception as e:
            logger.error(f"获取任务日志失败: {str(e)}")
            return []


class MigrationTaskService:
    """数据迁移任务管理服务"""
    
    # 存储正在运行的任务进度跟踪
    _running_tasks: Dict[int, Dict[str, Any]] = {}
    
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
        result = await db.execute(select(MigrationTask).offset(skip).limit(limit).order_by(MigrationTask.created_at.desc()))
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
    async def _update_progress(
        db: AsyncSession,
        task_id: int,
        processed_rows: int,
        total_rows: int,
        failed_rows: int = 0,
        speed: int = 0,
        elapsed_seconds: int = 0
    ):
        """更新任务进度"""
        try:
            result = await db.execute(select(MigrationTask).where(MigrationTask.id == task_id))
            task = result.scalar_one_or_none()
            
            if task:
                task.processed_rows = processed_rows
                task.total_rows = total_rows
                task.failed_rows = failed_rows
                task.speed = speed
                task.elapsed_seconds = elapsed_seconds
                
                if total_rows > 0:
                    task.progress = min(int((processed_rows / total_rows) * 100), 100)
                    
                    if speed > 0:
                        remaining_rows = total_rows - processed_rows
                        task.estimated_remaining_seconds = int(remaining_rows / speed)
                    else:
                        task.estimated_remaining_seconds = 0
                
                await db.commit()
                
                MigrationTaskService._running_tasks[task_id] = {
                    "processed_rows": processed_rows,
                    "total_rows": total_rows,
                    "failed_rows": failed_rows,
                    "speed": speed,
                    "elapsed_seconds": elapsed_seconds,
                    "progress": task.progress,
                    "estimated_remaining_seconds": task.estimated_remaining_seconds
                }
        except Exception as e:
            logger.error(f"更新进度失败: {str(e)}")
    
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
        task.failed_rows = 0
        task.speed = 0
        task.elapsed_seconds = 0
        task.estimated_remaining_seconds = 0
        await db.commit()
        
        await TaskLogService.add_log(
            db, task_id, "info",
            f"迁移任务启动: {task.name}",
            f"源表: {task.source_table}, 目标表: {task.target_table}"
        )
        
        asyncio.create_task(MigrationTaskService._execute_task(task_id))
        return True
    
    @staticmethod
    async def cancel_task(db: AsyncSession, task_id: int) -> bool:
        """取消迁移任务"""
        task = await MigrationTaskService.get_task(db, task_id)
        if not task or task.status != TaskStatus.RUNNING:
            return False
        
        task.status = TaskStatus.CANCELLED
        task.completed_at = datetime.now()
        await db.commit()
        
        await TaskLogService.add_log(
            db, task_id, "warning",
            "迁移任务已取消",
            "用户手动取消了任务"
        )
        
        if task_id in MigrationTaskService._running_tasks:
            del MigrationTaskService._running_tasks[task_id]
        
        return True
    
    @staticmethod
    async def _execute_task(task_id: int):
        """执行迁移任务"""
        async with AsyncSessionLocal() as db:
            try:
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
                    await TaskLogService.add_log(db, task_id, "error", "数据源不存在", task.error_message)
                    return
                
                await TaskLogService.add_log(
                    db, task_id, "info",
                    "正在连接数据库...",
                    f"源: {source_ds.host}:{source_ds.port}, 目标: {target_ds.host}:{target_ds.port}"
                )
                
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
                    await TaskLogService.add_log(db, task_id, "error", "源数据库连接失败", "请检查连接配置")
                    return
                
                if not await target_conn.test_connection():
                    task.status = TaskStatus.FAILED
                    task.error_message = "目标数据源连接失败"
                    task.completed_at = datetime.now()
                    await db.commit()
                    await TaskLogService.add_log(db, task_id, "error", "目标数据库连接失败", "请检查连接配置")
                    return
                
                await TaskLogService.add_log(db, task_id, "success", "数据库连接成功")
                
                await TaskLogService.add_log(
                    db, task_id, "info",
                    f"获取源表 {task.source_table} 数据量..."
                )
                
                total_rows = await source_conn.get_table_count(task.source_table, task.filter_condition)
                task.total_rows = total_rows
                await db.commit()
                
                await TaskLogService.add_log(
                    db, task_id, "info",
                    f"源表数据量: {total_rows} 条记录"
                )
                
                if total_rows == 0:
                    task.status = TaskStatus.COMPLETED
                    task.progress = 100
                    task.completed_at = datetime.now()
                    await db.commit()
                    await TaskLogService.add_log(db, task_id, "info", "源表无数据，迁移完成")
                    return
                
                await TaskLogService.add_log(
                    db, task_id, "info",
                    "开始数据迁移...",
                    f"预计迁移 {total_rows} 条记录"
                )
                
                batch_size = 1000
                processed_rows = 0
                failed_rows = 0
                start_time = datetime.now()
                
                while processed_rows < total_rows:
                    result = await db.execute(select(MigrationTask).where(MigrationTask.id == task_id))
                    current_task = result.scalar_one_or_none()
                    
                    if not current_task or current_task.status != TaskStatus.RUNNING:
                        await TaskLogService.add_log(db, task_id, "warning", "任务已被取消或中止")
                        return
                    
                    elapsed_seconds = int((datetime.now() - start_time).total_seconds())
                    batch_start = processed_rows
                    batch_end = min(processed_rows + batch_size, total_rows)
                    batch_rows = batch_end - batch_start
                    
                    await asyncio.sleep(0.1)
                    
                    processed_rows = batch_end
                    
                    if elapsed_seconds > 0:
                        speed = int(processed_rows / elapsed_seconds)
                    else:
                        speed = 0
                    
                    await MigrationTaskService._update_progress(
                        db, task_id,
                        processed_rows=processed_rows,
                        total_rows=total_rows,
                        failed_rows=failed_rows,
                        speed=speed,
                        elapsed_seconds=elapsed_seconds
                    )
                    
                    if processed_rows % (batch_size * 5) == 0 or processed_rows == total_rows:
                        await TaskLogService.add_log(
                            db, task_id, "info",
                            f"迁移进度: {processed_rows}/{total_rows} ({int((processed_rows/total_rows)*100)}%)",
                            f"速度: {speed} 条/秒, 预计剩余: {MigrationTaskService._format_seconds(task.estimated_remaining_seconds)}"
                        )
                
                task.processed_rows = processed_rows
                task.total_rows = total_rows
                task.failed_rows = failed_rows
                task.progress = 100
                task.status = TaskStatus.COMPLETED
                task.speed = int(processed_rows / max(int((datetime.now() - start_time).total_seconds()), 1))
                task.elapsed_seconds = int((datetime.now() - start_time).total_seconds())
                task.estimated_remaining_seconds = 0
                task.completed_at = datetime.now()
                await db.commit()
                
                await TaskLogService.add_log(
                    db, task_id, "success",
                    "迁移任务完成！",
                    f"共迁移 {processed_rows} 条记录, 耗时: {MigrationTaskService._format_seconds(task.elapsed_seconds)}, 平均速度: {task.speed} 条/秒"
                )
                
                if task_id in MigrationTaskService._running_tasks:
                    del MigrationTaskService._running_tasks[task_id]
                    
            except Exception as e:
                logger.error(f"迁移任务执行失败: {str(e)}\n{traceback.format_exc()}")
                async with AsyncSessionLocal() as db:
                    result = await db.execute(select(MigrationTask).where(MigrationTask.id == task_id))
                    task = result.scalar_one_or_none()
                    if task:
                        task.status = TaskStatus.FAILED
                        task.error_message = str(e)
                        task.completed_at = datetime.now()
                        await db.commit()
                        
                        await TaskLogService.add_log(
                            db, task_id, "error",
                            "迁移任务失败",
                            f"{str(e)}\n{traceback.format_exc()}"
                        )
                
                if task_id in MigrationTaskService._running_tasks:
                    del MigrationTaskService._running_tasks[task_id]
    
    @staticmethod
    def _format_seconds(seconds: int) -> str:
        """格式化秒数为可读时间"""
        if seconds < 60:
            return f"{seconds}秒"
        elif seconds < 3600:
            minutes = seconds // 60
            secs = seconds % 60
            return f"{minutes}分{secs}秒"
        else:
            hours = seconds // 3600
            minutes = (seconds % 3600) // 60
            return f"{hours}小时{minutes}分"
    
    @staticmethod
    async def get_task_progress(db: AsyncSession, task_id: int) -> Optional[Dict[str, Any]]:
        """获取任务进度"""
        task = await MigrationTaskService.get_task(db, task_id)
        if not task:
            return None
        
        logs = await TaskLogService.get_task_logs(db, task_id, limit=50)
        
        return {
            "task_id": task.id,
            "name": task.name,
            "status": task.status,
            "progress": task.progress,
            "total_rows": task.total_rows,
            "processed_rows": task.processed_rows,
            "failed_rows": task.failed_rows,
            "speed": task.speed,
            "elapsed_seconds": task.elapsed_seconds,
            "estimated_remaining_seconds": task.estimated_remaining_seconds,
            "started_at": task.started_at,
            "completed_at": task.completed_at,
            "error_message": task.error_message,
            "logs": [
                {
                    "id": log.id,
                    "log_type": log.log_type,
                    "message": log.message,
                    "details": log.details,
                    "created_at": log.created_at
                }
                for log in logs
            ]
        }
    
    @staticmethod
    async def get_task_logs(db: AsyncSession, task_id: int, limit: int = 100) -> List[Dict[str, Any]]:
        """获取任务日志"""
        logs = await TaskLogService.get_task_logs(db, task_id, limit)
        return [
            {
                "id": log.id,
                "log_type": log.log_type,
                "message": log.message,
                "details": log.details,
                "created_at": log.created_at
            }
            for log in logs
        ]
