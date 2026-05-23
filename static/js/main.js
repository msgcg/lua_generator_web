/**
 * Lua Generator - Основной JavaScript
 */

// Получение CSRF токена (если не загружен из base.html)
function getCookie(name) {
    let cookieValue = null;
    if (document.cookie && document.cookie !== '') {
        const cookies = document.cookie.split(';');
        for (let i = 0; i < cookies.length; i++) {
            const cookie = cookies[i].trim();
            if (cookie.substring(0, name.length + 1) === (name + '=')) {
                cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                break;
            }
        }
    }
    return cookieValue;
}

// Инициализация токена
window.csrftoken = window.csrftoken || getCookie('csrftoken');
console.log('main.js loaded, csrftoken:', window.csrftoken ? 'YES (' + window.csrftoken.length + ')' : 'NO');

// Текущий ID чата
let currentChatId = null;
let selectedFiles = [];

// AbortController для отмены запросов
let currentAbortController = null;

// Агенты
let agentsActive = false;
let logsInterval = null;

// Хранилище сессий
let sessions = {};  // session_id -> { id, task, logs: [], status, testResult }
let currentSessionId = null;

// Инициализация при загрузке
document.addEventListener('DOMContentLoaded', function () {
    const chatContainer = document.querySelector('.chat-container');
    if (chatContainer) {
        currentChatId = chatContainer.dataset.chatId;
        console.log('Chat initialized:', currentChatId);

        // Загружаем настройки чата
        loadChatSettings();
        loadSystemPrompt();

        // Загружаем путь workspace
        loadWorkspacePath();

        // Загружаем завершенные сессии (виджеты с логами)
        loadFinishedSessions();

        // Проверяем workspace для кнопки IDE
        checkWorkspaceForIDE();
    }

});

// === Управление чатами ===

function createNewChat() {
    const token = window.getCsrfToken ? window.getCsrfToken() : window.csrftoken;

    console.log('createNewChat called, csrftoken:', token ? 'exists (' + token.length + ')' : 'MISSING');

    if (!token) {
        showNotification('Ошибка', 'CSRF токен не загружен. Перезагрузите страницу (F5).', 'error');
        return;
    }

    fetch('/api/chats/create/', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/x-www-form-urlencoded',
            'X-CSRFToken': token,
        },
        body: '',
    })
        .then(response => {
            console.log('Response status:', response.status);
            if (response.status === 403) {
                console.error('CSRF Forbidden - token mismatch');
                showNotification('Ошибка CSRF.', ' Попробуйте обновить страницу (F5).', 'error');
                return null;
            }
            return response.json();
        })
        .then(data => {
            if (data && data.success) {
                console.log('Chat created:', data.chat_id, 'workspace:', data.workspace_path);
                window.location.href = '/chat/' + data.chat_id + '/';
            }
        })
        .catch(error => {
            console.error('Ошибка создания чата:', error);
            showNotification('Ошибка', `Ошибка создания чата: ${error}`, 'error');
        });
}

function deleteChat(chatId) {
    // Получаем информацию о workspace
    fetch(`/api/chats/${chatId}/workspace/info/`)
        .then(r => r.json())
        .then(workspaceData => {
            console.log('[deleteChat] workspaceData:', workspaceData);
            const workspaceExists = workspaceData.success && workspaceData.exists;
            const workspacePath = workspaceData.path || '';

            console.log('[deleteChat] workspaceExists:', workspaceExists, 'workspacePath:', workspacePath);

            // Показываем только конец пути (последние 30 символов)
            const shortPath = workspacePath.length > 30
                ? '…' + workspacePath.slice(-30)
                : workspacePath;


            const dialog = document.createElement('div');
            dialog.style.cssText = `
                position: fixed;
                top: 0; left: 0; right: 0; bottom: 0;
                background: rgba(0,0,0,0.7);
                display: flex;
                align-items: center;
                justify-content: center;
                z-index: 10000;
            `;

            // Блок с информацией о workspace и чекбоксом
            const workspaceBlock = workspaceExists ? `
                <div style="
                    background: var(--bg-tertiary);
                    padding: 12px;
                    border-radius: 6px;
                    margin-bottom: 16px;
                    border-left: 3px solid var(--accent-warning);
                ">
                    <p style="margin: 0 0 8px 0; color: var(--text-primary); font-weight: 500;">
                        🗀 Рабочая область
                    </p>
                    <p style="margin: 0; color: var(--text-secondary); font-size: 0.9rem;">
                        <code style="color: var(--accent-primary); display: block; margin-top: 4px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;" title="${workspacePath}">${shortPath}</code><br>
                        <strong>По умолчанию НЕ удаляется.</strong><br>
                        Отметьте галочку ниже чтобы удалить её вместе с чатом.
                    </p>
                </div>
                <label style="display: flex; align-items: flex-start; gap: 8px; cursor: pointer; margin-bottom: 20px;">
                    <input type="checkbox" id="deleteWorkspaceCheckbox" style="margin-top: 4px;">
                    <span style="color: var(--text-primary); font-size: 0.9rem;">
                        Удалить рабочую область с файлами (безвозвратно)
                    </span>
                </label>
            ` : `
                <div style="
                    background: var(--bg-tertiary);
                    padding: 12px;
                    border-radius: 6px;
                    margin-bottom: 16px;
                    border-left: 3px solid var(--accent-error);
                ">
                    <p style="margin: 0; color: var(--text-secondary); font-size: 0.9rem;">
                        ⚠️ <strong>Рабочая область не создана</strong><br>
                        Чат не содержит файлов. Удаление затронет только сообщения чата.
                    </p>
                </div>
            `;

            dialog.innerHTML = `
                <div style="
                    background: var(--bg-secondary);
                    padding: 24px;
                    border-radius: 12px;
                    max-width: 500px;
                    border: 1px solid var(--border-color);
                ">
                    <h3 style="margin: 0 0 16px 0; color: var(--text-primary);">⚠️ Удаление чата</h3>
                    <p style="color: var(--text-secondary); margin-bottom: 16px;">
                        Вы уверены, что хотите удалить чат?
                    </p>
                    ${workspaceBlock}
                    <div style="display: flex; gap: 12px; justify-content: flex-end;">
                        <button onclick="this.closest('div[style*=fixed]').remove()" style="
                            padding: 10px 20px;
                            background: var(--bg-tertiary);
                            color: var(--text-primary);
                            border: 1px solid var(--border-color);
                            border-radius: 6px;
                            cursor: pointer;
                        ">Отмена</button>
                        <button id="confirmDeleteBtn" style="
                            padding: 10px 20px;
                            background: var(--accent-error);
                            color: white;
                            border: none;
                            border-radius: 6px;
                            cursor: pointer;
                        ">Удалить чат</button>
                    </div>
                </div>
            `;

            document.body.appendChild(dialog);


            document.getElementById('confirmDeleteBtn').onclick = async () => {
                // Проверяем наличие чекбокса (может отсутствовать если workspace не создан)
                const checkbox = document.getElementById('deleteWorkspaceCheckbox');
                const deleteWorkspace = checkbox ? checkbox.checked : false;

                const token = window.getCsrfToken ? window.getCsrfToken() : window.csrftoken;

                try {
                    const response = await fetch('/api/chats/' + chatId + '/delete/', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/x-www-form-urlencoded',
                            'X-CSRFToken': token,
                        },
                        body: 'delete_workspace=' + deleteWorkspace,
                    });

                    const data = await response.json();

                    if (data.success) {
                        if (deleteWorkspace && data.workspace_exists) {
                            showNotification('Чат и рабочая область удалены', '', 'success');
                        } else if (data.workspace_exists) {
                            showNotification('Чат удален', 'Рабочая область сохранена в: ' + data.workspace_path, 'info');
                        } else {
                            showNotification('Чат удален', '', 'success');
                        }
                        window.location.href = '/';
                    } else {
                        showNotification('Ошибка', data.error || 'Неизвестная ошибка', 'error');
                    }
                } catch (error) {
                    console.error('Ошибка удаления:', error);
                    showNotification('Ошибка удаления чата', '', 'error');
                }
            };
        })
        .catch(err => {
            console.error('Ошибка получения info о workspace:', err);
            showNotification('Ошибка', 'Не удалось получить информацию о рабочей области', 'error');
        });
}

function deleteCurrentChat() {
    if (!currentChatId) return;


    fetch(`/api/chats/${currentChatId}/workspace/info/`)
        .then(r => r.json())
        .then(workspaceData => {
            const workspaceExists = workspaceData.success && workspaceData.exists;
            const workspacePath = workspaceData.path || '';


            const shortPath = workspacePath.length > 30
                ? '…' + workspacePath.slice(-30)
                : workspacePath;


            const dialog = document.createElement('div');
            dialog.style.cssText = `
                position: fixed;
                top: 0; left: 0; right: 0; bottom: 0;
                background: rgba(0,0,0,0.7);
                display: flex;
                align-items: center;
                justify-content: center;
                z-index: 10000;
            `;


            const workspaceBlock = workspaceExists ? `
                <div style="
                    background: var(--bg-tertiary);
                    padding: 12px;
                    border-radius: 6px;
                    margin-bottom: 16px;
                    border-left: 3px solid var(--accent-warning);
                ">
                    <p style="margin: 0 0 8px 0; color: var(--text-primary); font-weight: 500;">
                        🗀 Рабочая область
                    </p>
                    <p style="margin: 0; color: var(--text-secondary); font-size: 0.9rem;">
                        <code style="color: var(--accent-primary); display: block; margin-top: 4px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;" title="${workspacePath}">${shortPath}</code><br>
                        <strong>По умолчанию НЕ удаляется.</strong><br>
                        Отметьте галочку ниже чтобы удалить её вместе с чатом.
                    </p>
                </div>
                <label style="display: flex; align-items: flex-start; gap: 8px; cursor: pointer; margin-bottom: 20px;">
                    <input type="checkbox" id="deleteWorkspaceCheckbox" style="margin-top: 4px;">
                    <span style="color: var(--text-primary); font-size: 0.9rem;">
                        Удалить рабочую область с файлами (безвозвратно)
                    </span>
                </label>
            ` : `
                <div style="
                    background: var(--bg-tertiary);
                    padding: 12px;
                    border-radius: 6px;
                    margin-bottom: 16px;
                    border-left: 3px solid var(--accent-error);
                ">
                    <p style="margin: 0; color: var(--text-secondary); font-size: 0.9rem;">
                        ⚠️ <strong>Рабочая область не создана</strong><br>
                        Чат не содержит файлов. Удаление затронет только сообщения чата.
                    </p>
                </div>
            `;

            dialog.innerHTML = `
                <div style="
                    background: var(--bg-secondary);
                    padding: 24px;
                    border-radius: 12px;
                    max-width: 500px;
                    border: 1px solid var(--border-color);
                ">
                    <h3 style="margin: 0 0 16px 0; color: var(--text-primary);">⚠️ Удаление чата</h3>
                    <p style="color: var(--text-secondary); margin-bottom: 16px;">
                        Вы уверены, что хотите удалить чат?
                    </p>
                    ${workspaceBlock}
                    <div style="display: flex; gap: 12px; justify-content: flex-end;">
                        <button onclick="this.closest('div[style*=fixed]').remove()" style="
                            padding: 10px 20px;
                            background: var(--bg-tertiary);
                            color: var(--text-primary);
                            border: 1px solid var(--border-color);
                            border-radius: 6px;
                            cursor: pointer;
                        ">Отмена</button>
                        <button id="confirmDeleteBtn" style="
                            padding: 10px 20px;
                            background: var(--accent-error);
                            color: white;
                            border: none;
                            border-radius: 6px;
                            cursor: pointer;
                        ">Удалить чат</button>
                    </div>
                </div>
            `;

            document.body.appendChild(dialog);


            document.getElementById('confirmDeleteBtn').onclick = async () => {
                // Проверяем наличие чекбокса (может отсутствовать если workspace не создан)
                const checkbox = document.getElementById('deleteWorkspaceCheckbox');
                const deleteWorkspace = checkbox ? checkbox.checked : false;

                const token = window.getCsrfToken ? window.getCsrfToken() : window.csrftoken;

                try {
                    const response = await fetch('/api/chats/' + currentChatId + '/delete/', {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/x-www-form-urlencoded',
                            'X-CSRFToken': token,
                        },
                        body: 'delete_workspace=' + deleteWorkspace,
                    });

                    const data = await response.json();

                    if (data.success) {
                        if (deleteWorkspace && data.workspace_exists) {
                            showNotification('Чат и рабочая область удалены', '', 'success');
                        } else if (data.workspace_exists) {
                            showNotification('Чат удален', 'Рабочая область сохранена в: ' + data.workspace_path, 'info');
                        } else {
                            showNotification('Чат удален', '', 'success');
                        }
                        window.location.href = '/';
                    } else {
                        showNotification('Ошибка', data.error || 'Неизвестная ошибка', 'error');
                    }
                } catch (error) {
                    console.error('Ошибка удаления:', error);
                    showNotification('Ошибка удаления чата', '', 'error');
                }
            };
        })
        .catch(err => {
            console.error('Ошибка получения info о workspace:', err);

            showNotification('Ошибка', 'Не удалось получить информацию о рабочей области', 'error');
        });
}

function renameChat() {
    if (!currentChatId) {
        showNotification('Ошибка', 'Чат не инициализирован', 'error');
        return;
    }

    const newName = prompt('Введите новое название чата:');
    if (!newName) return;

    const token = window.getCsrfToken ? window.getCsrfToken() : window.csrftoken;

    fetch('/api/chats/' + currentChatId + '/rename/', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/x-www-form-urlencoded',
            'X-CSRFToken': token,
        },
        body: 'name=' + encodeURIComponent(newName),
    })
        .then(response => response.json())
        .then(data => {
            if (data.success) {
                document.getElementById('chatTitle').textContent = data.name;

                const sidebarLink = document.querySelector(`.chat-list li a[href*="${currentChatId}"]`);
                if (sidebarLink) {
                    sidebarLink.textContent = newName.substring(0, 30) + (newName.length > 30 ? '...' : '');
                }
            }
        })
        .catch(error => console.error('Ошибка переименования:', error));
}

// === Отправка сообщений ===

function sendMessage() {
    console.log('sendMessage called, currentChatId:', currentChatId);


    if (!currentChatId) {
        const chatContainer = document.querySelector('.chat-container');
        if (chatContainer) {
            currentChatId = chatContainer.dataset.chatId;
            console.log('Retrieved currentChatId:', currentChatId);
        }
    }

    if (!currentChatId) {
        showNotification('Ошибка', 'Чат не инициализирован. Перезагрузите страницу.', 'error');
        return;
    }

    const input = document.getElementById('messageInput');
    const content = input.value.trim();
    console.log('Message content:', content);

    if (!content && selectedFiles.length === 0) {
        console.log('Empty message, returning');
        return;
    }

    const btnSend = document.getElementById('btnSend');
    btnSend.disabled = true;

    showLoading(true);

    const formData = new FormData();
    formData.append('content', content);


    if (selectedFiles.length > 5) {
        showNotification('Ошибка', 'Максимум 5 файлов можно загрузить', 'error');
        showLoading(false);
        btnSend.disabled = false;
        return;
    }

    // Добавляем файлы (только распарсенные)
    selectedFiles.forEach((item, index) => {
        if (item.file && item.parsed?.valid) {
            formData.append(`file_${index}`, item.file);
        }
    });

    console.log('Sending message to:', '/api/chats/' + currentChatId + '/message/');
    console.log('Files:', selectedFiles.length);


    currentAbortController = new AbortController();
    const signal = currentAbortController.signal;


    fetch('/api/chats/' + currentChatId + '/message/', {
        method: 'POST',
        headers: {
            'X-CSRFToken': csrftoken,
        },
        body: formData,
        signal: signal,
    })
        .then(response => response.json())
        .then(data => {
            currentAbortController = null;
            if (data.success) {
                // Перезагружаем страницу для отображения новых сообщений
                window.location.reload();
            } else {
                showNotification('Ошибка', data.error || 'Неизвестная ошибка', 'error');
                btnSend.disabled = false;
                showLoading(false);
            }
        })
        .catch(error => {
            currentAbortController = null;
            if (error.name === 'AbortError') {
                console.log('Генерация отменена пользователем');
                showLoading(false);
                btnSend.disabled = false;
            } else {
                console.error('Ошибка отправки:', error);
                showNotification('Ошибка отправки сообщения', '', 'error');
                btnSend.disabled = false;
                showLoading(false);
            }
        });
}

function handleKeyDown(event) {
    if (event.key === 'Enter' && !event.shiftKey) {
        event.preventDefault();
        startAgents();
    }
}

// === Утилиты ===

function copyCode(messageId) {
    const codeElement = document.getElementById('code-' + messageId);
    const code = codeElement.textContent;

    navigator.clipboard.writeText(code).then(() => {
        // Визуальная обратная связь
        const btn = document.querySelector(`button[onclick="copyCode('${messageId}')"]`);
        if (btn) {
            const originalText = btn.textContent;
            btn.textContent = '✓';
            setTimeout(() => {
                btn.textContent = originalText;
            }, 1500);
        }
    }).catch(err => {
        console.error('Ошибка копирования:', err);
        showNotification('Ошибка', 'Не удалось скопировать код', 'error');
    });
}

function showLoading(show) {
    const overlay = document.getElementById('loadingOverlay');
    overlay.style.display = show ? 'flex' : 'none';
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// Уведомления
function showNotification(title, message, type = 'info') {
    const container = document.getElementById('notificationContainer');
    if (!container) return;

    // Иконки для разных типов
    const icons = {
        success: '🗹',
        error: '🗙',
        warning: '⚠️',
        info: 'ℹ️'
    };

    const icon = icons[type] || icons.info;

    // Создаём уведомление
    const notification = document.createElement('div');
    notification.className = `notification ${type}`;
    notification.innerHTML = `
        <span class="notification-icon">${icon}</span>
        <div class="notification-content">
            <div class="notification-title">${escapeHtml(title)}</div>
            ${message ? `<div class="notification-message">${escapeHtml(message)}</div>` : ''}
        </div>
        <button class="notification-close" onclick="this.closest('.notification').remove()">&times;</button>
    `;

    container.appendChild(notification);

    // Автоудаление через 5 секунд
    setTimeout(() => {
        if (notification.parentNode) {
            notification.style.animation = 'slideIn 0.3s ease reverse';
            setTimeout(() => notification.remove(), 300);
        }
    }, 5000);
}


function copyResult(btn) {
    const resultDiv = btn.parentElement;
    const text = resultDiv.innerText.replace('⎘', '').trim();

    navigator.clipboard.writeText(text).then(() => {

        const originalText = btn.textContent;
        btn.textContent = '✓';
        setTimeout(() => {
            btn.textContent = originalText;
        }, 1500);

        showNotification('Скопировано', 'Результат скопирован в буфер обмена', 'success');
    }).catch(err => {
        console.error('Ошибка копирования:', err);
        showNotification('Ошибка', 'Не удалось скопировать', 'error');
    });
}

// Делаем функции глобально доступными
window.createNewChat = createNewChat;
window.deleteChat = deleteChat;
window.deleteCurrentChat = deleteCurrentChat;
window.renameChat = renameChat;
window.sendMessage = sendMessage;
window.handleKeyDown = handleKeyDown;
window.copyCode = copyCode;
window.showLoading = showLoading;
window.escapeHtml = escapeHtml;
window.closeEditMessageModal = closeEditMessageModal;
window.saveMessageEdit = saveMessageEdit;
window.copyValidatedCode = copyValidatedCode;
window.validateValidatedCode = validateValidatedCode;
window.runValidatedCode = runValidatedCode;
window.toggleSettingsPanel = toggleSettingsPanel;
window.updateSetting = updateSetting;
window.updateSystemPrompt = updateSystemPrompt;
window.loadChatSettings = loadChatSettings;
window.loadSystemPrompt = loadSystemPrompt;
window.startAgents = startAgents;
window.loadAgentLogs = loadAgentLogs;


window.showNotification = showNotification;


window.copyResult = copyResult;


window.openFileModal = openFileModal;
window.closeFileModal = closeFileModal;
window.confirmAttachFiles = confirmAttachFiles;
window.cancelGeneration = cancelGeneration;



function cancelGeneration() {
    if (currentAbortController) {
        currentAbortController.abort();
        console.log('Отмена генерации (клиент)...');
    }


    if (currentChatId) {
        fetch(`/api/chats/${currentChatId}/cancel-generation/`, {
            method: 'POST',
            headers: {
                'X-CSRFToken': csrftoken,
            },
        }).catch(err => console.log('Отмена на сервере:', err));
    }
}

// === Файловый менеджер ===

let pendingFiles = []; // Файлы ожидающие подтверждения
let parsedFilesData = {}; // Распарсенные данные файлов

function openFileModal(input) {
    const files = Array.from(input.files);
    if (files.length === 0) return;


    pendingFiles = [...pendingFiles, ...files];


    const totalSize = pendingFiles.reduce((sum, f) => sum + f.size, 0);
    if (totalSize > 2 * 1024 * 1024) {
        showNotification('Ошибка', 'Превышен общий лимит файлов (макс. 2MB). Удалите лишние файлы.', 'error');
        pendingFiles = pendingFiles.slice(0, Math.max(1, pendingFiles.length - files.length));
    }


    renderFileList();


    document.getElementById('fileModal').style.display = 'flex';

    // Запускаем парсинг на сервере
    validateFilesOnServer(files);


    input.value = '';
}

async function validateFilesOnServer(files) {
    const btn = document.getElementById('btnAttachFiles');
    const btnText = document.getElementById('btnAttachText');
    const btnSpinner = document.getElementById('btnAttachSpinner');

    if (!btn || !currentChatId) return;


    btn.disabled = true;
    btnText.style.display = 'none';
    btnSpinner.style.display = 'inline';


    const formData = new FormData();
    files.forEach((file, index) => {
        formData.append(`file_${index}`, file);
    });

    try {
        const response = await fetch(`/api/chats/${currentChatId}/validate-files/`, {
            method: 'POST',
            headers: {
                'X-CSRFToken': csrftoken,
            },
            body: formData,
        });

        const data = await response.json();


        data.files.forEach(fileResult => {
            parsedFilesData[fileResult.name] = fileResult;
        });


        renderFileList();

    } catch (error) {
        console.error('Ошибка валидации файлов:', error);
    } finally {

        btnText.style.display = 'inline';
        btnSpinner.style.display = 'none';
    }
}

function closeFileModal() {
    document.getElementById('fileModal').style.display = 'none';
    pendingFiles = [];
}

function renderFileList() {
    const container = document.getElementById('fileListContainer');
    if (!container) return;

    if (pendingFiles.length === 0) {
        container.innerHTML = '<div class="file-list-empty">Файлы не выбраны</div>';
        updateAttachButton();
        return;
    }

    const supportedExts = [
        'py', 'lua', 'js', 'ts', 'jsx', 'tsx', 'html', 'css',
        'json', 'xml', 'yaml', 'yml', 'toml', 'ini', 'cfg', 'conf',
        'sh', 'bash', 'bat', 'cmd', 'sql', 'md', 'rst', 'txt', 'log',
        'csv', 'tsv', 'xlsx', 'xls', 'docx', 'doc', 'pdf'
    ];

    let totalSize = 0;
    let html = '<div class="file-list">';

    pendingFiles.forEach((file, index) => {
        const ext = file.name.split('.').pop().toLowerCase();
        const isSupported = supportedExts.includes(ext);
        const isTooLarge = file.size > 1 * 1024 * 1024;
        totalSize += file.size;

        // Получаем результат парсинга
        const parseResult = parsedFilesData[file.name];
        const isParsed = parseResult !== undefined;
        const parseValid = parseResult?.valid;
        const parseError = parseResult?.error;

        const isValid = isSupported && !isTooLarge && isParsed && parseValid;
        const error = !isSupported ? 'Неподдерживаемый формат' :
            isTooLarge ? `Слишком большой (макс. 1MB)` :
                !isParsed ? '⏳ Парсинг...' :
                    parseError || null;

        const sizeMB = (file.size / 1024 / 1024).toFixed(2);
        const statusIcon = !isParsed ? '⏳' : parseValid ? '✓' : '⚠️';

        html += `
            <div class="file-item ${!isParsed ? 'file-parsing' : isValid ? 'file-valid' : 'file-error'}">
                <div class="file-info">
                    <div class="file-header">
                        <span class="file-name">${file.name}</span>
                        <span class="file-status">${statusIcon}</span>
                    </div>
                    <span class="file-size">${sizeMB} MB</span>
                    ${parseResult?.preview ? `<span class="file-preview">${parseResult.preview}</span>` : ''}
                    ${error ? `<span class="file-error-msg">${error}</span>` : ''}
                </div>
                <button class="file-remove-btn" onclick="removePendingFile(${index})">✕</button>
            </div>
        `;
    });

    const totalSizeMB = (totalSize / 1024 / 1024).toFixed(2);
    const allValid = pendingFiles.length > 0 &&
        pendingFiles.every(f => {
            const parseResult = parsedFilesData[f.name];
            return parseResult?.valid;
        }) &&
        totalSize <= 2 * 1024 * 1024;

    html += `
        <div class="file-list-summary">
            <span>Всего: ${pendingFiles.length} файл(ов), ${totalSizeMB} MB</span>
            ${allValid ? '<span class="summary-ok">✓ Все файлы корректны</span>' : '<span class="summary-error">⚠️ Есть ошибки</span>'}
        </div>
    `;

    html += '</div>';
    container.innerHTML = html;

    updateAttachButton();
}

function removePendingFile(index) {
    pendingFiles.splice(index, 1);
    renderFileList();
}

function updateAttachButton() {
    const btn = document.getElementById('btnAttachFiles');
    if (!btn) return;


    const allParsed = pendingFiles.length > 0 &&
        pendingFiles.every(f => parsedFilesData[f.name] !== undefined);

    const allValid = allParsed &&
        pendingFiles.every(f => {
            const parseResult = parsedFilesData[f.name];
            return parseResult?.valid === true;
        });

    const totalSize = pendingFiles.reduce((sum, f) => sum + f.size, 0);
    const underLimit = totalSize <= 2 * 1024 * 1024;

    btn.disabled = !(allValid && underLimit);


    const btnText = document.getElementById('btnAttachText');
    if (btnText) {
        if (!allParsed) {
            btnText.textContent = '⏳ Парсинг...';
        } else if (!allValid) {
            btnText.textContent = 'Есть ошибки';
        } else {
            btnText.textContent = 'Прикрепить файлы';
        }
    }
}

function confirmAttachFiles() {

    pendingFiles.forEach(file => {
        const parseData = parsedFilesData[file.name];
        selectedFiles.push({
            file: file,
            parsed: parseData,
        });
    });


    updateSelectedFilesDisplay();


    closeFileModal();

    pendingFiles.forEach(f => {
        const parseData = parsedFilesData[f.name];
        console.log(`  - ${f.name} (${(f.size / 1024 / 1024).toFixed(2)} MB, ${parseData?.content_length || 0} символов)`);
    });
}

function updateSelectedFilesDisplay() {
    const container = document.getElementById('selectedFiles');
    if (!container) return;

    if (selectedFiles.length === 0) {
        container.innerHTML = '';
        return;
    }

    container.innerHTML = selectedFiles.map((item, index) => `
        <div class="file-tag">
            ${item.file.name}
            ${item.parsed?.valid ? '✓' : '⚠️'}
            <button onclick="removeSelectedFile(${index})">&times;</button>
        </div>
    `).join('');
}

function removeSelectedFile(index) {
    selectedFiles.splice(index, 1);
    updateSelectedFilesDisplay();
}

// === Агенты ===



function createSessionWidget(sessionId, task) {
    const container = document.getElementById('sessionsContainer');
    if (!container) {
        console.error('[Agents] sessionsContainer не найден!');
        return;
    }

    const widgetId = `session-${sessionId}`;
    const widget = document.createElement('div');
    widget.className = 'session-widget';
    widget.id = widgetId;
    widget.innerHTML = `
        <div class="session-request">
            <div class="session-request-label">Запрос пользователя</div>
            <div class="session-request-text" id="request-${sessionId}">${escapeHtml(task)}</div>
        </div>
        <div class="session-logs">
            <div class="session-logs-label">Логи выполнения</div>
            <div class="session-logs-inner">
                <div class="agent-cards-container" id="logs-${sessionId}"></div>
            </div>
            <div class="session-test-result" id="test-result-${sessionId}" style="display: none;"></div>
            <div class="coordinator-status" id="coordinator-${sessionId}" style="display: none;">
                <span class="coordinator-status-text">Координатор выбирает агентов...</span>
            </div>
        </div>
    `;

    container.appendChild(widget);
    console.log('[Agents] Виджет сессии создан:', widgetId, 'coordinator:', `coordinator-${sessionId}`);

    // Прокрутка основного контейнера к новому виджету
    setTimeout(() => {
        const messagesContainer = document.querySelector('.messages-container');
        if (messagesContainer) {
            messagesContainer.scrollTo({
                top: messagesContainer.scrollHeight,
                behavior: 'smooth'
            });
        }
    }, 100);
}

function startAgents() {
    const taskInput = document.getElementById('messageInput');
    const task = taskInput.value.trim();

    if (!task) {
        showNotification('Ошибка', 'Введите задачу для агентов', 'warning');
        return;
    }


    let fullTask = task;

    console.log('[Agents] selectedFiles:', selectedFiles.length);
    console.log('[Agents] selectedFiles content:', selectedFiles.map(f => ({
        name: f.file?.name,
        valid: f.parsed?.valid,
        hasContent: !!f.parsed?.content,
        contentLength: f.parsed?.content?.length
    })));

    if (selectedFiles.length > 0) {
        const filesContent = selectedFiles
            .filter(item => item.parsed?.valid && item.parsed?.content)
            .map(item => `\n\n Файл: ${item.file.name}\n\`\`\`\n${item.parsed.content}\n\`\`\``)
            .join('');

        console.log('[Agents] filesContent:', filesContent.substring(0, 200));

        if (filesContent) {
            fullTask = task + '\n\n=== ADDED FILES ===' + filesContent;
        }
    }

    const token = window.getCsrfToken ? window.getCsrfToken() : window.csrftoken;

    console.log('[Agents] Запуск с задачей:', fullTask.substring(0, 500));

    fetch(`/api/chats/${currentChatId}/agents/start/`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': token,
        },
        body: JSON.stringify({ task: fullTask }),
    })
        .then(r => r.json())
        .then(data => {
            if (data.success) {
                console.log('[Agents] Запущены, сессия:', data.session_id);
                agentsActive = true;

                // Создаем новую сессию с пустым хранилищем логов
                currentSessionId = data.session_id;
                sessions[currentSessionId] = {
                    id: currentSessionId,
                    task: task,
                    logs: [],
                    status: 'running',
                    testResult: null,
                    createdAt: new Date()
                };


                lastProcessedLogId = null;


                createSessionWidget(currentSessionId, task);


                document.getElementById('btnSend').style.display = 'none';
                document.getElementById('btnGenerating').style.display = 'inline-flex';


                if (logsInterval) {
                    clearInterval(logsInterval);
                }
                logsInterval = setInterval(loadAgentLogs, 2000);


                loadAgentLogs();

                taskInput.value = '';


                selectedFiles = [];
                updateSelectedFilesDisplay();
            } else {
                showNotification('Ошибка', data.error || 'Неизвестная ошибка', 'error');
            }
        })
        .catch(err => {
            console.error('[Agents] Ошибка:', err);
            showNotification('Ошибка запуска агентов', '', 'error');
        });
}


// Загрузка завершенных сессий (виджеты с логами)
function loadFinishedSessions() {
    if (!currentChatId) return;

    fetch(`/api/chats/${currentChatId}/agents/logs/`)
        .then(r => r.json())
        .then(data => {
            if (data.success && data.logs && data.logs.length > 0) {

                const sessionsMap = {};
                data.logs.forEach(log => {
                    const sessionId = log.session_id;
                    if (!sessionId) return;

                    if (!sessionsMap[sessionId]) {
                        sessionsMap[sessionId] = [];
                    }
                    sessionsMap[sessionId].push(log);
                });


                const sortedSessionIds = Object.keys(sessionsMap).sort((a, b) => {
                    const timeA = sessionsMap[a].reduce((min, l) => Math.min(min, new Date(l.created_at).getTime()), Infinity);
                    const timeB = sessionsMap[b].reduce((min, l) => Math.min(min, new Date(l.created_at).getTime()), Infinity);
                    return timeA - timeB;
                });


                sortedSessionIds.forEach(sessionId => {
                    const sessionLogs = sessionsMap[sessionId];
                    if (sessionLogs.length === 0) return;


                    let task = 'Задача';
                    for (let i = sessionLogs.length - 1; i >= 0; i--) {
                        const log = sessionLogs[i];
                        if (log.agent === 'coordinator' && log.action.includes('Анализ задачи:')) {
                            task = log.action.replace('Анализ задачи: ', '');
                            break;
                        }
                    }


                    createSessionWidget(sessionId, task);


                    const logsReversed = [...sessionLogs].reverse();


                    sessions[sessionId] = {
                        id: sessionId,
                        task: task,
                        logs: logsReversed,
                        status: 'completed',
                        testResult: null,

                        createdAt: new Date(logsReversed[0].created_at)
                    };


                    renderAgentLogs(logsReversed, sessionId);
                });
            }
        })
        .catch(err => console.error('[Agents] Ошибка загрузки завершенных сессий:', err));
}

function loadAgentLogs() {
    if (!currentChatId || !currentSessionId) return;

    fetch(`/api/chats/${currentChatId}/agents/logs/`)
        .then(r => r.json())
        .then(data => {
            if (data.success && data.logs) {
                const allLogs = data.logs;

                // Переворачиваем логи (новые сверху)
                const logs = [...allLogs].reverse();


                const sessionLogs = logs.filter(log => log.session_id === currentSessionId);

                if (sessionLogs.length > 0) {

                    const session = sessions[currentSessionId];
                    if (!session) return;


                    const existingIds = new Set(session.logs.map(l => l.id));
                    const newLogs = sessionLogs.filter(log => !existingIds.has(log.id));

                    if (newLogs.length > 0) {

                        session.logs.push(...newLogs);


                        renderNewAgentLogs(newLogs, currentSessionId);
                    }


                    const lastLog = sessionLogs[sessionLogs.length - 1];
                    const coordinatorEl = document.getElementById(`coordinator-${currentSessionId}`);
                    if (coordinatorEl) {

                        const workflowCompleted = sessionLogs.some(log =>
                            log.agent === 'coordinator' &&
                            (log.status === 'completed' || log.status === 'error' || log.status === 'cancelled')
                        );


                        if (lastLog.agent === 'coordinator' && lastLog.status === 'thinking' && !workflowCompleted) {
                            coordinatorEl.style.display = 'flex';
                        } else {
                            coordinatorEl.style.display = 'none';
                        }


                        if (workflowCompleted && agentsActive) {
                            console.log('[Agents] Workflow завершен, останавливаем интервал');
                            agentsActive = false;

                            if (logsInterval) {
                                clearInterval(logsInterval);
                                logsInterval = null;
                            }


                            const btnSend = document.getElementById('btnSend');
                            const btnGenerating = document.getElementById('btnGenerating');
                            if (btnSend) btnSend.style.display = 'inline-block';
                            if (btnGenerating) btnGenerating.style.display = 'none';
                        }
                    }
                }
            }
        })
        .catch(err => console.error('[Agents] Ошибка загрузки логов:', err));
}

// Рендеринг только новых логов (добавление в конец)
function renderNewAgentLogs(newLogs, sessionId) {
    const container = document.getElementById(`logs-${sessionId}`);
    if (!container) return;

    newLogs.forEach(log => {

        if (log.agent === 'coordinator') return;

        // Определяем цвет результата для тестера
        let resultClass = '';
        if (log.agent === 'tester') {
            if (log.result && log.result.includes('✓')) {
                resultClass = 'test-success';
                if (sessionId && sessions[sessionId]) {
                    sessions[sessionId].testResult = 'success';
                }
            } else if (log.result && log.result.includes('✗')) {
                resultClass = 'test-error';
                if (sessionId && sessions[sessionId]) {
                    sessions[sessionId].testResult = 'error';
                }
            }
        }


        let actionText = escapeHtml(log.action);


        let thoughtContent = '';
        if (log.thought) {
            const thoughtText = escapeHtml(log.thought);
            thoughtContent = `<details class="log-thought-details" style="margin-bottom: 8px;"><summary class="log-summary">💭 Размышления</summary><div class="agent-card-thought" style="white-space: pre-wrap;">${thoughtText}</div></details>`;
        }

        // Разделяем результат на валидацию и выполнение
        let validationResult = '';
        let executionResult = '';
        let testResult = '';
        if (log.result) {
            const lines = log.result.split('\n').filter(l => l.trim());
            lines.forEach(line => {
                const escapedLine = escapeHtml(line);
                if (line.includes('валиден') || line.includes('luac.exe')) {
                    validationResult += '<div>' + escapedLine + '</div>';
                } else if (line.includes('Выполнение:') || line.includes('lua.exe:')) {
                    executionResult += '<div>' + escapedLine + '</div>';
                } else if (line.includes('✓') || line.includes('✗')) {
                    testResult += '<div>' + escapedLine + '</div>';
                }
            });
        }

        const agentName = getAgentName(log.agent);

        const card = document.createElement('div');
        card.className = `agent-card ${log.agent}`;
        card.dataset.logId = log.id;
        card.innerHTML = `
            <div class="agent-card-header">
                <span class="agent-card-name">${agentName}</span>
                <span class="agent-card-time">${new Date(log.created_at).toLocaleTimeString()}</span>
            </div>
            <div class="agent-card-action">${actionText}</div>
            ${thoughtContent}
            ${log.diff ? `
                <details class="log-diff-details" style="margin-bottom: 8px;">
                    <summary class="log-summary">░▹ Изменения файлов</summary>
                    <div class="agent-card-diff">${escapeHtml(log.diff)}</div>
                </details>
            ` : ''}
            ${validationResult ? `
                <div class="agent-card-result validation-result">
                    ${validationResult}
                    <button class="copy-btn" onclick="copyResult(this)" title="Копировать">⎘</button>
                </div>
            ` : ''}
            ${testResult ? `
                <div class="agent-card-result ${resultClass}">
                    ${testResult}
                    <button class="copy-btn" onclick="copyResult(this)" title="Копировать">⎘</button>
                </div>
            ` : ''}
            ${executionResult ? `
                <div class="agent-card-result ${executionResult.includes('✗') ? 'test-error' : 'test-success'}">
                    ${executionResult}
                    <button class="copy-btn" onclick="copyResult(this)" title="Копировать">⎘</button>
                </div>
            ` : ''}
            <span class="agent-card-status" style="background: ${getStatusColor(log.status)};">${getStatusText(log.status)}</span>
        `;

        container.appendChild(card);
    });


    updateTestResultWidget(sessionId);


    const logsInner = container.closest('.session-logs-inner');
    if (logsInner) {
        logsInner.scrollTop = logsInner.scrollHeight;
    }
}

function renderAgentLogs(logs, sessionId) {

    const container = sessionId
        ? document.getElementById(`logs-${sessionId}`)
        : document.getElementById('agentLogsContainer');

    if (!container) return;

    if (logs.length === 0) {
        container.innerHTML = '<div class="empty-chat"><p>Нет логов</p></div>';
        return;
    }


    const reversedLogs = logs;


    const agentLogs = reversedLogs.filter(log => log.agent !== 'coordinator');

    container.innerHTML = agentLogs.map(log => {

        let resultClass = '';

        if (log.agent === 'tester') {
            if (log.result && log.result.includes('✓')) {
                resultClass = 'test-success';

                if (sessionId && sessions[sessionId]) {
                    sessions[sessionId].testResult = 'success';
                }
            } else if (log.result && log.result.includes('✗')) {
                resultClass = 'test-error';
                if (sessionId && sessions[sessionId]) {
                    sessions[sessionId].testResult = 'error';
                }
            }
        }


        let actionText = escapeHtml(log.action);

        if (actionText.length > 500) {
            const summary = actionText.substring(0, 500);
            actionText = `<details><summary style="cursor: pointer; color: var(--accent-primary);">Показать действие</summary><span style="white-space: pre-wrap;">${summary}${actionText}</span></details>`;
        }


        let thoughtContent = '';
        if (log.thought) {
            const thoughtText = escapeHtml(log.thought);
            thoughtContent = `<details class="log-thought-details" style="margin-bottom: 8px;"><summary class="log-summary">💭 Размышления</summary><div class="log-thought" style="white-space: pre-wrap;">${thoughtText}</div></details>`;
        }


        let validationResult = '';
        let executionResult = '';
        let testResult = '';
        if (log.result) {
            const lines = log.result.split('\n').filter(l => l.trim());
            lines.forEach(line => {
                const escapedLine = escapeHtml(line);
                if (line.includes('валиден') || line.includes('luac.exe')) {
                    validationResult += '<div>' + escapedLine + '</div>';
                } else if (line.includes('Выполнение:') || line.includes('lua.exe:')) {
                    executionResult += '<div>' + escapedLine + '</div>';
                } else if (line.includes('✓') || line.includes('✗')) {
                    testResult += '<div>' + escapedLine + '</div>';
                }
            });
        }


        const agentName = getAgentName(log.agent);


        if (sessionId) {
            return `
            <div class="agent-card ${log.agent}" data-log-id="${log.id}">
                <div class="agent-card-header">
                    <span class="agent-card-name">${agentName}</span>
                    <span class="agent-card-time">${new Date(log.created_at).toLocaleTimeString()}</span>
                </div>
                <div class="agent-card-action">${actionText}</div>
                ${thoughtContent}
                ${log.diff ? `
                    <details class="log-diff-details" style="margin-bottom: 8px;">
                        <summary class="log-summary">░▹ Изменения файлов</summary>
                        <div class="agent-card-diff">${escapeHtml(log.diff)}</div>
                    </details>
                ` : ''}
                ${validationResult ? `
                    <div class="agent-card-result validation-result">
                        ${validationResult}
                        <button class="copy-btn" onclick="copyResult(this)" title="Копировать">⎘</button>
                    </div>
                ` : ''}
                ${testResult ? `
                    <div class="agent-card-result ${resultClass}">
                        ${testResult}
                        <button class="copy-btn" onclick="copyResult(this)" title="Копировать">⎘</button>
                    </div>
                ` : ''}
                ${executionResult ? `
                    <div class="agent-card-result ${executionResult.includes('✗') ? 'test-error' : 'test-success'}">
                        ${executionResult}
                        <button class="copy-btn" onclick="copyResult(this)" title="Копировать">⎘</button>
                    </div>
                ` : ''}
                <span class="agent-card-status" style="background: ${getStatusColor(log.status)};">${getStatusText(log.status)}</span>
            </div>
            `;
        } else {

            return `
            <div class="message assistant" data-log-id="${log.id}">
                <div class="message-avatar">✈︎</div>
                <div class="message-content">
                    <div class="message-header" style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
                        <strong style="color: var(--text-primary);">${agentName}</strong>
                        <span style="font-size: 0.75rem; color: var(--text-muted);">${new Date(log.created_at).toLocaleTimeString()}</span>
                    </div>
                    <div class="message-text" style="margin-bottom: 8px;">${actionText}</div>
                    ${thoughtContent}
                    ${log.diff ? `
                        <details class="log-diff-details" style="margin-bottom: 8px;">
                            <summary class="log-summary">░▹ Изменения файлов</summary>
                            <pre class="log-diff">${escapeHtml(log.diff)}</pre>
                        </details>
                    ` : ''}
                    ${validationResult ? `
                        <div class="log-result ${resultClass}">${validationResult}</div>
                    ` : ''}
                    ${executionResult ? `
                        <div class="log-result ${executionResult.includes('✗') ? 'test-error' : ''}">${executionResult}</div>
                    ` : ''}
                    <div class="message-time" style="margin-top: 8px;">
                        <span style="font-size: 0.75rem; padding: 2px 8px; border-radius: 4px; background: ${getStatusColor(log.status)}; color: white;">${getStatusText(log.status)}</span>
                    </div>
                </div>
            </div>
            `;
        }
    }).join('');


    if (sessionId) {
        updateTestResultWidget(sessionId);
    }
}

function updateTestResultWidget(sessionId) {
    const testResultEl = document.getElementById(`test-result-${sessionId}`);
    const session = sessions[sessionId];

    if (!testResultEl || !session) return;

    if (session.testResult === 'success') {
        testResultEl.className = 'session-test-result success';
        testResultEl.innerHTML = '🗹 Тестирование успешно пройдено';
        testResultEl.style.display = 'block';
    } else if (session.testResult === 'error') {
        testResultEl.className = 'session-test-result error';
        testResultEl.innerHTML = '🗙 Тестирование не пройдено';
        testResultEl.style.display = 'block';
    }
}

function getStatusColor(status) {
    const colors = {
        'thinking': '#FFA726',
        'acting': '#CC0028',
        'communicating': '#CC0028',
        'completed': '#00C853',
        'error': '#FF0032',
        'cancelled': '#6D7782',
    };
    return colors[status] || '#6D7782';
}

function getStatusText(status) {
    const texts = {
        'thinking': 'Думает',
        'acting': 'Действует',
        'communicating': 'Общается',
        'completed': 'Завершено',
        'error': 'Ошибка',
        'cancelled': 'Отменено',
    };
    return texts[status] || status;
}

function getAgentName(agent) {
    const names = {
        'builder': 'Builder',
        'editor': 'Editor',
        'tester': 'Tester',
        'coordinator': 'Coordinator',
    };
    return names[agent] || agent;
}


function changeWorkspace() {
    // Открываем файловый менеджер для выбора новой папки
    fileManager.selectFolder((selectedPath) => {

        fetch(`/api/chats/${currentChatId}/workspace/create/`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': window.getCsrfToken ? window.getCsrfToken() : window.csrftoken,
            },
            body: JSON.stringify({ path: selectedPath }),
        })
            .then(r => r.json())
            .then(data => {
                if (data.success) {

                    loadWorkspacePath();
                    showNotification('Рабочая область изменена', data.workspace_path, 'success');
                } else {
                    showNotification('Ошибка', data.error || 'Неизвестная ошибка', 'error');
                }
            })
            .catch(err => {
                console.error('[Workspace] Ошибка создания:', err);
                showNotification('Ошибка создания workspace', '', 'error');
            });
    });
}

// === Workspace Path ===

/**
 * Форматирование пути с сокращением середины
 * Пример: C:\Users\...\project\workspace
 */
function formatPath(fullPath, maxLength = 280) {
    if (!fullPath) return 'Не выбрано';


    if (fullPath.length <= maxLength) {
        return fullPath;
    }


    const startLength = Math.floor(maxLength * 0.4);
    const endLength = maxLength - startLength - 3;

    const start = fullPath.substring(0, startLength);
    const end = fullPath.substring(fullPath.length - endLength);

    return start + '...' + end;
}

/**
 * Загрузка и отображение пути workspace
 */
function loadWorkspacePath() {
    if (!currentChatId) return;

    const pathEl = document.getElementById('workspacePath');
    const pathTextEl = pathEl?.querySelector('.workspace-path-text');
    if (!pathEl || !pathTextEl) return;

    fetch(`/api/chats/${currentChatId}/workspace/info/`)
        .then(r => r.json())
        .then(data => {
            if (data.success && data.path && data.exists) {
                const formattedPath = formatPath(data.path);
                pathTextEl.textContent = formattedPath;
                pathEl.title = data.path;
                pathEl.dataset.fullPath = data.path;
            } else {
                pathTextEl.textContent = 'Не выбрано';
                pathEl.title = 'Рабочая область не настроена';
            }

            checkWorkspaceForIDE();
        })
        .catch(err => {
            console.error('[Workspace] Ошибка загрузки:', err);
            pathTextEl.textContent = 'Ошибка';
            checkWorkspaceForIDE();
        });
}

/**
 * Копирование пути workspace в буфер обмена
 */
function copyWorkspacePath() {
    const pathEl = document.getElementById('workspacePath');
    const fullPath = pathEl?.dataset.fullPath;

    if (!fullPath) {
        showNotification('Путь не найден', 'Рабочая область не настроена', 'warning');
        return;
    }

    navigator.clipboard.writeText(fullPath).then(() => {
        showNotification('Скопировано', 'Путь скопирован в буфер обмена', 'success');
    }).catch(err => {
        console.error('Ошибка копирования:', err);

        const textArea = document.createElement('textarea');
        textArea.value = fullPath;
        document.body.appendChild(textArea);
        textArea.select();
        document.execCommand('copy');
        document.body.removeChild(textArea);
        showNotification('Скопировано', 'Путь скопирован в буфер обмена', 'success');
    });
}

/**
 * Открытие IDE редактора в новой вкладке
 */
async function openIDE() {
    if (!currentChatId) {
        showNotification('Ошибка', 'Чат не инициализирован', 'error');
        return;
    }

    const btn = document.getElementById('btnOpenIDE');
    if (btn && (btn.disabled || btn.classList.contains('disabled'))) {
        showNotification('Рабочая область не создана', 'Сначала запустите агентов для создания файлов', 'warning');
        return;
    }


    try {
        const response = await fetch(`/api/chats/${currentChatId}/workspace/info/`);
        const data = await response.json();

        if (!data.success || !data.exists) {
            showNotification('Рабочая область не создана', 'Сначала запустите агентов для создания файлов', 'warning');
            return;
        }
    } catch (err) {
        showNotification('Ошибка', 'Не удалось проверить рабочую область', 'error');
        return;
    }


    const ideUrl = `/ide/${currentChatId}/`;
    window.open(ideUrl, '_blank');
}

/**
 * Проверка workspace для кнопки IDE
 */
async function checkWorkspaceForIDE() {
    const btn = document.getElementById('btnOpenIDE');
    if (!btn) return;

    const pathEl = document.getElementById('workspacePath');
    const fullPath = pathEl?.dataset.fullPath;


    if (!fullPath) {
        btn.disabled = true;
        btn.classList.add('disabled');
        btn.title = 'Сначала создайте рабочую область через кнопку 🗀\nЕсли уже создали - перезайдите в чат.';
        return;
    }


    try {
        const response = await fetch(`/api/chats/${currentChatId}/workspace/info/`);
        const data = await response.json();

        if (data.success && data.exists) {
            btn.disabled = false;
            btn.classList.remove('disabled');
            btn.title = 'Перейти в IDE редактор';
        } else {
            btn.disabled = true;
            btn.classList.add('disabled');
            btn.title = 'Сначала запустите агентов для создания рабочей области';
        }
    } catch (err) {
        btn.disabled = true;
        btn.classList.add('disabled');
        btn.title = 'Сначала создайте рабочую область через кнопку 🗀\nЕсли уже создали - перезайдите в чат.';
    }
}

// === Настройки модели ===

function toggleSettingsPanel() {
    const panel = document.getElementById('settingsPanel');
    if (panel) {
        panel.classList.toggle('open');


        if (panel.classList.contains('open')) {
            loadChatSettings();
            loadSystemPrompt();
        }
    }
}

function updateSetting(name, value) {
    if (!currentChatId) return;

    const token = window.getCsrfToken ? window.getCsrfToken() : window.csrftoken;

    console.log(`[Settings] Обновление ${name}=${value} для чата ${currentChatId}`);


    let settingValue = value;
    if (name === 'temperature') {
        const temp = parseFloat(value);
        if (temp < 0.1) return;
        settingValue = temp;
    } else if (name === 'max_tokens') {
        settingValue = parseInt(value);
    } else if (name === 'top_p') {
        settingValue = parseFloat(value);
    }


    fetch(`/api/chats/${currentChatId}/settings/`, {
        method: 'PUT',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': token,
        },
        body: JSON.stringify({ [name]: settingValue }),
    })
        .then(r => r.json())
        .then(data => {
            if (data.success) {
                console.log(`[Settings] Успешно: ${name}=${value}`);
                // Обновляем отображение
                if (name === 'temperature') {
                    document.getElementById('temperatureValue').textContent = value;
                } else if (name === 'max_tokens') {
                    document.getElementById('maxTokensValue').textContent = value;
                } else if (name === 'top_p') {
                    document.getElementById('topPValue').textContent = value;
                } else if (name === 'model_name') {

                    console.log(`[Settings] Модель изменена на: ${value}`);
                }
            }
        })
        .catch(err => console.error('[Settings] Ошибка:', err));
}

function updateSystemPrompt(value) {
    const token = window.getCsrfToken ? window.getCsrfToken() : window.csrftoken;

    console.log(`[SystemPrompt] Обновление: ${value.substring(0, 50)}...`);

    fetch('/api/system-prompt/', {
        method: 'PUT',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': token,
        },
        body: JSON.stringify({ content: value }),
    })
        .then(r => r.json())
        .then(data => {
            if (data.success) {
                console.log('[SystemPrompt] Успешно');
            }
        })
        .catch(err => console.error('Ошибка сохранения промпта:', err));
}

function loadChatSettings() {
    if (!currentChatId) return;

    fetch(`/api/chats/${currentChatId}/settings/`)
        .then(r => r.json())
        .then(data => {
            if (data.success && data.settings) {
                const s = data.settings;
                console.log(`[Settings] Чат ${currentChatId}: temp=${s.temperature}, tokens=${s.max_tokens}, top_p=${s.top_p}`);

                document.getElementById('temperature').value = s.temperature;
                document.getElementById('temperatureValue').textContent = s.temperature;

                document.getElementById('maxTokens').value = s.max_tokens;
                document.getElementById('maxTokensValue').textContent = s.max_tokens;

                document.getElementById('topP').value = s.top_p;
                document.getElementById('topPValue').textContent = s.top_p;
            }
        })
        .catch(err => console.error('[Settings] Ошибка:', err));
}

function loadSystemPrompt() {
    fetch('/api/system-prompt/')
        .then(r => r.json())
        .then(data => {
            if (data.success) {
                const preview = data.content ? data.content.substring(0, 50) + '...' : 'пустой';
                console.log(`[SystemPrompt] Загружен: ${preview}`);
                document.getElementById('systemPrompt').value = data.content || '';
            }
        })
        .catch(err => console.error('[SystemPrompt] Ошибка:', err));
}

// === Валидированный код (из LLM) ===

function copyValidatedCode(codeId) {
    const codeElement = document.getElementById(codeId);
    if (!codeElement) return;

    const code = codeElement.textContent;

    navigator.clipboard.writeText(code).then(() => {
        const btn = document.querySelector(`button[onclick="copyValidatedCode('${codeId}')"]`);
        if (btn) {
            const originalText = btn.textContent;
            btn.textContent = '✓';
            setTimeout(() => {
                btn.textContent = originalText;
            }, 1500);
        }
    }).catch(err => {
        console.error('Ошибка копирования:', err);
        showNotification('Ошибка', 'Не удалось скопировать код', 'error');
    });
}

function validateValidatedCode(codeId) {
    const codeElement = document.getElementById(codeId);
    if (!codeElement) return;

    const resultDiv = document.getElementById('validation-' + codeId);
    if (!resultDiv) return;

    resultDiv.innerHTML = 'Проверка...';
    resultDiv.className = 'validation-result';

    const code = codeElement.textContent;

    fetch('/api/chats/' + currentChatId + '/validate/', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': window.getCsrfToken ? window.getCsrfToken() : window.csrftoken,
        },
        body: JSON.stringify({ code: code }),
    })
        .then(r => r.json())
        .then(data => {
            if (data.is_valid) {
                resultDiv.innerHTML = '<strong>✓ Синтаксис корректен</strong>';
                resultDiv.className = 'validation-result success';
            } else {
                resultDiv.innerHTML = '<strong>✗ Ошибка синтаксиса</strong><br>' + escapeHtml(data.error || 'Неизвестная ошибка');
                resultDiv.className = 'validation-result error';
            }
        })
        .catch(err => {
            resultDiv.innerHTML = '<strong>✗ Ошибка</strong> ' + escapeHtml(err.toString());
            resultDiv.className = 'validation-result error';
        });
}

function runValidatedCode(codeId) {
    const codeElement = document.getElementById(codeId);
    if (!codeElement) return;

    const resultDiv = document.getElementById('sandbox-' + codeId);
    if (!resultDiv) return;

    resultDiv.innerHTML = 'Запуск...';
    resultDiv.className = 'sandbox-result';

    const code = codeElement.textContent;

    fetch('/api/chats/' + currentChatId + '/sandbox/', {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': window.getCsrfToken ? window.getCsrfToken() : window.csrftoken,
        },
        body: JSON.stringify({ code: code }),
    })
        .then(r => r.json())
        .then(data => {
            if (data.success) {
                let output = '<strong>✓ Выполнено</strong> за ' + data.execution_time.toFixed(2) + 'с';
                if (data.output) {
                    output += '<pre>' + escapeHtml(data.output) + '</pre>';
                }
                resultDiv.innerHTML = output;
                resultDiv.className = 'sandbox-result success';
            } else {
                const errorMsg = data.error || 'Ошибка выполнения';
                if (errorMsg.includes('lua не найден') || errorMsg.includes('luac не найден')) {
                    resultDiv.innerHTML = '<strong>⚠ Lua не установлен</strong><br>' +
                        'Для выполнения кода установите Lua:<br>' +
                        '1. Скачайте с <a href="https://luabinaries.sourceforge.net/download.html" target="_blank">luabinaries.sourceforge.net</a><br>' +
                        '2. Распакуйте и скопируйте в <code>lua_runtime/</code>';
                } else {
                    resultDiv.innerHTML = '<strong>✗ Ошибка</strong><br>' + escapeHtml(errorMsg);
                }
                resultDiv.className = 'sandbox-result error';
            }
        })
        .catch(err => {
            resultDiv.innerHTML = '<strong>✗ Ошибка</strong> ' + escapeHtml(err.toString());
            resultDiv.className = 'sandbox-result error';
        });
}

// === Редактирование сообщений ===

function closeEditMessageModal() {
    document.getElementById('editMessageModal').style.display = 'none';
}

function saveMessageEdit() {
    const messageId = document.getElementById('editMessageId').value;
    const content = document.getElementById('editMessageContent').value;
    const luaCode = document.getElementById('editLuaCode').value;

    const chatContainer = document.querySelector('.chat-container');
    if (!chatContainer) {
        console.error('Chat container not found');
        return;
    }

    const chatId = chatContainer.dataset.chatId;
    const token = window.getCsrfToken ? window.getCsrfToken() : window.csrftoken;

    console.log('Saving message:', messageId, 'to chat:', chatId);

    fetch(`/api/chats/${chatId}/messages/${messageId}/`, {
        method: 'PUT',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': token,
        },
        body: JSON.stringify({
            content: content,
            lua_code: luaCode,
        }),
    })
        .then(r => {
            console.log('Response status:', r.status);
            return r.json();
        })
        .then(data => {
            console.log('Response data:', data);
            if (data.success) {

                const messageText = document.getElementById('message-text-' + messageId);
                if (messageText && data.message && data.message.content) {
                    messageText.innerHTML = data.message.content.replace(/\n/g, '<br>');
                }

                closeEditMessageModal();

                // Если изменили Lua код - перезагружаем страницу для обновления блока кода
                if (luaCode && luaCode.trim()) {
                    setTimeout(() => window.location.reload(), 300);
                }
            } else {
                showNotification('Ошибка', data.error || 'Неизвестная ошибка', 'error');
            }
        })
        .catch(err => {
            console.error('Ошибка сохранения:', err);
            showNotification('Ошибка сохранения', err.message || err, 'error');
        });
}
