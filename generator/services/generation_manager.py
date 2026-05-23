"""
Менеджер активных генераций
Позволяет отменять генерацию на стороне сервера
"""

import threading
from typing import Dict, Optional
from django.utils import timezone


class GenerationTask:
    """Задача генерации"""
    
    def __init__(self, chat_id: str, thread: threading.Thread):
        self.chat_id = chat_id
        self.thread = thread
        self.cancelled = False
        self.created_at = timezone.now()



class GenerationManager:
    """Менеджер активных генераций"""
    
    _instance: Optional['GenerationManager'] = None
    _lock = threading.Lock()
    
    def __new__(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._tasks: Dict[str, GenerationTask] = {}
        return cls._instance
    
    def start_generation(self, chat_id: str, thread: threading.Thread) -> GenerationTask:
        """Начать генерацию"""
        task = GenerationTask(chat_id, thread)
        with self._lock:
            
            if chat_id in self._tasks:
                self._tasks[chat_id].cancel()
            self._tasks[chat_id] = task
        return task
    
    def cancel_generation(self, chat_id: str) -> bool:
        """Отменить генерацию"""
        with self._lock:
            if chat_id in self._tasks:
                task = self._tasks[chat_id]
                task.cancel()
                del self._tasks[chat_id]
                return True
        return False
    
    def is_cancelled(self, chat_id: str) -> bool:
        """Проверить, отменена ли генерация"""
        with self._lock:
            if chat_id in self._tasks:
                return self._tasks[chat_id].cancelled
        return False
    
    def cleanup_finished(self, chat_id: str):
        """Удалить завершённую генерацию"""
        with self._lock:
            if chat_id in self._tasks:
                del self._tasks[chat_id]



generation_manager = GenerationManager()
