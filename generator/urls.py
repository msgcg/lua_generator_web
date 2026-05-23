"""
URL конфигурация приложения generator
"""

from django.urls import path
from . import views
from . import views_filemanager
from . import views_ide

app_name = 'generator'

urlpatterns = [
    # Страницы
    path('', views.index, name='index'),
    path('chat/<str:chat_id>/', views.chat_view, name='chat'),
    path('ide/<str:chat_id>/', views_ide.ide_view, name='ide'),

    # Чаты
    path('api/chats/create/', views.create_chat, name='create_chat'),
    path('api/chats/<str:chat_id>/delete/', views.delete_chat, name='delete_chat'),
    path('api/chats/<str:chat_id>/rename/', views.rename_chat, name='rename_chat'),
    path('api/chats/<str:chat_id>/settings/', views.chat_settings, name='chat_settings'),
    path('api/system-prompt/', views.system_prompt, name='system_prompt'),

    # Сообщения
    path('api/chats/<str:chat_id>/message/', views.send_message, name='send_message'),
    path('api/chats/<str:chat_id>/edit/<str:message_id>/', views.edit_code, name='edit_code'),
    path('api/chats/<str:chat_id>/messages/<str:message_id>/', views.edit_message, name='edit_message'),
    path('api/chats/<str:chat_id>/messages/<str:message_id>/delete/', views.delete_message, name='delete_message'),

    # Валидация
    path('api/chats/<str:chat_id>/validate/', views.validate_code, name='validate_code'),
    path('api/chats/<str:chat_id>/validate/<str:message_id>/', views.validate_code, name='validate_code_message'),
    path('api/chats/<str:chat_id>/validate-llm/', views.validate_with_llm, name='validate_with_llm'),
    path('api/chats/<str:chat_id>/validate-llm/<str:message_id>/', views.validate_with_llm, name='validate_with_llm_message'),

    # Агенты
    path('api/chats/<str:chat_id>/agents/start/', views.start_agents, name='start_agents'),
    path('api/chats/<str:chat_id>/agents/logs/', views.agent_logs, name='agent_logs'),

    # Generate API
    path('api/generate/', views.generate_lua, name='generate_lua'),

    # Песочница
    path('api/chats/<str:chat_id>/sandbox/', views.run_in_sandbox, name='run_in_sandbox'),
    path('api/chats/<str:chat_id>/sandbox/<str:message_id>/', views.run_in_sandbox, name='run_in_sandbox_message'),

    # Файлы
    path('api/chats/<str:chat_id>/validate-files/', views.validate_files, name='validate_files'),
    path('api/chats/<str:chat_id>/upload/', views.upload_file, name='upload_file'),

    # Файловый менеджер
    path('api/filemanager/drives/', views_filemanager.list_drives, name='list_drives'),
    path('api/filemanager/list/', views_filemanager.list_directory, name='list_directory'),
    path('api/chats/<str:chat_id>/workspace/create/', views_filemanager.create_workspace, name='create_workspace'),
    path('api/chats/<str:chat_id>/workspace/info/', views_filemanager.get_workspace_info, name='get_workspace_info'),

    # IDE Editor
    path('api/ide/<str:chat_id>/files/', views_ide.list_files_tree, name='list_files_tree'),
    path('api/ide/<str:chat_id>/file/', views_ide.read_file, name='read_file'),
    path('api/ide/<str:chat_id>/file/meta/', views_ide.get_file_meta, name='get_file_meta'),
    path('api/ide/<str:chat_id>/file/save/', views_ide.save_file, name='save_file'),
    path('api/ide/<str:chat_id>/file/create/', views_ide.create_file, name='create_file'),
    path('api/ide/<str:chat_id>/file/delete/', views_ide.delete_file, name='delete_file'),
    path('api/ide/<str:chat_id>/file/rename/', views_ide.rename_file, name='rename_file'),
    path('api/ide/<str:chat_id>/validate/', views_ide.validate_lua_file, name='validate_lua_file'),
    path('api/ide/<str:chat_id>/run/', views_ide.run_lua_file, name='run_lua_file'),
    path('api/ide/<str:chat_id>/search/', views_ide.search_files, name='search_files'),
]
