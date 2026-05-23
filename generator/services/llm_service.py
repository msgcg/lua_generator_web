"""
Модуль для работы с локальной LLM через llama-cpp-python
Поддержка выбора модели: Phi, DeepSeek, Qwen
Поддержка JSON Schema для гарантированного формата ответа
"""

import os
import re
import json
import logging
from pathlib import Path
from typing import Optional, List, Dict, Any
from django.conf import settings

logger = logging.getLogger(__name__)


class LLMService:
    """Сервис для работы с локальной языковой моделью"""
    
    
    MODEL_FILES = {
        'gemma': 'gemma-4-E2B-it-Q4_K_M.gguf',
        'phi': 'phi-3.5-mini-instruct-q4.gguf',
        'deepseek': 'deepseek-coder-6.7b-instruct.Q4_K_M.gguf',
        'qwen': 'Qwen2.5-Coder-3B-Instruct-Q4_K_M.gguf',
    }
    
    def __init__(self, model_name: str = 'auto', model_path: Optional[str] = None):
        self.model_name = model_name
        self.model_path = model_path or self._find_model_path(model_name)
        self._model = None
    
    def _find_model_path(self, model_name: str) -> str:
        """Поиск модели в папке models/"""
        base_dir = settings.BASE_DIR
        models_dir = base_dir / "models"
        
        if models_dir.exists():
            # Если конкретная модель указана
            if model_name != 'auto' and model_name in self.MODEL_FILES:
                model_file = self.MODEL_FILES[model_name]
                model_path = models_dir / model_file
                if model_path.exists():
                    logger.info(f'Используется модель: {model_name} ({model_file})')
                    return str(model_path)
                else:
                    logger.warning(f'Модель {model_name} не найдена, используем любую доступную')
            
            
            gguf_files = list(models_dir.glob("*.gguf"))
            if gguf_files:
                # Приоритет: Gemma, затем Phi-3.5, затем Qwen, затем DeepSeek, затем любой другой
                for pattern in ['gemma*', 'phi-3*', 'qwen*', 'deepseek*', '*']:
                    for f in gguf_files:
                        if f.name.lower().startswith(pattern):
                            logger.info(f'Используется модель: {f.name}')
                            return str(f)
                return str(gguf_files[0])
        
        raise FileNotFoundError(
            "Модель не найдена. Поместите .gguf файл в папку models/"
        )
    
    @property
    def model(self):
        """Ленивая загрузка модели"""
        if self._model is None:
            from llama_cpp import Llama
            
            n_gpu_layers = settings.LLM_N_GPU_LAYERS
            
            self._model = Llama(
                model_path=self.model_path,
                n_ctx=settings.LLM_N_CTX,
                n_gpu_layers=n_gpu_layers,
                n_threads=None,
                verbose=False,
            )
            logger.info(f'Модель загружена: {self.model_path}')
        return self._model
    
    def generate(
        self,
        prompt: str,
        max_tokens: int = None,
        temperature: float = None,
        top_p: float = None,
        stop_tokens: Optional[List[str]] = None,
        json_schema: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Генерация ответа модели с опциональной JSON Schema"""
        if max_tokens is None:
            max_tokens = settings.LLM_MAX_TOKENS
        if temperature is None:
            temperature = settings.LLM_TEMPERATURE
        if top_p is None:
            top_p = settings.LLM_TOP_P
        if stop_tokens is None:
            stop_tokens = []
        
        # Параметры для JSON Schema генерации
        extra_kwargs = {}
        if json_schema:
            extra_kwargs['response_format'] = {
                'type': 'json_object',
                'schema': json_schema,
            }

        
        messages = [
            {"role": "system", "content": "You are a helpful assistant that outputs in JSON."},
            {"role": "user", "content": prompt}
        ]

        output = self.model.create_chat_completion(
            messages=messages,
            max_tokens=max_tokens,
            temperature=temperature,
            top_p=top_p,
            stop=stop_tokens,
            **extra_kwargs
        )
        
        return output["choices"][0]["message"]["content"]
    
    def generate_json(
        self,
        prompt: str,
        schema: Dict[str, Any],
        max_tokens: int = None,
        temperature: float = 0.1,
    ) -> Dict[str, Any]:
        """Генерация JSON ответа по схеме"""
        response = self.generate(
            prompt,
            max_tokens=max_tokens,
            temperature=temperature,
            json_schema=schema,
        )
        
        # Парсим JSON
        try:
            
            response = response.strip()
            if response.startswith('```json'):
                response = response[7:]
            if response.endswith('```'):
                response = response[:-3]
            response = response.strip()
            
            return json.loads(response)
        except json.JSONDecodeError as e:
            logger.error(f'Не удалось распарсить JSON: {e}\nОтвет модели: {response[:500]}')
            raise ValueError(f'Модель вернула невалидный JSON: {e}')
    
    def _format_phi3_prompt(self, messages: List[Dict[str, str]]) -> str:
        """Форматирование промпта для Phi-3"""
        formatted = ""
        for msg in messages:
            role = msg["role"]
            content = msg["content"]
            if role == "system":
                formatted += f"<|system|>\n{content}<|end|>\n"
            elif role == "user":
                formatted += f"<|user|>\n{content}<|end|>\n"
            elif role == "assistant":
                formatted += f"<|assistant|>\n{content}<|end|>\n"
        formatted += "<|assistant|>\n"
        return formatted
    
    def generate_lua(
        self,
        user_prompt: str,
        previous_code: str = "",
        chat_history: Optional[List[dict]] = None,
        temperature: float = None,
        max_tokens: int = None,
        top_p: float = None,
        system_prompt: str = None,
    ) -> str:
        """Генерация Lua-кода с настройками"""
        if system_prompt is None:
            system_prompt = "Ты опытный разработчик Lua. Пиши чистый, эффективный Lua-код с комментариями на русском."
        
        messages = [
            {"role": "system", "content": system_prompt},
        ]
        
        if chat_history:
            messages.extend(chat_history[-20:])
        
        if previous_code:
            messages.append({
                "role": "user",
                "content": f"Предыдущий код: {previous_code}. Обнови: {user_prompt}"
            })
        else:
            messages.append({"role": "user", "content": user_prompt})
        
        
        final_temp = temperature or settings.LLM_TEMPERATURE
        final_tokens = max_tokens or settings.LLM_MAX_TOKENS
        final_top_p = top_p or settings.LLM_TOP_P
        
        logger.debug(f'LLM параметры: temp={final_temp}, max_tokens={final_tokens}, top_p={final_top_p}')
        
        
        output = self.model.create_chat_completion(
            messages=messages,
            max_tokens=final_tokens,
            temperature=final_temp,
            top_p=final_top_p,
        )
        
        response = output["choices"][0]["message"]["content"]
        
        
        code = self._extract_code(response)
        return code
    
    def _extract_code(self, text: str) -> str:
        """Извлечение кода из markdown блоков"""
        
        pattern = r"```(?:lua)?\n?(.*?)\n?```"
        matches = re.findall(pattern, text, re.DOTALL)
        
        if matches:
            return matches[-1].strip()
        
        
        return text.strip()
    
    def validate_with_llm(self, code: str) -> Dict[str, any]:
        """Валидация кода через модель"""
        messages = [
            {"role": "system", "content": "Ты валидатор Lua-кода. Проверяй синтаксис и лучшие практики. Если находишь ошибки, предоставь исправленный код в блоке ```lua ... ```."},
            {"role": "user", "content": f"Проверь код на ошибки. Если есть проблемы, покажи исправленную версию в блоке ```lua ... ```:\n```lua\n{code}\n```"},
        ]
        
        output = self.model.create_chat_completion(
            messages=messages,
            max_tokens=1024,
            temperature=0.2,
        )
        
        response = output["choices"][0]["message"]["content"]
        
        
        has_code_fix = "```lua" in response
        
        
        is_valid = "ошибка" not in response.lower() or has_code_fix
        
        return {
            "is_valid": is_valid,
            "message": response,
        }
