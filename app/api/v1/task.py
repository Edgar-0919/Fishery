"""人工工单接口：查询工单、标记处理中、标记已处理

路由使用同步函数，由 FastAPI 线程池执行，避免同步 DB 调用阻塞事件循环。
"""

import logging

from fastapi import APIRouter, Query

from app.core.db import execute_mysql
from app.models.schemas import ResolveTaskRequest

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("")
def get_manual_tasks(
    status: str = Query(None, description="工单状态"),
    pond_id: str = Query(None, description="鱼塘ID")
):
    try:
        conditions = []
        params = []

        if status:
            conditions.append("status = %s")
            params.append(status)
        if pond_id:
            conditions.append("pond_id = %s")
            params.append(pond_id)

        where_clause = " AND ".join(conditions) if conditions else "1=1"
        sql = f"""
            SELECT id, pond_id, alert_type, alert_value, threshold_value,
                   started_at, escalated_at, status, handler, remark, created_at
            FROM manual_tasks
            WHERE {where_clause}
            ORDER BY created_at DESC
            LIMIT 50
        """
        rows = execute_mysql(sql, tuple(params) if params else None)
        return {"success": True, "data": rows or [], "count": len(rows) if rows else 0}
    except Exception as e:
        logger.exception(f"查询工单失败: {e}")
        return {"success": False, "data": [], "message": str(e)}


def _update_task_status(task_id: int, req: ResolveTaskRequest, *,
                        status: str, where: str, message: str) -> dict:
    """更新工单状态；where 只能由本模块常量传入，不接受外部输入"""
    try:
        sql = f"""
            UPDATE manual_tasks
            SET status = %s, handler = %s, remark = %s
            WHERE id = %s AND {where}
        """
        execute_mysql(sql, (status, req.handler, req.remark, task_id))
        logger.info(f"工单状态更新: id={task_id} status={status} handler={req.handler}")
        return {"success": True, "message": f"工单 {task_id} {message}"}
    except Exception as e:
        logger.exception(f"处理工单失败: {e}")
        return {"success": False, "message": str(e)}


@router.post("/{task_id}/resolve")
def resolve_manual_task(task_id: int, req: ResolveTaskRequest):
    return _update_task_status(
        task_id, req,
        status="resolved", where="status != 'resolved'",
        message="已标记为已处理",
    )


@router.post("/{task_id}/process")
def process_manual_task(task_id: int, req: ResolveTaskRequest):
    return _update_task_status(
        task_id, req,
        status="processing", where="status = 'pending'",
        message="已标记为处理中",
    )
