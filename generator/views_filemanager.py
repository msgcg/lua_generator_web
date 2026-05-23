"""
File Manager API

API для работы с файловой системой:
- Обзор папок
- Создание workspace в любой папке
- Мониторинг изменений
"""

import os
import shutil
import logging
from pathlib import Path
from typing import Dict, List, Any, Optional

from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings

logger = logging.getLogger(__name__)


@require_http_methods(["GET"])
@csrf_exempt
def list_drives(request):
    """Получить список дисков (для Windows)"""
    try:
        if os.name == 'nt':  # Windows
            import string
            from ctypes import windll
            
            drives = []
            bitmask = windll.kernel32.GetLogicalDrives()
            for letter in string.ascii_uppercase:
                if bitmask & 1:
                    drive = f"{letter}:\\"
                    try:
                        drives.append({
                            'path': drive,
                            'name': f'Диск {letter}:',
                            'type': 'drive',
                        })
                    except:
                        pass
                bitmask >>= 1
            
            return JsonResponse({
                'success': True,
                'drives': drives,
            })
        else:  # Linux/Mac
            return JsonResponse({
                'success': True,
                'drives': [
                    {'path': '/', 'name': 'Корень', 'type': 'drive'},
                    {'path': os.path.expanduser('~'), 'name': 'Домашняя папка', 'type': 'home'},
                ],
            })
    except Exception as e:
        logger.exception(f'Ошибка получения списка дисков: {e}')
        return JsonResponse({'error': str(e)}, status=500)


@require_http_methods(["GET"])
@csrf_exempt
def list_directory(request):
    """Получить содержимое папки"""
    path = request.GET.get('path', '')
    
    if not path:
        return JsonResponse({'error': 'Путь не указан'}, status=400)
    
    try:
        
        if not os.path.isabs(path):
            return JsonResponse({'error': 'Требуется абсолютный путь'}, status=400)
        
        
        if not os.path.exists(path):
            return JsonResponse({'error': f'Папка не найдена: {path}'}, status=404)
        
        # Получаем содержимое
        items = []
        
        
        parent_path = os.path.dirname(path)
        if parent_path and parent_path != path:
            items.append({
                'name': '..',
                'path': parent_path,
                'type': 'parent',
                'size': 0,
            })
        
        # Сканируем папку
        try:
            with os.scandir(path) as entries:
                for entry in entries:
                    try:
                        # Пропускаем скрытые и системные файлы
                        if entry.name.startswith('.') and entry.is_file():
                            continue
                        
                        item = {
                            'name': entry.name,
                            'path': entry.path,
                            'type': 'directory' if entry.is_dir() else 'file',
                            'size': entry.stat().st_size if entry.is_file() else 0,
                        }
                        items.append(item)
                    except PermissionError:
                        
                        continue
        except PermissionError:
            return JsonResponse({'error': f'Нет доступа к папке: {path}'}, status=403)
        
        
        items.sort(key=lambda x: (x['type'] != 'directory', x['name'].lower()))
        
        return JsonResponse({
            'success': True,
            'path': path,
            'items': items,
        })
        
    except Exception as e:
        logger.exception(f'Ошибка сканирования папки {path}: {e}')
        return JsonResponse({'error': str(e)}, status=500)


@require_http_methods(["POST"])
@csrf_exempt
def create_workspace(request, chat_id):
    """Создать workspace в выбранной папке"""
    import json
    from generator.models import Chat, Workspace
    
    chat = Chat.objects.get(id=chat_id)
    
    try:
        data = json.loads(request.body)
        workspace_path = data.get('path', '')
        
        if not workspace_path:
            return JsonResponse({'error': 'Путь не указан'}, status=400)
        
        
        if not os.path.exists(workspace_path):
            return JsonResponse({'error': f'Папка не найдена: {workspace_path}'}, status=404)
        
        
        
        if not os.path.isdir(workspace_path):
            return JsonResponse({'error': f'Это не папка: {workspace_path}'}, status=400)
        
        # Обновляем workspace в БД
        workspace, created = Workspace.objects.get_or_create(
            chat=chat,
            defaults={'path': workspace_path},
        )
        
        if not created:
            workspace.path = workspace_path
            workspace.save()
        
        logger.info(f'Workspace создан: {workspace_path}')
        
        return JsonResponse({
            'success': True,
            'workspace_path': workspace_path,
            'message': f'Рабочая область: {workspace_path}',
        })
        
    except PermissionError:
        return JsonResponse({
            'error': 'Нет доступа. Требуется запуск от администратора.',
        }, status=403)
    except Exception as e:
        logger.exception(f'Ошибка создания workspace: {e}')
        return JsonResponse({'error': str(e)}, status=500)


@require_http_methods(["GET"])
@csrf_exempt
def get_workspace_info(request, chat_id):
    """Получить информацию о workspace"""
    from generator.models import Chat, Workspace
    
    try:
        chat = Chat.objects.get(id=chat_id)
        workspace = Workspace.objects.get(chat=chat)
        
        
        exists = os.path.exists(workspace.path)
        size = 0
        file_count = 0
        
        if exists:
            
            for root, dirs, files in os.walk(workspace.path):
                file_count += len(files)
                for f in files:
                    try:
                        size += os.path.getsize(os.path.join(root, f))
                    except:
                        pass
        
        return JsonResponse({
            'success': True,
            'path': workspace.path,
            'exists': exists,
            'size': size,
            'size_mb': round(size / 1024 / 1024, 2),
            'file_count': file_count,
        })
        
    except Workspace.DoesNotExist:
        return JsonResponse({'error': 'Workspace не найден'}, status=404)
    except Exception as e:
        logger.exception(f'Ошибка получения информации: {e}')
        return JsonResponse({'error': str(e)}, status=500)
