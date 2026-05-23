"""
Admin конфигурация для приложения generator
"""

from django.contrib import admin
from .models import Chat, Message, FileAttachment, SandboxResult


@admin.register(Chat)
class ChatAdmin(admin.ModelAdmin):
    list_display = ('name', 'created_at', 'updated_at')
    list_filter = ('created_at', 'updated_at')
    search_fields = ('name',)
    ordering = ('-updated_at',)


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ('role', 'chat', 'created_at', 'is_validated')
    list_filter = ('role', 'is_validated', 'created_at')
    search_fields = ('content', 'lua_code')
    ordering = ('-created_at',)
    raw_id_fields = ('chat',)


@admin.register(FileAttachment)
class FileAttachmentAdmin(admin.ModelAdmin):
    list_display = ('original_name', 'file_type', 'uploaded_at')
    list_filter = ('file_type', 'uploaded_at')
    search_fields = ('original_name',)
    ordering = ('-uploaded_at',)
    raw_id_fields = ('message',)


@admin.register(SandboxResult)
class SandboxResultAdmin(admin.ModelAdmin):
    list_display = ('status', 'execution_time', 'created_at')
    list_filter = ('status', 'created_at')
    search_fields = ('output', 'error')
    ordering = ('-created_at',)
    raw_id_fields = ('message',)
