"""
Views для генератора Lua-кода
"""

import json
import logging
import os
import re
import uuid
from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.utils import timezone
from django.conf import settings
from asgiref.sync import sync_to_async

from .models import Chat, Message, FileAttachment, SandboxResult, SystemPrompt, Workspace, AgentLog
from .services.agents.manager import agent_manager
from .services.agents.base import AgentStatus
from .services.llm_service import LLMService
from .services.lua_validator import LuaValidator, LuaSandbox


# === Страницы ===

def index(request):
    """Главная страница - список чатов"""
    chats = Chat.objects.all()[:20]  # Последние 20 чатов
    return render(request, 'generator/index.html', {'chats': chats})


def chat_view(request, chat_id=None):
    """Страница чата"""
    if chat_id:
        chat = get_object_or_404(Chat, id=chat_id)
    else:
        chat = Chat.objects.create(name='Новый чат')
        return redirect('chat', chat_id=chat.id)
    
    messages = chat.messages.all().select_related('chat')
    chats = Chat.objects.all()[:20]  
    
    # Получаем последний код для редактирования
    last_lua_code = ''
    for msg in messages.reverse():
        if msg.lua_code:
            last_lua_code = msg.lua_code
            break
    
    return render(request, 'generator/chat.html', {
        'chat': chat,
        'messages': messages,
        'last_lua_code': last_lua_code,
        'chats': chats,
        'current_chat': chat,
    })


# === API: Чаты ===

@require_http_methods(["POST"])
def create_chat(request):
    """Создание нового чата"""
    import json
    from .models import Workspace
    from django.conf import settings as django_settings
    from pathlib import Path
    
    name = 'Новый чат'
    chat_settings = {}  
    
    if request.content_type.startswith('application/json'):
        try:
            data = json.loads(request.body)
            name = data.get('name', name)
            chat_settings = data.get('settings', {})
        except json.JSONDecodeError:
            pass
    
    chat = Chat.objects.create(name=name)
    
    # Создаем workspace в media/attachments/<chat_id>/
    workspace_path = str(django_settings.MEDIA_ROOT / 'attachments' / str(chat.id))
    Workspace.objects.create(chat=chat, path=workspace_path)
    
    # Применяем настройки если есть
    if chat_settings:
        chat.model_temperature = chat_settings.get('temperature', 0.7)
        chat.model_max_tokens = chat_settings.get('max_tokens', 2048)
        chat.model_top_p = chat_settings.get('top_p', 0.9)
        chat.save()
    
    return JsonResponse({
        'success': True,
        'chat_id': str(chat.id),
        'name': chat.name,
        'workspace_path': workspace_path,
    })


@require_http_methods(["POST"])
def delete_chat(request, chat_id):
    """Удаление чата"""
    import os
    import shutil
    
    logger = logging.getLogger(__name__)

    chat = get_object_or_404(Chat, id=chat_id)

    # Проверяем нужно ли удалять workspace
    delete_workspace = request.POST.get('delete_workspace', 'false').lower() == 'true'

    workspace_path = None
    workspace_exists = False
    if delete_workspace:
        
        try:
            workspace = Workspace.objects.get(chat=chat)
            workspace_path = str(settings.MEDIA_ROOT / 'attachments' / workspace.path)
            workspace_exists = os.path.exists(workspace_path)
        except Workspace.DoesNotExist:
            workspace_path = str(settings.MEDIA_ROOT / 'attachments' / chat_id)
            workspace_exists = False

    
    chat.delete()

    
    if delete_workspace and workspace_path and workspace_exists:
        try:
            shutil.rmtree(workspace_path)
            logger.info(f'Workspace удален: {workspace_path}')
        except Exception as e:
            logger.warning(f'Не удалось удалить workspace {workspace_path}: {e}')

    return JsonResponse({
        'success': True,
        'workspace_exists': workspace_exists,
        'workspace_path': 'media/attachments/' + chat_id + '/' if workspace_exists else None
    })


@require_http_methods(["POST"])
def rename_chat(request, chat_id):
    """Переименование чата"""
    chat = get_object_or_404(Chat, id=chat_id)
    name = request.POST.get('name', chat.name)
    chat.name = name
    chat.save()
    return JsonResponse({'success': True, 'name': chat.name})


@require_http_methods(["GET", "PUT"])
def chat_settings(request, chat_id):
    """Настройки чата (температура, max_tokens, top_p)"""
    import logging
    logger = logging.getLogger(__name__)
    import json
    
    chat = get_object_or_404(Chat, id=chat_id)
    
    if request.method == 'GET':
        logger.info(f"Загрузка настроек чата {chat_id}: temp={chat.model_temperature}, model={chat.model_name}")
        return JsonResponse({
            'success': True,
            'settings': {
                'temperature': chat.model_temperature,
                'max_tokens': chat.model_max_tokens,
                'top_p': chat.model_top_p,
                'model_name': chat.model_name,
            },
        })
    
    
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)
    
    old_settings = f"temp={chat.model_temperature}, model={chat.model_name}"

    if 'temperature' in data:
        chat.model_temperature = max(0.1, min(1.0, float(data['temperature'])))
    if 'max_tokens' in data:
        chat.model_max_tokens = max(256, min(8192, int(data['max_tokens'])))
    if 'top_p' in data:
        chat.model_top_p = max(0.0, min(1.0, float(data['top_p'])))
    if 'model_name' in data:
        chat.model_name = data['model_name']

    chat.save()

    logger.info(f"Обновление настроек чата {chat_id}: {old_settings} → model={chat.model_name}")

    return JsonResponse({
        'success': True,
        'settings': {
            'temperature': chat.model_temperature,
            'max_tokens': chat.model_max_tokens,
            'top_p': chat.model_top_p,
            'model_name': chat.model_name,
        },
    })


@require_http_methods(["GET", "PUT"])
def system_prompt(request):
    """Системный промпт (общий для всех диалогов)"""
    import logging
    logger = logging.getLogger(__name__)
    import json
    
    if request.method == 'GET':
        prompt = SystemPrompt.get_active()
        logger.info(f"Загрузка системного промпта: {prompt.content[:50] if prompt else 'None'}...")
        return JsonResponse({
            'success': True,
            'content': prompt.content if prompt else '',
        })
    
    
    try:
        data = json.loads(request.body)
        content = data.get('content', '')
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)
    
    prompt = SystemPrompt.get_active()
    old_content = prompt.content[:50] if prompt else 'None'
    
    if not prompt:
        prompt = SystemPrompt.objects.create(content=content)
        logger.info(f"Создан новый системный промпт: {content[:50]}...")
    else:
        prompt.content = content
        prompt.save()
        logger.info(f"Обновление системного промпта: {old_content}... → {content[:50]}...")
    
    return JsonResponse({
        'success': True,
        'content': prompt.content,
    })


# === API: Агенты ===

@require_http_methods(["POST"])
@csrf_exempt
def start_agents(request, chat_id):
    """Запуск агентской системы"""
    import asyncio
    import json
    import logging
    from asgiref.sync import async_to_sync

    logger = logging.getLogger(__name__)
    chat = get_object_or_404(Chat, id=chat_id)

    try:
        data = json.loads(request.body)
        task = data.get('task', '')
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)

    if not task:
        return JsonResponse({'error': 'Задача не предоставлена'}, status=400)

    try:
        
        from .models import Message
        user_message = Message.objects.create(
            chat=chat,
            role='user',
            content=task,
        )
        logger.info(f"Сообщение пользователя сохранено: {task[:50]}...")

        
        workspace, created = Workspace.objects.get_or_create(
            chat=chat,
            defaults={'path': str(chat.id)},
        )

        
        from .models import AgentSession
        db_session = AgentSession.objects.create(
            chat=chat,
            task=task,
            status='running'
        )

        
        chat.active_session_id = db_session.id
        chat.save(update_fields=['active_session_id'])

        
        async def create_session_async():
            return await agent_manager.create_session(chat, task, db_session)

        session = async_to_sync(create_session_async)()

        
        async def run_session_async():
            from asgiref.sync import sync_to_async
            
            try:
                result = await agent_manager.run_session(session.id)
                logger.info(f'Сессия {session.id} завершена: {result[:100] if result else "None"}')

                # Проверяем, был ли это Clarifier
                clarifier_log = await sync_to_async(
                    lambda: AgentLog.objects.filter(
                        chat=chat, 
                        session=db_session,
                        agent='clarifier',
                        status='completed'
                    ).first()
                )()

                if clarifier_log:
                    # Анкетатор завершил работу - создаём сообщение с вопросами
                    from .models import Message
                    assistant_message = await sync_to_async(Message.objects.create)(
                        chat=chat,
                        role='assistant',
                        content=f"🤔 **Уточняющие вопросы:**\n\n{clarifier_log.result}",
                    )
                    
                    # Устанавливаем статус clarifying
                    db_session.status = 'clarifying'
                    await sync_to_async(db_session.save, thread_sensitive=True)(update_fields=['status'])
                else:
                    await sync_to_async(db_session.save, thread_sensitive=True)(update_fields=['status'])

                await sync_to_async(chat.save, thread_sensitive=True)(update_fields=['active_session_id'])
            except Exception as e:
                logger.exception(f'Сессия {session.id} ошибкой: {e}')
                
                
                db_session.status = 'error'
                await sync_to_async(db_session.save, thread_sensitive=True)(update_fields=['status'])
                
                
                await sync_to_async(chat.save, thread_sensitive=True)(update_fields=['active_session_id'])
            finally:
                await agent_manager.cleanup_session(session.id)

        
        import threading
        def run_in_thread():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                loop.run_until_complete(run_session_async())
            finally:
                loop.close()

        thread = threading.Thread(target=run_in_thread, daemon=True)
        thread.start()

        return JsonResponse({
            'success': True,
            'session_id': str(db_session.id),  
            'workspace_path': str(workspace.path),
            'message': 'Агенты запущены',
        })
    except Exception as e:
        logger.exception(f'Ошибка запуска агентов: {e}')
        return JsonResponse({'error': str(e)}, status=500)


@require_http_methods(["GET"])
def agent_logs(request, chat_id):
    """Логи агентов"""
    logger = logging.getLogger(__name__)
    
    chat = get_object_or_404(Chat, id=chat_id)
    logs = AgentLog.objects.filter(chat=chat).order_by('-created_at')[:50]

    
    active_session_id = chat.active_session_id

    logger.info(f'[agent_logs] Chat {chat_id} active_session_id: {active_session_id}')
    logger.info(f'[agent_logs] Всего логов: {logs.count()}')
    for log in logs[:3]:
        logger.info(f'[agent_logs]   Лог {log.id} agent: {log.agent} session: {log.session_id}')

    return JsonResponse({
        'success': True,
        'logs': [
            {
                'id': str(log.id),
                'agent': log.agent,
                'status': log.status,
                'action': log.action,
                'thought': log.thought,
                'result': log.result,
                'diff': log.diff,
                'created_at': log.created_at.isoformat(),
                'session_id': str(log.session_id) if log.session_id else None,
            }
            for log in logs
        ],
        'session_id': str(active_session_id) if active_session_id else None,
    })


async def run_agent_session(session_id: str):
    """Фоновая задача запуска агентов"""
    logger = logging.getLogger(__name__)
    try:
        result = await agent_manager.run_session(session_id)
        logger.info(f'Сессия {session_id} завершена: {result[:100]}')
    except Exception as e:
        logger.exception(f'Сессия {session_id} ошибкой: {e}')
    finally:
        await agent_manager.cleanup_session(session_id)


# === API: Сообщения ===

@require_http_methods(["PUT", "POST", "GET"])
@csrf_exempt
def edit_message(request, chat_id, message_id):
    """Редактирование сообщения или получение данных"""
    import json
    
    chat = get_object_or_404(Chat, id=chat_id)
    message = get_object_or_404(Message, id=message_id, chat=chat)
    
    
    if request.method == 'GET':
        return JsonResponse({
            'id': str(message.id),
            'content': message.content,
            'lua_code': message.lua_code or '',
            'role': message.role,
        })
    
    
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)
    
    new_content = data.get('content', message.content)
    new_lua_code = data.get('lua_code', message.lua_code)
    
    # Обновляем сообщение
    message.content = new_content
    message.lua_code = new_lua_code
    message.is_validated = False  # Сбрасываем валидацию
    message.validation_result = ''
    message.save()
    
    
    message.sandbox_results.all().delete()
    
    return JsonResponse({
        'success': True,
        'message': {
            'id': str(message.id),
            'content': message.content,
            'lua_code': message.lua_code,
            'role': message.role,
        },
    })


@require_http_methods(["DELETE", "POST"])
@csrf_exempt
def delete_message(request, chat_id, message_id):
    """Удаление сообщения"""
    chat = get_object_or_404(Chat, id=chat_id)
    message = get_object_or_404(Message, id=message_id, chat=chat)
    
    
    for attachment in message.attachments.all():
        if attachment.file and os.path.isfile(attachment.file.path):
            try:
                os.remove(attachment.file.path)
            except:
                pass
        attachment.delete()
    
    
    message.delete()
    
    return JsonResponse({'success': True})


@require_http_methods(["POST"])
@csrf_exempt
def send_message(request, chat_id):
    """
    Отправка сообщения и генерация ответа

    Принимает:
    - content: текст сообщения (из POST или JSON)
    - files: опционально, загружаемые файлы (макс. 5, текстовые форматы)
    """
    from .services.file_parser import FileParserService
    from .services.generation_manager import generation_manager
    import logging
    import threading

    logger = logging.getLogger(__name__)

    chat = get_object_or_404(Chat, id=chat_id)

    
    if request.content_type.startswith('application/json'):
        try:
            data = json.loads(request.body)
            content = data.get('content', '')
        except json.JSONDecodeError:
            return JsonResponse({'error': 'Invalid JSON'}, status=400)
    else:
        
        content = request.POST.get('content', '')

    if not content:
        return JsonResponse({'error': 'Пустое сообщение'}, status=400)

    
    user_message = Message.objects.create(
        chat=chat,
        role='user',
        content=content,
    )

    
    file_errors = []
    files_data = []
    total_parsed_length = 0

    
    for key in sorted(request.FILES.keys()):  
        if not key.startswith('file_'):
            continue
            
        file = request.FILES[key]

        
        success, file_type, result = FileParserService.parse_file(file)

        if success:
            
            attachment = FileAttachment.objects.create(
                message=user_message,
                file=file,
                original_name=file.name,
            )

            # Сразу удаляем физический файл — нам нужно только содержимое
            import os
            if os.path.isfile(attachment.file.path):
                os.remove(attachment.file.path)
                logger.debug(f"Файл удалён: {attachment.file.path}")

            
            preview_lines = '\n'.join(result.split('\n')[:5])
            logger.info(f"Ξ Файл: {file.name} ({file_type})")
            logger.info(f"Первые 5 строк:\n{preview_lines}...")

            files_data.append({
                'name': file.name,
                'type': file_type,
                'content': result,
            })
            total_parsed_length += len(result)
        else:
            file_errors.append(f'{file.name}: {result}')

    logger.info(f"Всего файлов обработано: {len(files_data)}, общий размер текста: {total_parsed_length} символов")
    
    
    if files_data:
        content = content + FileParserService.format_for_prompt(files_data)
    
    
    if file_errors:
        error_text = '\n\n⚠️ Ошибки загрузки файлов:\n' + '\n'.join(file_errors)
        
        logger.warning(f'File errors: {file_errors}')
    
    
    try:
        llm = LLMService()
        
        
        chat_history = []
        for msg in chat.messages.all()[:20]:
            chat_history.append({
                'role': msg.role,
                'content': msg.content,
            })
        
        
        previous_code = ''
        for msg in reversed(list(chat.messages.all())):
            if msg.lua_code:
                previous_code = msg.lua_code
                break

        
        result_container = {'lua_code': None, 'error': None}

        def generate_target():
            try:
                
                system_prompt = SystemPrompt.get_active()
                system_content = system_prompt.content if system_prompt else ''
                
                logger.info(f"Генерация кода для чата {chat.id} с настройками: temp={chat.model_temperature}, max_tokens={chat.model_max_tokens}, top_p={chat.model_top_p}")
                logger.info(f"Системный промпт: {system_content[:50]}...")
                
                lua_code = llm.generate_lua(
                    user_prompt=content,
                    previous_code=previous_code,
                    chat_history=chat_history,
                    temperature=chat.model_temperature,
                    max_tokens=chat.model_max_tokens,
                    top_p=chat.model_top_p,
                    system_prompt=system_content,
                )
                result_container['lua_code'] = lua_code
                logger.info(f"Генерация завершена успешно, код length={len(lua_code)}")
            except Exception as e:
                result_container['error'] = str(e)
                logger.error(f"Ошибка генерации: {e}")
        
        
        gen_thread = threading.Thread(target=generate_target)
        gen_task = generation_manager.start_generation(str(chat.id), gen_thread)
        gen_thread.start()
        
        
        while gen_thread.is_alive():
            if gen_task.cancelled:
                generation_manager.cleanup_finished(str(chat.id))
                return JsonResponse({
                    'success': False,
                    'error': 'Генерация отменена пользователем',
                    'user_message': {
                        'id': str(user_message.id),
                        'content': user_message.content,
                        'role': user_message.role,
                    },
                })
            gen_thread.join(timeout=0.5)
        
        
        if result_container['error']:
            raise Exception(result_container['error'])
        
        lua_code = result_container['lua_code']
        
        if not lua_code:
            raise Exception('Генерация вернула пустой результат')

        
        assistant_message = Message.objects.create(
            chat=chat,
            role='assistant',
            content='Вот сгенерированный Lua-код:',  
            lua_code=lua_code,
        )

        
        if chat.messages.count() == 2:  
            chat.name = content[:50] + ('...' if len(content) > 50 else '')
            chat.save()

        
        generation_manager.cleanup_finished(str(chat.id))

        return JsonResponse({
            'success': True,
            'user_message': {
                'id': str(user_message.id),
                'content': user_message.content,
                'role': user_message.role,
            },
            'assistant_message': {
                'id': str(assistant_message.id),
                'content': assistant_message.content,
                'lua_code': assistant_message.lua_code,
                'role': assistant_message.role,
            },
        })

    except Exception as e:
        generation_manager.cleanup_finished(str(chat.id))
        return JsonResponse({
            'error': f'Ошибка генерации: {str(e)}',
            'user_message': {
                'id': str(user_message.id),
                'content': user_message.content,
                'role': user_message.role,
            },
        }, status=500)


# === API: Валидация ===

@require_http_methods(["POST"])
@csrf_exempt
def validate_code(request, chat_id=None, message_id=None):
    """
    Валидация Lua-кода через luac
    
    Если message_id указан, валидируем код из сообщения.
    Иначе ожидаем код в теле запроса.
    """
    code = ''
    
    if message_id:
        message = get_object_or_404(Message, id=message_id)
        code = message.lua_code
    else:
        try:
            data = json.loads(request.body)
            code = data.get('code', '')
        except json.JSONDecodeError:
            return JsonResponse({'error': 'Invalid JSON'}, status=400)
    
    if not code:
        return JsonResponse({'error': 'Код не предоставлен'}, status=400)
    
    validator = LuaValidator()
    result = validator.validate_syntax(code)
    
    # Если указано message_id, сохраняем результат
    if message_id:
        message = get_object_or_404(Message, id=message_id)
        message.is_validated = result['is_valid']
        message.validation_result = json.dumps(result, ensure_ascii=False)
        message.save()
    
    return JsonResponse(result)


@require_http_methods(["POST"])
@csrf_exempt
def validate_with_llm(request, chat_id=None, message_id=None):
    """Валидация кода через LLM"""
    code = ''
    
    if message_id:
        message = get_object_or_404(Message, id=message_id)
        code = message.lua_code
    else:
        try:
            data = json.loads(request.body)
            code = data.get('code', '')
        except json.JSONDecodeError:
            return JsonResponse({'error': 'Invalid JSON'}, status=400)
    
    if not code:
        return JsonResponse({'error': 'Код не предоставлен'}, status=400)
    
    try:
        llm = LLMService()
        result = llm.validate_with_llm(code)
        
        if message_id:
            message = get_object_or_404(Message, id=message_id)
            message.validation_result = json.dumps(result, ensure_ascii=False)
            message.save()
        
        return JsonResponse(result)
        
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


# === API: Песочница ===

@require_http_methods(["POST"])
@csrf_exempt
def run_in_sandbox(request, chat_id=None, message_id=None):
    """
    Запуск кода в песочнице
    """
    import logging
    logger = logging.getLogger(__name__)
    
    code = ''
    timeout = 10

    if message_id:
        message = get_object_or_404(Message, id=message_id)
        code = message.lua_code
        logger.info(f"Запуск песочницы для message_id={message_id}, код length={len(code)}")
    else:
        try:
            data = json.loads(request.body)
            code = data.get('code', '')
            timeout = data.get('timeout', 10)
            logger.info(f"Запуск песочницы из JSON, код length={len(code)}")
        except json.JSONDecodeError:
            return JsonResponse({'error': 'Invalid JSON'}, status=400)

    if not code:
        logger.warning("Код не предоставлен")
        return JsonResponse({'error': 'Код не предоставлен'}, status=400)

    logger.info(f"Создание LuaSandbox...")
    sandbox = LuaSandbox()
    logger.info(f"lua_path: {sandbox.lua_path}")
    
    logger.info(f"Запуск кода с timeout={timeout}...")
    result = sandbox.run(code, timeout=timeout)
    logger.info(f"Результат: {result}")

    
    if message_id:
        message = get_object_or_404(Message, id=message_id)
        sandbox_result = SandboxResult.objects.create(
            message=message,
            status='success' if result['success'] else 'error',
            output=result['output'],
            error=result['error'],
            execution_time=result['execution_time'],
        )
        result['id'] = str(sandbox_result.id)

    logger.info(f"Возврат результата: {result}")
    return JsonResponse(result)


# === API: Редактирование кода ===

@require_http_methods(["POST"])
@csrf_exempt
def edit_code(request, chat_id, message_id):
    """
    Редактирование кода моделью
    
    Ожидает JSON:
    {
        "instruction": "что изменить в коде"
    }
    """
    message = get_object_or_404(Message, id=message_id)
    
    if not message.lua_code:
        return JsonResponse({'error': 'Сообщение не содержит код'}, status=400)
    
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)
    
    instruction = data.get('instruction', '')
    
    if not instruction:
        return JsonResponse({'error': 'Инструкция не предоставлена'}, status=400)
    
    try:
        llm = LLMService()
        
        
        chat_history = []
        for msg in message.chat.messages.all()[:20]:
            if msg.id == message.id:
                break
            chat_history.append({
                'role': msg.role,
                'content': msg.content,
            })
        
        
        new_code = llm.generate_lua(
            user_prompt=instruction,
            previous_code=message.lua_code,
            chat_history=chat_history,
        )
        
        
        new_message = Message.objects.create(
            chat=message.chat,
            role='assistant',
            content=f'Обновлённый код по запросу: "{instruction}"',
            lua_code=new_code,
        )
        
        return JsonResponse({
            'success': True,
            'message': {
                'id': str(new_message.id),
                'content': new_message.content,
                'lua_code': new_message.lua_code,
            },
        })
        
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)


# === API: Файлы ===

@require_http_methods(["POST"])
@csrf_exempt
def validate_files(request, chat_id):
    """
    Валидация и парсинг файлов перед прикреплением
    
    Возвращает статус парсинга для каждого файла
    """
    import logging
    logger = logging.getLogger(__name__)
    
    from .services.file_parser import FileParserService
    
    chat = get_object_or_404(Chat, id=chat_id)
    
    results = []
    total_size = 0
    
    for key in request.FILES:
        file = request.FILES[key]
        file_size = file.size
        
        
        is_supported = FileParserService.is_supported(file.name)
        max_file_size = FileParserService._get_max_file_size()
        is_too_large = file_size > max_file_size
        total_size += file_size
        
        result = {
            'name': file.name,
            'size': file_size,
            'size_mb': round(file_size / 1024 / 1024, 2),
            'valid': False,
            'error': None,
            'preview': None,
        }
        
        if not is_supported:
            result['error'] = f'Неподдерживаемый формат'
            results.append(result)
            continue
        
        if is_too_large:
            result['error'] = f'Слишком большой (макс. {max_file_size // 1024 // 1024}MB)'
            results.append(result)
            continue
        
        # Парсинг файла
        success, file_type, content = FileParserService.parse_file(file)
        
        if success:
            result['valid'] = True
            result['type'] = file_type
            
            result['preview'] = content[:100].replace('\n', ' ') + ('...' if len(content) > 100 else '')
            result['content_length'] = len(content)
            result['content'] = content  
            logger.info(f"✓ Файл распарсен: {file.name} ({file_type}, {len(content)} символов)")
        else:
            result['error'] = content
            logger.warning(f"✗ Ошибка парсинга {file.name}: {content}")
        
        results.append(result)
    
    # Проверка общего размера
    max_total_size = FileParserService._get_max_total_size()
    if total_size > max_total_size:
        for r in results:
            if r['valid']:
                r['valid'] = False
                r['error'] = f'Превышен общий лимит ({max_total_size // 1024 // 1024}MB)'
    
    all_valid = all(r['valid'] for r in results)
    
    return JsonResponse({
        'success': True,
        'all_valid': all_valid,
        'total_size_mb': round(total_size / 1024 / 1024, 2),
        'files': results,
    })


@require_http_methods(["POST"])
@csrf_exempt
def upload_file(request, chat_id):
    """Загрузка файла в чат"""
    chat = get_object_or_404(Chat, id=chat_id)
    
    if 'file' not in request.FILES:
        return JsonResponse({'error': 'Файл не предоставлен'}, status=400)
    
    file = request.FILES['file']
    
    
    last_message = chat.messages.filter(role='user').last()

    if last_message:
        attachment = FileAttachment.objects.create(
            message=last_message,
            file=file,
            original_name=file.name,
        )
    else:
        message = Message.objects.create(
            chat=chat,
            role='user',
            content=f'Файл загружен: {file.name}',
        )
        attachment = FileAttachment.objects.create(
            message=message,
            file=file,
            original_name=file.name,
        )
    
    return JsonResponse({
        'success': True,
        'file': {
            'id': str(attachment.id),
            'name': attachment.original_name,
            'type': attachment.file_type,
            'url': attachment.file.url,
        },
    })


@require_http_methods(["POST"])
@csrf_exempt
def generate_lua(request):
    """
    Генерация Lua-кода по текстовому описанию задачи.
    Использует JSON Schema для гарантированного формата ответа.
    
    Request body:
    {
        "prompt": "Текст задачи на естественном языке"
    }
    
    Response:
    {
        "code": "lua{...}lua"
    }
    """
    logger = logging.getLogger(__name__)
    
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({'error': 'Invalid JSON'}, status=400)
    
    prompt = data.get('prompt', '').strip()
    if not prompt:
        return JsonResponse({'error': 'prompt is required'}, status=400)
    
    try:
        llm = LLMService(model_name='gemma')

        full_prompt = f"""You are a Lua code generator for LowCode workflow systems.
Your Task: {prompt}

IMPORTANT RULES:
1. Use Lua 5.x syntax
2. Keep code concise and efficient"""

        # JSON Schema для гарантированного формата ответа
        json_schema = {
            "type": "object",
            "properties": {
                "code": {
                    "type": "string",
                    "description": "Lua code"
                }
            },
            "required": ["code"]
        }

        
        response = llm.generate(
            full_prompt,
            json_schema=json_schema,
            max_tokens=2048,
            temperature=0.3,
        )

        try:
            response = response.strip()
            if response.startswith('```json'):
                response = response[7:]
            if response.endswith('```'):
                response = response[:-3]
            response = response.strip()

            result = json.loads(response)
            code = result.get('code', '')
        except (json.JSONDecodeError, ValueError) as e:
            logger.warning(f'Не удалось распарсить JSON: {e}\nОтвет: {response[:500]}')
            # Если модель вернула не JSON — используем ответ как код
            code = response
        
        return JsonResponse({
            'code': code,
        })
        
    except Exception as e:
        logger.exception(f'Ошибка генерации Lua-кода: {e}')
        return JsonResponse({'error': str(e)}, status=500)
