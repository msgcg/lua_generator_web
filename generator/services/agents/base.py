"""
Агентская система LuaAI Copilot

Агенты:
- Builder - создание и модификация кода
- Editor - рефакторинг и оптимизация
- Tester - валидация и тестирование
- Coordinator - координация работы агентов
"""

import asyncio
import logging
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from enum import Enum
import uuid

from django.conf import settings
from asgiref.sync import sync_to_async

from generator.models import Chat, AgentLog, Workspace
from generator.services.llm_service import LLMService


logger = logging.getLogger(__name__)


class AgentStatus(Enum):
    IDLE = 'idle'
    THINKING = 'thinking'
    ACTING = 'acting'
    COMMUNICATING = 'communicating'
    COMPLETED = 'completed'
    ERROR = 'error'
    CANCELLED = 'cancelled'


@dataclass
class AgentMessage:
    """Сообщение между агентами"""
    sender: str
    recipient: str
    content: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    id: str = field(default_factory=lambda: str(uuid.uuid4()))


@dataclass
class AgentThought:
    """Процесс размышления агента"""
    observation: str
    analysis: str
    plan: str
    decision: str


class BaseAgent(ABC):
    """Базовый класс агента"""

    name: str = 'base'
    description: str = 'Базовый агент'

    def __init__(self, chat: Chat, workspace: Workspace, task: str = '', db_session = None):
        self.chat = chat
        self.workspace = workspace
        self.task = task  # Задача для агента
        self.db_session = db_session  # Ссылка на сессию в БД
        # Передаем model_name из настроек чата
        self.llm = LLMService(model_name=chat.model_name)
        self.status = AgentStatus.IDLE
        self.message_queue: asyncio.Queue = asyncio.Queue()
        self.cancelled = False

    async def _get_history_context(self, max_messages: int = 5) -> str:
        """Получение истории запросов из БД"""
        from generator.models import Message
        
        
        previous_requests = await sync_to_async(
            lambda: list(Message.objects.filter(
                chat=self.chat, 
                role='user'
            ).order_by('-created_at')[:max_messages])
        )()
        
        if not previous_requests:
            return ''
        
        # Переворачиваем список чтобы старые были первыми
        previous_requests.reverse()
        
        history_parts = []
        for msg in previous_requests:
            # Сокращаем длинные запросы
            content = msg.content[:200] + '...' if len(msg.content) > 200 else msg.content
            history_parts.append(f"- {content}")
        
        return "\n\nHISTORY OF REQUESTS:\n" + "\n".join(history_parts)

    async def _get_files_context(self) -> str:
        """Получение содержимого файлов из workspace"""
        from lua_mcp_server.tools import get_mcp_tools
        
        mcp = get_mcp_tools(self.workspace.path)
        files_result = mcp.list_files()
        
        if not files_result.get('success'):
            return ''
        
        lua_files = [f for f in files_result.get('files', []) if f.endswith('.lua')]
        if not lua_files:
            return ''
        
        files_content = []
        for lua_file in lua_files[:5]:  # Макс 5 файлов
            read_result = mcp.read_file(lua_file)
            if read_result.get('success'):
                content = read_result.get('content', '')
                # Сокращаем длинные файлы
                if len(content) > 1000:
                    content = content[:500] + '\n...[truncated]...\n' + content[-500:]
                files_content.append(f"==={lua_file}===\n{content}")
        
        if not files_content:
            return ''
        
        return "\n\nCURRENT FILES:\n" + "\n\n".join(files_content)

    async def log_action(
        self,
        status: AgentStatus,
        action: str,
        thought: str = '',
        result: str = '',
        diff: str = '',
    ):
        """Логирование действия агента"""
        await sync_to_async(AgentLog.objects.create)(
            chat=self.chat,
            session=self.db_session,  
            agent=self.name,
            status=status.value,
            action=action,
            thought=thought,
            result=result,
            diff=diff,
        )
        logger.info(f'[{self.name}] {status.value}: {action}')
    
    async def send_message(self, recipient: str, content: str, metadata: Dict = None):
        """Отправка сообщения другому агенту"""
        message = AgentMessage(
            sender=self.name,
            recipient=recipient,
            content=content,
            metadata=metadata or {},
        )
        await self.message_queue.put(message)
        logger.debug(f'[{self.name}] → [{recipient}]: {content[:100]}')
    
    async def receive_message(self, timeout: float = 1.0) -> Optional[AgentMessage]:
        """Получение сообщения"""
        try:
            return await asyncio.wait_for(
                self.message_queue.get(),
                timeout=timeout
            )
        except asyncio.TimeoutError:
            return None
    
    def is_cancelled(self) -> bool:
        """Проверка отмены"""
        return self.cancelled
    
    
    @abstractmethod
    async def think(self, task: str) -> AgentThought:
        """Процесс размышления"""
        pass
    
    @abstractmethod
    async def act(self, thought: AgentThought) -> str:
        """Выполнение действия"""
        pass
    
    @abstractmethod
    async def communicate(self, result: str) -> List[AgentMessage]:
        """Коммуникация с другими агентами"""
        pass
    
    async def run(self, task: str) -> str:
        """Основной цикл работы агента"""
        try:
            # Размышление
            self.status = AgentStatus.THINKING
            await self.log_action(AgentStatus.THINKING, f'Размышление о задаче: {task[:50]}')
            thought = await self.think(task)
            
            if self.is_cancelled():
                await self.log_action(AgentStatus.CANCELLED, 'Отменено во время размышления')
                return ''
            
            # Действие
            self.status = AgentStatus.ACTING
            await self.log_action(
                AgentStatus.ACTING,
                thought.decision,
                thought=f'{thought.observation}\n{thought.analysis}\n{thought.plan}'
            )
            result = await self.act(thought)
            
            if self.is_cancelled():
                await self.log_action(AgentStatus.CANCELLED, 'Отменено во время действия')
                return ''
            
            # Коммуникация
            self.status = AgentStatus.COMMUNICATING
            messages = await self.communicate(result)
            for msg in messages:
                await self.send_message(msg.recipient, msg.content, msg.metadata)
            
            # Завершение
            self.status = AgentStatus.COMPLETED
            await self.log_action(
                AgentStatus.COMPLETED,
                'Работа завершена.',
                result=result[:500]
            )
            
            return result
            
        except Exception as e:
            self.status = AgentStatus.ERROR
            await self.log_action(
                AgentStatus.ERROR,
                f'Ошибка: {str(e)}',
                result=str(e)
            )
            logger.exception(f'[{self.name}] Ошибка: {e}')
            raise


class BuilderAgent(BaseAgent):
    """Агент-строитель - создание и модификация кода"""

    name = 'builder'
    description = 'Создает и модифицирует код'
    
    # Хранилище для файлов из JSON
    _pending_files: Dict[str, str] = {}

    async def think(self, task: str) -> AgentThought:
        
        history_context = await self._get_history_context()
        files_context = await self._get_files_context()

        
        from generator.models import SystemPrompt
        from asgiref.sync import sync_to_async
        system_prompt = await sync_to_async(SystemPrompt.get_active)()
        system_text = system_prompt.content if system_prompt else "You are a Lua coder."

        
        prompt = f"""You are a Lua coder. System instructions: {system_text}

Task: {task}
Old Tasks: {history_context}
Files information: {files_context if files_context else "\n\nEXISTING FILES:\nNone - create new files"}

Return JSON:
{{
    "files": [{{"filename": "name.lua", "content": "lua code here"}}],
    "comment": "Комментарий на русском - что делает этот код"
}}

Write ONLY valid Lua code. Include full file content."""

        logger.info(f'Builder prompt: {prompt[:500]}...')

        
        schema = {
            "type": "object",
            "properties": {
                "files": {
                    "type": "array",
                    "items": {
                        "properties": {
                            "filename": {"type": "string"},
                            "content": {"type": "string"}
                        },
                        "required": ["filename", "content"]
                    }
                },
                "comment": {"type": "string", "description": "Комментарий на русском - что делает код"}
            },
            "required": ["files", "comment"]
        }

        try:
            result = await sync_to_async(self.llm.generate_json)(
                prompt,
                schema=schema,
                max_tokens=self.chat.model_max_tokens,
                temperature=self.chat.model_temperature,
            )

            logger.info(f'Builder JSON result: {result}')

            files_info = result.get('files', [])
            decision_parts = []
            
            
            self._pending_files = {}
            for f in files_info:
                if f.get('filename') and f.get('content'):
                    filename = f['filename']
                    content = f['content']
                    self._pending_files[filename] = content
                    
                    decision_parts.append(f"CREATE {filename}: {content[:100]}...")

            decision = '\n'.join(decision_parts)

        except Exception as e:
            logger.warning(f'Не удалось распарсить JSON от Builder: {e}')
            decision = f'Ошибка парсинга JSON: {e}'
            self._pending_files = {}

        return AgentThought(
            observation=f'Задача: {task[:100]}',
            analysis='Creating Lua files',
            plan='Generate code and save to files',
            decision=decision,
        )

    async def act(self, thought: AgentThought) -> str:
        from lua_mcp_server.tools import get_mcp_tools

        mcp = get_mcp_tools(self.workspace.path)

        results = []

        
        for filename, content in self._pending_files.items():
            
            if not filename.endswith('.lua'):
                filename += '.lua'

            result = mcp.write_file(filename, content)

            if result.get('success'):
                results.append(f'✓ Создан: {filename}')
                logger.info(f'Builder создал файл: {filename}')
            else:
                results.append(f'✗ Ошибка {filename}: {result.get("error")}')

        
        self._pending_files = {}

        if not results:
            return '⚠️ Не удалось распарсить файлы из ответа'

        return '\n'.join(results)
    
    async def communicate(self, result: str) -> List[AgentMessage]:
        
        
        messages = []
        
        if 'Создан' in result or 'обновлен' in result:
            messages.append(
                AgentMessage(
                    sender=self.name,
                    recipient='editor',
                    content=f'Проверь и оптимизируй код: {result}',
                )
            )
        
        messages.append(
            AgentMessage(
                sender=self.name,
                recipient='tester',
                content=f'Проверь код: {result}',
            )
        )
        
        return messages
    
    def _parse_thought(self, text: str) -> AgentThought:
        lines = text.split('\n')
        thought = {
            'observation': '',
            'analysis': '',
            'plan': '',
            'decision': '',
        }
        
        current_key = None
        for line in lines:
            if line.startswith('OBSERVATION:'):
                current_key = 'observation'
                thought[current_key] = line.replace('OBSERVATION:', '').strip()
            elif line.startswith('ANALYSIS:'):
                current_key = 'analysis'
                thought[current_key] = line.replace('ANALYSIS:', '').strip()
            elif line.startswith('PLAN:'):
                current_key = 'plan'
                thought[current_key] = line.replace('PLAN:', '').strip()
            elif line.startswith('DECISION:'):
                current_key = 'decision'
                thought[current_key] = line.replace('DECISION:', '').strip()
            elif current_key:
                thought[current_key] += '\n' + line.strip()
        
        return AgentThought(**thought)


class EditorAgent(BaseAgent):
    """Агент-редактор - изменение существующих файлов по задаче"""

    name = 'editor'
    description = 'Изменение существующих файлов по задаче'
    
    
    _pending_files: Dict[str, str] = {}
    _pending_delete: list = []

    def __init__(self, chat: Chat, workspace: Workspace, task: str = '', db_session = None):
        super().__init__(chat, workspace, task, db_session)
        self.task = task  

    async def think(self, task: str) -> AgentThought:
        
        history_context = await self._get_history_context()
        files_context = await self._get_files_context()
        
        
        from generator.models import SystemPrompt
        from asgiref.sync import sync_to_async
        system_prompt = await sync_to_async(SystemPrompt.get_active)()
        system_text = system_prompt.content if system_prompt else "You are a code editor."

        prompt = f"""You are a code editor. System instructions: {system_text}

Task: {self.task or task}
Old Tasks: {history_context}
Files Information: {files_context}

Respond in format:
OBSERVATION: ...
ANALYSIS: ...
PLAN: ...
DECISION: ..."""

        response = await sync_to_async(self.llm.generate)(
            prompt,
            max_tokens=self.chat.model_max_tokens,
            temperature=self.chat.model_temperature,
        )

        return self._parse_thought(response)

    async def act(self, thought: AgentThought) -> str:
        """Изменение файлов через MCP"""
        from lua_mcp_server.tools import get_mcp_tools

        mcp = get_mcp_tools(self.workspace.path)

        
        list_result = mcp.list_files()
        if not list_result.get('success'):
            return f'Ошибка: {list_result.get("error")}'

        lua_files = [f for f in list_result.get('files', []) if f.endswith('.lua')]
        if not lua_files:
            return 'Нет файлов для редактирования'

        
        files_content = {}
        for lua_file in lua_files[:5]:
            read_result = mcp.read_file(lua_file)
            if read_result.get('success'):
                files_content[lua_file] = read_result.get('content', '')

        
        files_text = "\n\n".join([f"==={name}===\n{content}" for name, content in files_content.items()])

        
        from generator.models import SystemPrompt
        from asgiref.sync import sync_to_async
        system_prompt = await sync_to_async(SystemPrompt.get_active)()
        system_text = system_prompt.content if system_prompt else "You are a code editor. MODIFY existing files based on task."

        prompt = f"""You are a code editor. MODIFY existing files based on task. System instructions: {system_text}

Task: {self.task}

IMPORTANT:
- ADD new code to existing files, don't just replace everything
- Keep existing code and add new functionality
- Return FULL file content including existing code

CURRENT FILES:
{files_text}

Return JSON:
{{
    "files": [{{"filename": "name.lua", "content": "FULL new content"}}],
    "delete": ["filename.lua"],
    "comment": "Комментарий на русском - что было изменено"
}}

Return EMPTY arrays if no changes needed: {{"files": [], "delete": []}}"""

        logger.info(f'Editor prompt: {prompt[:500]}...')

        
        schema = {
            "type": "object",
            "properties": {
                "files": {
                    "type": "array",
                    "items": {
                        "properties": {
                            "filename": {"type": "string"},
                            "content": {"type": "string"}
                        },
                        "required": ["filename", "content"]
                    }
                },
                "delete": {
                    "type": "array",
                    "items": {"type": "string"}
                },
                "comment": {"type": "string", "description": "Комментарий на русском - что было изменено"}
            },
            "required": ["files", "delete", "comment"]
        }

        try:
            result = await sync_to_async(self.llm.generate_json)(
                prompt,
                schema=schema,
                max_tokens=self.chat.model_max_tokens,
                temperature=self.chat.model_temperature,
            )

            logger.info(f'Editor JSON result: {result}')

            
            self._pending_files = {}
            self._pending_delete = []
            
            for file_info in result.get('files', []):
                filename = file_info.get('filename', '')
                new_content = file_info.get('content', '')
                if filename and new_content:
                    self._pending_files[filename] = new_content
            
            self._pending_delete = result.get('delete', [])

            results = []

            
            for filename, new_content in self._pending_files.items():
                
                old_content = files_content.get(filename, '')
                if new_content and len(new_content) >= 10 and new_content != old_content:
                    write_result = mcp.write_file(filename, new_content)
                    if write_result.get('success'):
                        results.append(f'✓ Изменён: {filename}')
                        logger.info(f'Editor изменил файл: {filename}')
                    else:
                        results.append(f'✗ Ошибка: {filename}')
                elif new_content == old_content:
                    logger.info(f'Editor: файл {filename} не изменился')

            
            for filename in self._pending_delete:
                delete_result = mcp.delete_file(filename)
                if delete_result.get('success'):
                    results.append(f'✓ Удалён: {filename}')
                    logger.info(f'Editor удалил файл: {filename}')

            
            self._pending_files = {}
            self._pending_delete = []

            if not results:
                return '⊘ Без изменений'

        except Exception as e:
            logger.exception(f'Ошибка редактирования: {e}')
            return f'✗ Ошибка: {e}'

        return '\n'.join(results)

    async def communicate(self, result: str) -> List[AgentMessage]:
        
        return [
            AgentMessage(
                sender=self.name,
                recipient='tester',
                content=f'Проверь изменённый код: {result}',
            )
        ]

    def _parse_thought(self, text: str) -> AgentThought:
        lines = text.split('\n')
        thought = {'observation': '', 'analysis': '', 'plan': '', 'decision': ''}

        current_key = None
        for line in lines:
            found_key = False
            for key in thought.keys():
                if line.upper().startswith(f'{key}:'):
                    current_key = key
                    thought[current_key] = line.split(':', 1)[1].strip()
                    found_key = True
                    break
            if not found_key and current_key:
                thought[current_key] += '\n' + line.strip()

        return AgentThought(**thought)


class TesterAgent(BaseAgent):
    """Агент-тестировщик - валидация и тестирование"""
    
    name = 'tester'
    description = 'Валидация и тестирование кода'
    
    async def think(self, task: str) -> AgentThought:
        
        history_context = await self._get_history_context()
        files_context = await self._get_files_context()
        
        
        from generator.models import SystemPrompt
        from asgiref.sync import sync_to_async
        system_prompt = await sync_to_async(SystemPrompt.get_active)()
        system_text = system_prompt.content if system_prompt else "You are a Tester agent that validates and tests Lua code."

        prompt = f"""You are a Tester agent that validates and tests Lua code. System instructions: {system_text}

Task: {task}
Old Tasks: {history_context}
Files Information: {files_context}

Analyze and respond in format:
OBSERVATION: What needs to be validated
ANALYSIS: Which tests to run
PLAN: Testing plan
DECISION: Specific checks to perform"""

        response = await sync_to_async(self.llm.generate)(
            prompt,
            max_tokens=self.chat.model_max_tokens,
            temperature=self.chat.model_temperature,
        )

        return self._parse_thought(response)
    
    async def act(self, thought: AgentThought) -> str:
        
        from lua_mcp_server.tools import get_mcp_tools
        
        mcp = get_mcp_tools(self.workspace.path)
        
        
        list_result = mcp.list_files()
        
        if not list_result.get('success'):
            return f'Ошибка получения списка файлов: {list_result.get("error")}'
        
        lua_files = [f for f in list_result.get('files', []) if f.endswith('.lua')]
        
        if not lua_files:
            return 'Нет Lua файлов для валидации'
        
        results = []
        
        for lua_file in lua_files[:5]:  
            read_result = mcp.read_file(lua_file)
            
            if not read_result.get('success'):
                results.append(f'✗ {lua_file}: {read_result.get("error")}')
                continue
            
            
            validate_result = mcp.validate_lua(read_result.get('content', ''))
            
            if validate_result.get('success'):
                results.append(f'✓ {lua_file}: валиден')
            else:
                results.append(f'✗ {lua_file}: {validate_result.get("error")}')
        
        
        if lua_files:
            first_file = mcp.read_file(lua_files[0])
            if first_file.get('success'):
                run_result = mcp.run_lua(first_file.get('content', ''), timeout=5)
                if run_result.get('success'):
                    results.append(f'\n✓ Выполнение: {run_result.get("output", "")[:200]}')
                else:
                    results.append(f'\n✗ Выполнение: {run_result.get("error", "")}')
        
        return '\n'.join(results)
    
    async def communicate(self, result: str) -> List[AgentMessage]:
        
        return [
            AgentMessage(
                sender=self.name,
                recipient='coordinator',
                content=f'Результат валидации: {result}',
                metadata={'status': 'success' if 'пройдена' in result else 'error'},
            )
        ]
    
    def _parse_thought(self, text: str) -> AgentThought:
        lines = text.split('\n')
        thought = {'observation': '', 'analysis': '', 'plan': '', 'decision': ''}
        
        current_key = None
        for line in lines:
            for key in thought.keys():
                if line.upper().startswith(f'{key}:'):
                    current_key = key
                    thought[current_key] = line.split(':', 1)[1].strip()
                    break
                elif current_key:
                    thought[current_key] += '\n' + line.strip()
        
        return AgentThought(**thought)


class CoordinatorAgent(BaseAgent):
    """Агент-координатор - управление работой других агентов"""

    name = 'coordinator'
    description = 'Координация работы агентов'

    def __init__(self, chat: Chat, workspace: Workspace, task: str = '', db_session = None):
        super().__init__(chat, workspace, task, db_session)
        self.agents: Dict[str, BaseAgent] = {}
        self.current_agent: Optional[str] = None

    def register_agent(self, agent: BaseAgent):
        """Регистрация агента"""
        self.agents[agent.name] = agent
        logger.info(f'[coordinator] Зарегистрирован агент: {agent.name}')

    async def think(self, task: str) -> AgentThought:
        """Анализ задачи и выбор нужных агентов через JSON Schema"""

        
        schema = {
            "type": "object",
            "properties": {
                "agents": {
                    "type": "array",
                    "items": {"type": "string"}
                },
                "reason": {"type": "string"},
                "comment": {"type": "string", "description": "Комментарий на русском языке"}
            },
            "required": ["agents", "reason", "comment"]
        }

        
        from lua_mcp_server.tools import get_mcp_tools
        mcp = get_mcp_tools(self.workspace.path)
        files_result = mcp.list_files()
        existing_files = []
        if files_result.get('success'):
            existing_files = [f for f in files_result.get('files', []) if f.endswith('.lua')]

        files_context = f"Existing files: {', '.join(existing_files)}" if existing_files else "No existing files"

        
        from generator.models import Message
        from asgiref.sync import sync_to_async

        
        previous_requests = await sync_to_async(
            lambda: list(Message.objects.filter(
                chat=self.chat,
                role='user'
            ).order_by('-created_at')[:5])
        )()

        
        if previous_requests:
            previous_requests.reverse()

        history_context = ""
        if previous_requests:
            history_parts = []
            for msg in previous_requests:
                
                content = msg.content[:200] + '...' if len(msg.content) > 200 else msg.content
                history_parts.append(f"- {content}")
            history_context = "\n\nHISTORY OF REQUESTS:\n" + "\n".join(history_parts)

        prompt = f"""Analyze the task and select agents.

Task: {task}
Old Tasks: {history_context}
Files Information: {files_context}

AGENTS:
- clarifier: asks clarifying questions when task is unclear or missing details
- builder: creates ONLY NEW files
- editor: modifies ONLY EXISTING files
- tester: validates EXISTING code, checks if this code is correct

RULES:
- If task is vague, short, or lacks details needed for implementation then ONLY clarifier.
-else:
-- If "создай", "create", "new file", "создай еще один", "add new", "в новом файле", "в другом файле" or same then builder.
-- If "добавь в файл", "измени файл", "modify", "add to","туда же", "там же", "в тот же файл" or same then editor.
-- If "проверь", "протестируй", "запусти", "валидируй", "test", "check", "validate" or same then tester.

Return JSON (for example): {{"agents": ["builder"], "reason": "...", "comment": "Пользователь просит создать новый файл с кодом"}}"""

        logger.info(f'Coordinator prompt: {prompt[:500]}...')
        
        
        selected_agents = ['builder']
        reason = ''
        comment = ''
        
        try:
            result = await sync_to_async(self.llm.generate_json)(
                prompt,
                schema=schema,
                max_tokens=128,
                temperature=0.01,
            )

            logger.info(f'Coordinator JSON result: {result}')
            
            selected_agents = result.get('agents', ['builder'])
            reason = result.get('reason', '')
            comment = result.get('comment', '')  


            valid_agents = ['clarifier', 'builder', 'editor', 'tester']
            selected_agents = [a for a in selected_agents if a in valid_agents]


            if 'clarifier' in selected_agents:
                selected_agents = ['clarifier']
                reason = 'Clarifier is exclusive - only clarifying questions'


            editor_words = ['добавь', 'измени', 'удали', 'в файл', 'в существующий']
            if any(word in task.lower() for word in editor_words):
                if 'editor' not in selected_agents and 'clarifier' not in selected_agents:
                    selected_agents.insert(0, 'editor')
                    reason = 'Modifying existing file requested'


            tester_words = ['проверь', 'валидируй', 'test', 'check', 'validate', 'правильно', 'ошибок']
            if any(word in task.lower() for word in tester_words):
                if 'tester' not in selected_agents and 'clarifier' not in selected_agents:
                    selected_agents.insert(0, 'tester')
                    reason = 'Validation requested'


            builder_words = ['создай', 'create', 'new file', 'еще один', 'еще файл']
            if any(word in task.lower() for word in builder_words):
                if 'builder' not in selected_agents and 'clarifier' not in selected_agents:
                    selected_agents.insert(0, 'builder')
                    reason = 'Create new file requested'

            if not selected_agents:
                selected_agents = ['builder']

        except Exception as e:
            logger.warning(f'Не удалось распарсить JSON от координатора: {e}')
            selected_agents = ['builder']
            reason = 'Parse error, using builder'
            comment = ''

        return AgentThought(
            observation=f'Задача: {task[:100]}',
            analysis=f'Выбраны агенты: {", ".join(selected_agents)}. {comment or reason}',
            plan=f'Запуск агентов: {", ".join(selected_agents)}',
            decision=','.join(selected_agents),
        )

    async def act(self, thought: AgentThought) -> str:
        """Запуск выбранных агентов"""
        agent_names = [a.strip() for a in thought.decision.split(',')]
        results = []
        
        for agent_name in agent_names:
            if agent_name not in self.agents:
                results.append(f'⚠️ Агент {agent_name} не найден')
                continue
            
            agent = self.agents[agent_name]
            result = await agent.run(thought.observation)
            results.append(f'{agent_name}: {result[:100]}')
        
        return '\n'.join(results)

    async def communicate(self, result: str) -> List[AgentMessage]:
        
        return []

    async def run_workflow(self, task: str) -> str:
        """Поэтапный запуск с отменой при первой ошибке"""
        await self.log_action(AgentStatus.THINKING, f'Анализ задачи: {task[:50]}')

        
        thought = await self.think(task)
        
        await self.log_action(
            AgentStatus.ACTING,
            f'Выбраны агенты: {thought.analysis}',
            thought=thought.plan
        )

        
        agent_names = [a.strip() for a in thought.decision.split(',')]

        for agent_name in agent_names:
            
            if self.is_cancelled():
                await self.log_action(AgentStatus.CANCELLED, f'Отменено на агенте {agent_name}')
                return ''

            if agent_name not in self.agents:
                logger.warning(f'Агент {agent_name} не найден')
                continue
            
            agent = self.agents[agent_name]
            await self.log_action(
                AgentStatus.ACTING,
                f'Запуск агента: {agent_name}',
                thought=f'Ожидание результата от {agent_name}'
            )
            
            result = await agent.run(task)
            
            logger.info(f'Агент {agent_name} завершил: {result[:100]}')

            
            if agent.is_cancelled():
                await self.log_action(AgentStatus.CANCELLED, f'Агент {agent_name} отменен')
                return ''

            # ЛЮБАЯ ОШИБКА - отменяем workflow
            if '⚠️' in result or 'не удалось' in result.lower() or 'Ошибка' in result or '✗' in result:
                await self.log_action(
                    AgentStatus.ERROR,
                    f'Агент {agent_name} не справился: {result[:150]}'
                )
                return f'Workflow прерван: {agent_name} не справился. {result}'

        await self.log_action(AgentStatus.COMPLETED, 'Workflow завершен')
        return 'Workflow завершен успешно'


class ClarifierAgent(BaseAgent):
    """Агент-анкетатор - задаёт уточняющие вопросы когда задача неясна"""

    name = 'clarifier'
    description = 'Задаёт уточняющие вопросы пользователю'

    async def think(self, task: str) -> AgentThought:
        """Анализ задачи и формирование уточняющих вопросов"""

        history_context = await self._get_history_context()
        files_context = await self._get_files_context()

        from generator.models import SystemPrompt
        system_prompt = await sync_to_async(SystemPrompt.get_active)()
        system_text = system_prompt.content if system_prompt else "You are a helpful assistant that asks clarifying questions."

        prompt = f"""You are a Clarifier Agent. Your job is to ask specific clarifying questions when a task is vague.
System instructions: {system_text}

Task: {task}

Old Tasks: {history_context}

Files Information: {files_context}

Analyze what is MISSING from the task to make it actionable:
- What is the specific goal?
- What should the code do?
- What are the inputs/outputs?
- What format should the result take?
- Any specific requirements or constraints?

Return JSON with 2-3 specific clarifying questions:
{{
    "questions": [
        "Уточните конкретную цель - что должен делать код?",
        "Какие ожидаются входные и выходные данные?",
        "Есть ли особые требования или ограничения?"
    ],
    "summary": "Краткое резюме - почему задача требует уточнения"
}}"""

        logger.info(f'Clarifier think prompt: {prompt[:500]}...')

        schema = {
            "type": "object",
            "properties": {
                "questions": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 1,
                    "maxItems": 3
                },
                "summary": {"type": "string", "description": "Краткое резюме - почему задача требует уточнения"}
            },
            "required": ["questions", "summary"]
        }

        try:
            result = await sync_to_async(self.llm.generate_json)(
                prompt,
                schema=schema,
                max_tokens=256,
                temperature=0.3,
            )

            logger.info(f'Clarifier JSON result: {result}')

            questions = result.get('questions', [])
            summary = result.get('summary', '')

            decision = f"ВОПРОСЫ ДЛЯ УТОЧНЕНИЯ:\n{summary}\n\n" + "\n".join(f"{i+1}. {q}" for i, q in enumerate(questions))

            return AgentThought(
                observation=f'Задача требует уточнения: {task[:100]}',
                analysis=summary,
                plan='Задать уточняющие вопросы пользователю',
                decision=decision,
            )

        except Exception as e:
            logger.warning(f'Не удалось распарсить JSON от Clarifier: {e}')
            return AgentThought(
                observation=f'Задача неясна: {task[:100]}',
                analysis='Невозможно сформировать уточняющие вопросы',
                plan='Запросить переформулировку',
                decision=f'Задача требует уточнения. Пожалуйста, переформулируйте запрос более конкретно.\nОшибка: {e}',
            )

    async def act(self, thought: AgentThought) -> str:
        """Возврат уточняющих вопросов как результат"""

        await self.log_action(
            AgentStatus.COMMUNICATING,
            'Формирование уточняющих вопросов',
            thought=thought.observation,
            result=thought.decision,
        )

        return thought.decision

    async def communicate(self, result: str) -> List[AgentMessage]:

        return [
            AgentMessage(
                sender=self.name,
                recipient='coordinator',
                content=f'Уточняющие вопросы: {result}',
                metadata={'requires_user_input': True},
            )
        ]
