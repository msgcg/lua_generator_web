"""
Мониторинг изменений файлов в workspace

Автоматическое отслеживание изменений файлов
и уведомление агентов
"""

import os
import time
import hashlib
import threading
import logging
from pathlib import Path
from typing import Dict, Optional, Callable, List
from dataclasses import dataclass, field
from datetime import datetime

logger = logging.getLogger(__name__)


@dataclass
class FileState:
    """Состояние файла"""
    path: str
    size: int
    mtime: float
    hash: str


@dataclass
class FileChange:
    """Изменение файла"""
    path: str
    change_type: str  # 'created', 'modified', 'deleted'
    old_state: Optional[FileState] = None
    new_state: Optional[FileState] = None
    timestamp: datetime = field(default_factory=datetime.now)


def calculate_file_hash(file_path: Path) -> str:
    """Вычисление хеша файла"""
    hasher = hashlib.md5()
    try:
        with open(file_path, 'rb') as f:
            buf = f.read()
            hasher.update(buf)
        return hasher.hexdigest()
    except Exception:
        return ''


class WorkspaceMonitor:
    """Монитор рабочей области"""
    
    def __init__(self, workspace_path: str):
        self.workspace_path = Path(workspace_path)
        self.file_states: Dict[str, FileState] = {}
        self.callbacks: List[Callable[[FileChange], None]] = []
        self.running = False
        self.thread: Optional[threading.Thread] = None
        self.scan_interval = 2.0  # секунды
    
    def add_callback(self, callback: Callable[[FileChange], None]):
        """Добавление колбэка на изменение файла"""
        self.callbacks.append(callback)
        logger.info(f'Добавлен колбэк на изменения файлов (всего: {len(self.callbacks)})')
    
    def remove_callback(self, callback: Callable[[FileChange], None]):
        """Удаление колбэка"""
        if callback in self.callbacks:
            self.callbacks.remove(callback)
    
    def _scan_files(self) -> Dict[str, FileState]:
        """Сканирование файлов"""
        states = {}
        
        if not self.workspace_path.exists():
            return states
        
        for root, dirs, files in os.walk(self.workspace_path):
            # Пропускаем скрытые папки и __pycache__
            dirs[:] = [d for d in dirs if not d.startswith('.') and d != '__pycache__']
            
            for file in files:
                file_path = Path(root) / file
                
                try:
                    stat = file_path.stat()
                    rel_path = str(file_path.relative_to(self.workspace_path))
                    
                    states[rel_path] = FileState(
                        path=rel_path,
                        size=stat.st_size,
                        mtime=stat.st_mtime,
                        hash=calculate_file_hash(file_path),
                    )
                except Exception as e:
                    logger.debug(f'Ошибка сканирования {file_path}: {e}')
        
        return states
    
    def _detect_changes(self, old_states: Dict[str, FileState], new_states: Dict[str, FileState]) -> List[FileChange]:
        """Обнаружение изменений"""
        changes = []
        
        # Новые и измененные файлы
        for path, new_state in new_states.items():
            if path not in old_states:
                changes.append(FileChange(
                    path=path,
                    change_type='created',
                    new_state=new_state,
                ))
                logger.info(f'Файл создан: {path}')
            elif old_states[path].hash != new_state.hash:
                changes.append(FileChange(
                    path=path,
                    change_type='modified',
                    old_state=old_states[path],
                    new_state=new_state,
                ))
                logger.info(f'Файл изменен: {path}')
        
        # Удаленные файлы
        for path, old_state in old_states.items():
            if path not in new_states:
                changes.append(FileChange(
                    path=path,
                    change_type='deleted',
                    old_state=old_state,
                ))
                logger.info(f'Файл удален: {path}')
        
        return changes
    
    def _notify_callbacks(self, changes: List[FileChange]):
        """Уведомление колбэков"""
        for callback in self.callbacks:
            try:
                for change in changes:
                    callback(change)
            except Exception as e:
                logger.exception(f'Ошибка колбэка: {e}')
    
    def _monitor_loop(self):
        """Цикл мониторинга"""
        logger.info(f'Мониторинг запущен для {self.workspace_path}')
        
        old_states = self._scan_files()
        
        while self.running:
            time.sleep(self.scan_interval)
            
            if not self.running:
                break
            
            try:
                new_states = self._scan_files()
                changes = self._detect_changes(old_states, new_states)
                
                if changes:
                    logger.info(f'Обнаружено изменений: {len(changes)}')
                    self._notify_callbacks(changes)
                
                old_states = new_states
                
            except Exception as e:
                logger.exception(f'Ошибка мониторинга: {e}')
        
        logger.info('Мониторинг остановлен')
    
    def start(self):
        """Запуск мониторинга"""
        if self.running:
            logger.warning('Мониторинг уже запущен')
            return
        
        self.running = True
        self.thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self.thread.start()
        logger.info(f'Мониторинг запущен (интервал: {self.scan_interval}s)')
    
    def stop(self):
        """Остановка мониторинга"""
        self.running = False
        if self.thread:
            self.thread.join(timeout=5)
        logger.info('Мониторинг остановлен')



_monitors: Dict[str, WorkspaceMonitor] = {}


def get_or_create_monitor(workspace_path: str) -> WorkspaceMonitor:
    """Получение или создание монитора"""
    workspace_key = str(workspace_path)
    
    if workspace_key not in _monitors:
        _monitors[workspace_key] = WorkspaceMonitor(workspace_path)
        logger.info(f'Создан монитор для {workspace_path}')
    
    return _monitors[workspace_key]


def start_monitoring(workspace_path: str, callback: Callable[[FileChange], None]) -> WorkspaceMonitor:
    """Запуск мониторинга workspace"""
    monitor = get_or_create_monitor(workspace_path)
    monitor.add_callback(callback)
    monitor.start()
    return monitor


def stop_monitoring(workspace_path: str):
    """Остановка мониторинга"""
    if str(workspace_path) in _monitors:
        _monitors[str(workspace_path)].stop()
        del _monitors[str(workspace_path)]
