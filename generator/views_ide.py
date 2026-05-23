"""
IDE Editor Views

Веб-интерфейс редактора кода Lua с Monaco Editor:
- Редактирование файлов
- Валидация синтаксиса
- Запуск кода
- Древовидная структура файлов
"""

import os
import json
import logging
from pathlib import Path

from django.shortcuts import render, get_object_or_404
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt

from generator.models import Chat, Workspace
from lua_mcp_server.tools import get_mcp_tools

logger = logging.getLogger(__name__)


def ide_view(request, chat_id):
    """Страница IDE редактора"""
    chat = get_object_or_404(Chat, id=chat_id)

    
    workspace_path = None
    try:
        workspace = Workspace.objects.get(chat=chat)
        workspace_path = workspace.path
        
        
        if not os.path.exists(workspace_path):
            os.makedirs(workspace_path, exist_ok=True)
            logger.info(f'Workspace создан: {workspace_path}')
    except Workspace.DoesNotExist:
        pass

    return render(request, 'generator/ide.html', {
        'chat': chat,
        'workspace_path': workspace_path,
    })


@require_http_methods(["GET"])
@csrf_exempt
def list_files_tree(request, chat_id):
    """Получить дерево файлов workspace"""
    try:
        chat = Chat.objects.get(id=chat_id)
        workspace = Workspace.objects.get(chat=chat)
        
        if not os.path.exists(workspace.path):
            return JsonResponse({
                'success': False,
                'error': 'Workspace не найден',
                'files': [],
            })
        
        
        files_tree = build_files_tree(workspace.path, workspace.path)
        
        return JsonResponse({
            'success': True,
            'files': files_tree,
            'workspace_path': workspace.path,
        })
    except Workspace.DoesNotExist:
        return JsonResponse({
            'success': False,
            'error': 'Workspace не найден',
            'files': [],
        })
    except Exception as e:
        logger.exception(f'Ошибка получения дерева файлов: {e}')
        return JsonResponse({'error': str(e)}, status=500)


def build_files_tree(root_path, current_path, depth=0):
    """Рекурсивное построение дерева файлов"""
    if depth > 10:  # Максимальная глубина
        return []
    
    items = []
    
    try:
        with os.scandir(current_path) as entries:
            for entry in sorted(entries, key=lambda x: (not x.is_dir(), x.name.lower())):
                
                if entry.name.startswith('.'):
                    continue
                
                rel_path = os.path.relpath(entry.path, root_path)
                
                item = {
                    'name': entry.name,
                    'path': entry.path,
                    'rel_path': rel_path,
                    'type': 'directory' if entry.is_dir() else 'file',
                    'is_lua': entry.name.endswith('.lua'),
                }
                
                
                if entry.is_dir():
                    item['children'] = build_files_tree(root_path, entry.path, depth + 1)
                    item['expanded'] = depth < 2  # Раскрываем первые 2 уровня
                
                items.append(item)
    except PermissionError:
        pass
    except Exception as e:
        logger.warning(f'Ошибка сканирования {current_path}: {e}')
    
    return items


@require_http_methods(["GET"])
@csrf_exempt
def read_file(request, chat_id):
    """Чтение файла"""
    try:
        chat = Chat.objects.get(id=chat_id)
        workspace = Workspace.objects.get(chat=chat)
        
        file_path = request.GET.get('path', '')
        if not file_path:
            return JsonResponse({'error': 'Путь не указан'}, status=400)
        
        
        full_path = os.path.join(workspace.path, file_path)
        real_path = os.path.realpath(full_path)
        real_workspace = os.path.realpath(workspace.path)
        
        if not real_path.startswith(real_workspace):
            return JsonResponse({'error': 'Недопустимый путь'}, status=403)
        
        if not os.path.exists(full_path):
            return JsonResponse({'error': 'Файл не найден'}, status=404)
        
        if os.path.isdir(full_path):
            return JsonResponse({'error': 'Это папка, а не файл'}, status=400)
        
        with open(full_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # Вычисляем хеш для мониторинга изменений
        import hashlib
        file_hash = hashlib.md5(content.encode('utf-8')).hexdigest()
        file_mtime = os.path.getmtime(full_path)
        
        return JsonResponse({
            'success': True,
            'path': file_path,
            'content': content,
            'size': len(content),
            'hash': file_hash,
            'mtime': file_mtime,
        })
    except UnicodeDecodeError as e:
        return JsonResponse({'error': f'Не удалось прочитать файл (бинарный): {str(e)}'}, status=400)
    except Exception as e:
        logger.exception(f'Ошибка чтения файла: {e}')
        return JsonResponse({'error': str(e)}, status=500)


@require_http_methods(["GET"])
@csrf_exempt
def get_file_meta(request, chat_id):
    """Получение метаданных файла (для мониторинга изменений)"""
    try:
        chat = Chat.objects.get(id=chat_id)
        workspace = Workspace.objects.get(chat=chat)
        
        file_path = request.GET.get('path', '')
        if not file_path:
            return JsonResponse({'error': 'Путь не указан'}, status=400)
        
        full_path = os.path.join(workspace.path, file_path)
        real_path = os.path.realpath(full_path)
        real_workspace = os.path.realpath(workspace.path)
        
        if not real_path.startswith(real_workspace):
            return JsonResponse({'error': 'Недопустимый путь'}, status=403)
        
        if not os.path.exists(full_path):
            return JsonResponse({'success': False, 'exists': False})
        
        import hashlib
        with open(full_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        file_hash = hashlib.md5(content.encode('utf-8')).hexdigest()
        file_mtime = os.path.getmtime(full_path)
        file_size = len(content)
        
        return JsonResponse({
            'success': True,
            'exists': True,
            'hash': file_hash,
            'mtime': file_mtime,
            'size': file_size,
        })
    except Exception as e:
        logger.exception(f'Ошибка получения метаданных: {e}')
        return JsonResponse({'error': str(e)}, status=500)


@require_http_methods(["POST"])
@csrf_exempt
def save_file(request, chat_id):
    """Сохранение файла"""
    try:
        data = json.loads(request.body)
        file_path = data.get('path', '')
        content = data.get('content', '')
        
        if not file_path:
            return JsonResponse({'error': 'Путь не указан'}, status=400)
        
        chat = Chat.objects.get(id=chat_id)
        workspace = Workspace.objects.get(chat=chat)
        
        
        full_path = os.path.join(workspace.path, file_path)
        real_path = os.path.realpath(full_path)
        real_workspace = os.path.realpath(workspace.path)
        
        if not real_path.startswith(real_workspace):
            return JsonResponse({'error': 'Недопустимый путь'}, status=403)
        
        
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        
        with open(full_path, 'w', encoding='utf-8') as f:
            f.write(content)
        
        return JsonResponse({
            'success': True,
            'path': file_path,
            'size': len(content),
        })
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)
    except Exception as e:
        logger.exception(f'Ошибка сохранения файла: {e}')
        return JsonResponse({'error': str(e)}, status=500)


@require_http_methods(["POST"])
@csrf_exempt
def validate_lua_file(request, chat_id):
    """Валидация Lua файла"""
    try:
        data = json.loads(request.body)
        code = data.get('code', '')
        
        if not code:
            return JsonResponse({'error': 'Код не предоставлен'}, status=400)
        
        from generator.services.lua_validator import LuaValidator
        
        validator = LuaValidator()
        result = validator.validate_syntax(code)
        
        return JsonResponse(result)
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)
    except Exception as e:
        logger.exception(f'Ошибка валидации: {e}')
        return JsonResponse({'error': str(e)}, status=500)


@require_http_methods(["POST"])
@csrf_exempt
def run_lua_file(request, chat_id):
    """Запуск Lua кода"""
    try:
        data = json.loads(request.body)
        code = data.get('code', '')
        timeout = data.get('timeout', 10)
        
        if not code:
            return JsonResponse({'error': 'Код не предоставлен'}, status=400)
        
        from generator.services.lua_validator import LuaSandbox
        
        sandbox = LuaSandbox()
        result = sandbox.run(code, timeout=timeout)
        
        return JsonResponse(result)
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)
    except Exception as e:
        logger.exception(f'Ошибка запуска: {e}')
        return JsonResponse({'error': str(e)}, status=500)


@require_http_methods(["POST"])
@csrf_exempt
def create_file(request, chat_id):
    """Создание нового файла"""
    try:
        data = json.loads(request.body)
        file_path = data.get('path', '')
        content = data.get('content', '')
        is_dir = data.get('is_dir', False)  # Получаем флаг папки
        
        if not file_path:
            return JsonResponse({'error': 'Путь не указан'}, status=400)
        
        chat = Chat.objects.get(id=chat_id)
        workspace = Workspace.objects.get(chat=chat)
        
        full_path = os.path.join(workspace.path, file_path)
        
        if os.path.exists(full_path):
            return JsonResponse({'error': 'Файл или папка уже существует'}, status=400)
        
        if is_dir:
            
            os.makedirs(full_path, exist_ok=True)
        else:
            
            os.makedirs(os.path.dirname(full_path), exist_ok=True)
            with open(full_path, 'w', encoding='utf-8') as f:
                f.write(content or '')
        
        return JsonResponse({
            'success': True,
            'path': file_path,
        })
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)
    except Exception as e:
        logger.exception(f'Ошибка создания файла: {e}')
        return JsonResponse({'error': str(e)}, status=500)


@require_http_methods(["DELETE", "POST"])
@csrf_exempt
def delete_file(request, chat_id):
    """Удаление файла"""
    try:
        chat = Chat.objects.get(id=chat_id)
        workspace = Workspace.objects.get(chat=chat)
        
        if request.method == 'DELETE':
            file_path = request.GET.get('path', '')
        else:
            data = json.loads(request.body)
            file_path = data.get('path', '')
        
        if not file_path:
            return JsonResponse({'error': 'Путь не указан'}, status=400)
        
        full_path = os.path.join(workspace.path, file_path)
        
        if not os.path.exists(full_path):
            return JsonResponse({'error': 'Файл не найден'}, status=404)
        
        if os.path.isdir(full_path):
            
            import shutil
            shutil.rmtree(full_path)
        else:
            os.remove(full_path)
        
        return JsonResponse({
            'success': True,
            'path': file_path,
        })
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)
    except Exception as e:
        logger.exception(f'Ошибка удаления файла: {e}')
        return JsonResponse({'error': str(e)}, status=500)


@require_http_methods(["POST"])
@csrf_exempt
def rename_file(request, chat_id):
    """Переименование файла/папки"""
    try:
        data = json.loads(request.body)
        old_path = data.get('old_path', '')
        new_path = data.get('new_path', '')

        if not old_path or not new_path:
            return JsonResponse({'error': 'Пути не указаны'}, status=400)

        chat = Chat.objects.get(id=chat_id)
        workspace = Workspace.objects.get(chat=chat)

        old_full_path = os.path.join(workspace.path, old_path)
        new_full_path = os.path.join(workspace.path, new_path)

        if not os.path.exists(old_full_path):
            return JsonResponse({'error': 'Файл не найден'}, status=404)

        if os.path.exists(new_full_path):
            return JsonResponse({'error': 'Файл с таким именем уже существует'}, status=400)

        
        os.makedirs(os.path.dirname(new_full_path), exist_ok=True)

        
        os.rename(old_full_path, new_full_path)

        return JsonResponse({
            'success': True,
            'old_path': old_path,
            'new_path': new_path,
        })
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)
    except Exception as e:
        logger.exception(f'Ошибка переименования: {e}')
        return JsonResponse({'error': str(e)}, status=500)


@require_http_methods(["GET"])
@csrf_exempt
def search_files(request, chat_id):
    """Поиск по файлам"""
    try:
        query = request.GET.get('q', '')
        if not query:
            return JsonResponse({'error': 'Поисковый запрос не указан'}, status=400)
        
        chat = Chat.objects.get(id=chat_id)
        workspace = Workspace.objects.get(chat=chat)
        
        tools = get_mcp_tools(workspace.path)
        result = tools.search_in_project(query)
        
        return JsonResponse(result)
    except Exception as e:
        logger.exception(f'Ошибка поиска: {e}')
        return JsonResponse({'error': str(e)}, status=500)
