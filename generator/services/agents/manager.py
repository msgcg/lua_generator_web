"""
Менеджер агентской системы

Управление жизненным циклом агентов, отмена работы, мониторинг
"""

import asyncio
import logging
from typing import Dict, Optional
from dataclasses import dataclass
import uuid

from asgiref.sync import sync_to_async

from generator.models import Chat, Workspace, AgentSession as DbAgentSession, AgentLog
from generator.services.agents.base import (
    CoordinatorAgent,
    BuilderAgent,
    EditorAgent,
    TesterAgent,
    ClarifierAgent,
    AgentStatus,
)


logger = logging.getLogger(__name__)


@dataclass
class ManagerSession:
    """Сессия работы агентов (в памяти)"""
    id: str
    chat_id: str
    db_session: DbAgentSession  
    coordinator: CoordinatorAgent
    task: str
    status: AgentStatus = AgentStatus.IDLE
    result: str = ''

    def is_cancelled(self) -> bool:
        return self.status == AgentStatus.CANCELLED


class AgentManager:
    """Менеджер агентской системы"""

    _instance: Optional['AgentManager'] = None
    _sessions: Dict[str, 'ManagerSession'] = {}
    _lock = asyncio.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    async def create_session(self, chat: Chat, task: str, db_session: DbAgentSession = None) -> ManagerSession:
        """Создание новой сессии агентов"""
        async with self._lock:
            
            workspace, created = await sync_to_async(Workspace.objects.get_or_create)(
                chat=chat,
                defaults={'path': str(chat.id)},
            )

            
            coordinator = CoordinatorAgent(chat, workspace, task, db_session)


            builder = BuilderAgent(chat, workspace, task, db_session)
            editor = EditorAgent(chat, workspace, task, db_session)
            tester = TesterAgent(chat, workspace, task, db_session)
            clarifier = ClarifierAgent(chat, workspace, task, db_session)

            coordinator.register_agent(builder)
            coordinator.register_agent(editor)
            coordinator.register_agent(tester)
            coordinator.register_agent(clarifier)

            
            session_id = str(uuid.uuid4())
            session = ManagerSession(
                id=session_id,
                chat_id=str(chat.id),
                db_session=db_session,  
                coordinator=coordinator,
                task=task,
            )

            self._sessions[session_id] = session
            logger.info(f'Создана сессия агентов: {session_id} для чата {chat.id}')

            return session
    
    async def run_session(self, session_id: str) -> str:
        """Запуск сессии"""
        if session_id not in self._sessions:
            raise ValueError(f'Сессия {session_id} не найдена')
        
        session = self._sessions[session_id]
        session.status = AgentStatus.ACTING

        try:
            result = await session.coordinator.run_workflow(session.task)
            session.result = result
            session.status = AgentStatus.COMPLETED
            return result
        except Exception as e:
            session.status = AgentStatus.ERROR
            session.result = str(e)
            logger.exception(f'Ошибка в сессии {session_id}: {e}')
            raise

    async def get_session_status(self, session_id: str) -> Optional[Dict]:
        """Получение статуса сессии"""
        if session_id not in self._sessions:
            return None
        
        session = self._sessions[session_id]
        return {
            'id': session.id,
            'chat_id': session.chat_id,
            'status': session.status.value,
            'task': session.task[:100],
            'result': session.result[:500] if session.result else '',
        }
    
    async def cleanup_session(self, session_id: str):
        """Очистка сессии"""
        if session_id in self._sessions:
            del self._sessions[session_id]
            logger.info(f'Сессия {session_id} очищена')



agent_manager = AgentManager()
