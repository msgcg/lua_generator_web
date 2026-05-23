"""
LuaAI MCP Server

MCP инструменты для работы с Lua проектом:
- Чтение/запись файлов
- Валидация Lua кода
- Выполнение Lua кода
- Поиск по файлам
- Diff изменений
- Терминальные команды
"""

import os
import subprocess
import logging
from pathlib import Path
from typing import Optional, List, Dict, Any
import difflib

from django.conf import settings

logger = logging.getLogger(__name__)


class LuaMCPTools:
    """MCP инструменты для Lua проекта"""
    
    def __init__(self, workspace_path: str):
        self.workspace_path = Path(workspace_path)
        self.workspace_path.mkdir(parents=True, exist_ok=True)
    
    def read_file(self, file_path: str) -> Dict[str, Any]:
        """Чтение файла"""
        try:
            full_path = self.workspace_path / file_path
            if not full_path.exists():
                return {'error': f'Файл не найден: {file_path}'}
            
            with open(full_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            return {
                'success': True,
                'path': file_path,
                'content': content,
                'size': len(content),
            }
        except Exception as e:
            logger.exception(f'Ошибка чтения файла {file_path}: {e}')
            return {'error': str(e)}
    
    def write_file(self, file_path: str, content: str, create_dirs: bool = True) -> Dict[str, Any]:
        """Запись файла"""
        try:
            full_path = self.workspace_path / file_path
            
            if create_dirs:
                full_path.parent.mkdir(parents=True, exist_ok=True)
            
            with open(full_path, 'w', encoding='utf-8') as f:
                f.write(content)
            
            return {
                'success': True,
                'path': file_path,
                'size': len(content),
            }
        except Exception as e:
            logger.exception(f'Ошибка записи файла {file_path}: {e}')
            return {'error': str(e)}
    
    def delete_file(self, file_path: str) -> Dict[str, Any]:
        """Удаление файла"""
        try:
            full_path = self.workspace_path / file_path
            if not full_path.exists():
                return {'error': f'Файл не найден: {file_path}'}
            
            full_path.unlink()
            
            return {
                'success': True,
                'path': file_path,
            }
        except Exception as e:
            logger.exception(f'Ошибка удаления файла {file_path}: {e}')
            return {'error': str(e)}
    
    def list_files(self, directory: str = '', recursive: bool = True) -> Dict[str, Any]:
        """Список файлов"""
        try:
            base_path = self.workspace_path / directory if directory else self.workspace_path
            
            if not base_path.exists():
                return {'error': f'Папка не найдена: {directory}'}
            
            files = []
            if recursive:
                for root, dirs, filenames in os.walk(base_path):
                    rel_root = Path(root).relative_to(self.workspace_path)
                    for filename in filenames:
                        rel_path = rel_root / filename if str(rel_root) != '.' else Path(filename)
                        files.append(str(rel_path))
            else:
                for item in base_path.iterdir():
                    if item.is_file():
                        files.append(str(item.relative_to(self.workspace_path)))
            
            return {
                'success': True,
                'files': sorted(files),
                'count': len(files),
            }
        except Exception as e:
            logger.exception(f'Ошибка списка файлов: {e}')
            return {'error': str(e)}
    
    def validate_lua(self, code: str) -> Dict[str, Any]:
        """Валидация Lua кода"""
        from generator.services.lua_validator import LuaValidator
        
        validator = LuaValidator()
        result = validator.validate_syntax(code)
        
        return {
            'success': result.get('is_valid', False),
            'error': result.get('error', ''),
            'message': result.get('message', ''),
        }
    
    def run_lua(self, code: str, timeout: int = 10) -> Dict[str, Any]:
        """Выполнение Lua кода"""
        from generator.services.lua_validator import LuaSandbox
        
        sandbox = LuaSandbox()
        result = sandbox.run(code, timeout=timeout)
        
        return {
            'success': result.get('success', False),
            'output': result.get('output', ''),
            'error': result.get('error', ''),
            'execution_time': result.get('execution_time', 0),
        }
    
    def get_file_diff(self, file_path: str, old_content: str, new_content: str) -> Dict[str, Any]:
        """Получение diff файла"""
        try:
            old_lines = old_content.splitlines(keepends=True)
            new_lines = new_content.splitlines(keepends=True)
            
            diff = list(difflib.unified_diff(
                old_lines,
                new_lines,
                fromfile=f'a/{file_path}',
                tofile=f'b/{file_path}',
                n=3,
            ))
            
            return {
                'success': True,
                'diff': ''.join(diff),
                'changed': len(diff) > 0,
            }
        except Exception as e:
            logger.exception(f'Ошибка создания diff: {e}')
            return {'error': str(e)}
    
    def search_files(self, pattern: str, file_pattern: str = '*.lua') -> Dict[str, Any]:
        """Поиск по файлам"""
        try:
            import glob
            
            matches = []
            for lua_file in self.workspace_path.glob(file_pattern):
                try:
                    with open(lua_file, 'r', encoding='utf-8') as f:
                        content = f.read()
                    
                    if pattern.lower() in content.lower():
                        rel_path = str(lua_file.relative_to(self.workspace_path))
                        
                        # Найденные строки
                        lines = content.split('\n')
                        matched_lines = []
                        for i, line in enumerate(lines, 1):
                            if pattern.lower() in line.lower():
                                matched_lines.append({
                                    'line': i,
                                    'content': line.strip(),
                                })
                        
                        matches.append({
                            'file': rel_path,
                            'matches': matched_lines[:10],  # Макс 10 строк
                        })
                except:
                    continue
            
            return {
                'success': True,
                'pattern': pattern,
                'matches': matches,
                'count': len(matches),
            }
        except Exception as e:
            logger.exception(f'Ошибка поиска: {e}')
            return {'error': str(e)}
    
    def get_workspace_info(self) -> Dict[str, Any]:
        """Информация о рабочей области"""
        try:
            total_files = 0
            total_size = 0
            lua_files = 0
            
            for root, dirs, files in os.walk(self.workspace_path):
                for file in files:
                    total_files += 1
                    file_path = Path(root) / file
                    total_size += file_path.stat().st_size
                    if file.endswith('.lua'):
                        lua_files += 1
            
            return {
                'success': True,
                'path': str(self.workspace_path),
                'total_files': total_files,
                'lua_files': lua_files,
                'total_size': total_size,
                'total_size_mb': round(total_size / 1024 / 1024, 2),
            }
        except Exception as e:
            logger.exception(f'Ошибка информации о workspace: {e}')
            return {'error': str(e)}
    
    def run_terminal_command(self, command: str, timeout: int = 30) -> Dict[str, Any]:
        """Выполнение терминальной команды"""
        try:
            # Безопасность: разрешаем только определенные команды
            allowed_prefixes = ['lua', 'luac', 'dir', 'ls', 'cat', 'type', 'echo', 'cd']
            command_lower = command.lower().strip()
            
            if not any(command_lower.startswith(prefix) for prefix in allowed_prefixes):
                return {
                    'success': False,
                    'error': f'Команда запрещена: {command[:50]}',
                    'allowed': allowed_prefixes,
                }
            
            result = subprocess.run(
                command,
                shell=True,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=str(self.workspace_path),
            )
            
            return {
                'success': result.returncode == 0,
                'stdout': result.stdout,
                'stderr': result.stderr,
                'returncode': result.returncode,
            }
        except subprocess.TimeoutExpired:
            return {
                'success': False,
                'error': f'Таймаут команды ({timeout}с)',
            }
        except Exception as e:
            logger.exception(f'Ошибка выполнения команды: {e}')
            return {'error': str(e)}
    
    def search_in_project(self, pattern: str, file_extension: str = '.lua') -> Dict[str, Any]:
        """Поиск по проекту"""
        try:
            matches = []
            
            for root, dirs, files in os.walk(self.workspace_path):
                # Пропускаем скрытые папки
                dirs[:] = [d for d in dirs if not d.startswith('.')]
                
                for file in files:
                    if file_extension and not file.endswith(file_extension):
                        continue
                    
                    file_path = Path(root) / file
                    rel_path = str(file_path.relative_to(self.workspace_path))
                    
                    try:
                        with open(file_path, 'r', encoding='utf-8') as f:
                            content = f.read()
                        
                        if pattern.lower() in content.lower():
                            
                            lines = content.split('\n')
                            matched_lines = []
                            
                            for i, line in enumerate(lines, 1):
                                if pattern.lower() in line.lower():
                                    # Строка + 2 строки контекста
                                    start = max(0, i - 3)
                                    end = min(len(lines), i + 2)
                                    matched_lines.append({
                                        'line': i,
                                        'content': line.strip(),
                                        'context': '\n'.join(lines[start:end]),
                                    })
                            
                            matches.append({
                                'file': rel_path,
                                'matches': matched_lines[:20],  # Макс 20 совпадений
                            })
                    except UnicodeDecodeError:
                        continue
            
            return {
                'success': True,
                'pattern': pattern,
                'file_extension': file_extension,
                'matches': matches,
                'count': len(matches),
            }
        except Exception as e:
            logger.exception(f'Ошибка поиска по проекту: {e}')
            return {'error': str(e)}



_mcp_tools: Dict[str, LuaMCPTools] = {}


def get_mcp_tools(workspace_path: str) -> LuaMCPTools:
    """Получение MCP инструментов для workspace"""
    workspace_key = str(workspace_path)
    
    if workspace_key not in _mcp_tools:
        _mcp_tools[workspace_key] = LuaMCPTools(workspace_path)
        logger.info(f'MCP инструменты созданы для {workspace_path}')
    
    return _mcp_tools[workspace_key]
