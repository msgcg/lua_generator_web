

import os
import uuid
from django.db import models
from django.utils import timezone


class Chat(models.Model):
    """Модель чата - сессия общения с моделью"""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255, default='Новый чат')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    
    model_temperature = models.FloatField(default=0.3, help_text='Температура генерации (0.0-0.3)')
    model_max_tokens = models.IntegerField(default=2048, help_text='Максимальное количество токенов')
    model_top_p = models.FloatField(default=0.9, help_text='Top-p sampling')
    model_name = models.CharField(max_length=100, default='gemma', help_text='Имя модели (gemma, auto, phi, deepseek, qwen)')
    
    
    active_session_id = models.UUIDField(null=True, blank=True, help_text='ID активной сессии агентов')

    class Meta:
        ordering = ['-updated_at']
        verbose_name = 'Чат'
        verbose_name_plural = 'Чаты'

    def __str__(self):
        return self.name
    
    def delete(self, *args, **kwargs):
        
        for message in self.messages.all():
            for attachment in message.attachments.all():
                if attachment.file:
                    if os.path.isfile(attachment.file.path):
                        os.remove(attachment.file.path)
        super().delete(*args, **kwargs)


class Message(models.Model):
    """Модель сообщения в чате"""
    
    ROLE_CHOICES = [
        ('user', 'Пользователь'),
        ('assistant', 'Ассистент'),
        ('system', 'Система'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    chat = models.ForeignKey(Chat, on_delete=models.CASCADE, related_name='messages')
    role = models.CharField(max_length=10, choices=ROLE_CHOICES)
    content = models.TextField()
    lua_code = models.TextField(blank=True, default='')  
    created_at = models.DateTimeField(auto_now_add=True)
    is_validated = models.BooleanField(default=False)  
    validation_result = models.TextField(blank=True, default='')  
    
    class Meta:
        ordering = ['created_at']
        verbose_name = 'Сообщение'
        verbose_name_plural = 'Сообщения'
    
    def __str__(self):
        return f'{self.role}: {self.content[:50]}...'


class FileAttachment(models.Model):
    """Модель вложения файлов"""
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name='attachments')
    file = models.FileField(upload_to='attachments/%Y/%m/%d/')
    original_name = models.CharField(max_length=255)
    file_type = models.CharField(max_length=50, blank=True, default='')
    uploaded_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        verbose_name = 'Вложение'
        verbose_name_plural = 'Вложения'
    
    def __str__(self):
        return self.original_name
    
    def save(self, *args, **kwargs):
        
        if self.file:
            ext = os.path.splitext(self.file.name)[1].lower()
            file_types = {
                '.lua': 'lua',
                '.py': 'python',
                '.txt': 'text',
                '.json': 'json',
                '.md': 'markdown',
                '.xml': 'xml',
                '.yaml': 'yaml',
                '.yml': 'yaml',
            }
            self.file_type = file_types.get(ext, 'other')
        super().save(*args, **kwargs)


class SandboxResult(models.Model):
    """Результат выполнения кода в песочнице"""
    
    STATUS_CHOICES = [
        ('success', 'Успех'),
        ('error', 'Ошибка'),
        ('timeout', 'Таймаут'),
    ]
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name='sandbox_results')
    status = models.CharField(max_length=10, choices=STATUS_CHOICES)
    output = models.TextField(blank=True, default='')
    error = models.TextField(blank=True, default='')
    execution_time = models.FloatField(default=0.0)  
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Результат песочницы'
        verbose_name_plural = 'Результаты песочницы'
    
    def __str__(self):
        return f'{self.status} - {self.execution_time}s'


class SystemPrompt(models.Model):
    """Системный промпт для всех диалогов"""
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    content = models.TextField(
        default='Ты опытный разработчик Lua. Твоя задача - писать чистый, эффективный и хорошо документированный Lua-код.',
        help_text='Системный промпт для всех диалогов'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True)
    
    class Meta:
        ordering = ['-updated_at']
        verbose_name = 'Системный промпт'
        verbose_name_plural = 'Системные промпты'
    
    def __str__(self):
        return f'Системный промпт ({self.created_at.strftime("%d.%m.%Y")})'
    
    def save(self, *args, **kwargs):
        
        if self.is_active:
            SystemPrompt.objects.exclude(id=self.id).update(is_active=False)
        super().save(*args, **kwargs)
    
    @classmethod
    def get_active(cls):
        """Получить активный системный промпт"""
        return cls.objects.filter(is_active=True).first() or cls.objects.first()


class Workspace(models.Model):
    """Рабочая область проекта для чата"""
    
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    chat = models.OneToOneField(Chat, on_delete=models.CASCADE, related_name='workspace')
    path = models.CharField(max_length=500, help_text='Путь к рабочей области')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Рабочая область'
        verbose_name_plural = 'Рабочие области'
    
    def __str__(self):
        return f'Workspace для {self.chat.name}'


class AgentSession(models.Model):
    """Сессия работы агентов"""

    STATUS_CHOICES = [
        ('running', 'Запущена'),
        ('clarifying', 'Уточнение'),
        ('completed', 'Завершена'),
        ('error', 'Ошибка'),
        ('cancelled', 'Отменена'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    chat = models.ForeignKey(Chat, on_delete=models.CASCADE, related_name='agent_sessions')
    task = models.TextField(help_text='Задача для агентов')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='running')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Сессия агентов'
        verbose_name_plural = 'Сессии агентов'

    def __str__(self):
        return f'Сессия {str(self.id)[:8]} - {self.task[:50]}'


class AgentLog(models.Model):
    """Лог действий агентов"""

    AGENT_CHOICES = [
        ('builder', 'Builder'),
        ('editor', 'Editor'),
        ('tester', 'Tester'),
        ('coordinator', 'Coordinator'),
    ]

    STATUS_CHOICES = [
        ('thinking', 'Размышление'),
        ('acting', 'Действие'),
        ('communicating', 'Коммуникация'),
        ('completed', 'Завершено'),
        ('error', 'Ошибка'),
        ('cancelled', 'Отменено'),
    ]

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    chat = models.ForeignKey(Chat, on_delete=models.CASCADE, related_name='agent_logs')
    session = models.ForeignKey('AgentSession', on_delete=models.CASCADE, related_name='logs', null=True, blank=True)
    agent = models.CharField(max_length=20, choices=AGENT_CHOICES)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES)
    action = models.CharField(max_length=100, help_text='Что делал агент')
    thought = models.TextField(blank=True, default='', help_text='Процесс размышления')
    result = models.TextField(blank=True, default='', help_text='Результат действия')
    diff = models.TextField(blank=True, default='', help_text='Diff изменений')
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Лог агента'
        verbose_name_plural = 'Логи агентов'
    
    def __str__(self):
        return f'{self.get_agent_display()} - {self.get_status_display()} ({self.created_at.strftime("%H:%M")})'
