/**
 * Lua IDE Editor - JavaScript
 */

// === Инициализация ===

document.addEventListener('DOMContentLoaded', function () {

    initMonacoEditor();


    loadFileTree();


    if (WORKSPACE_PATH) {
        document.getElementById('workspacePathSmall').textContent = WORKSPACE_PATH;
    }

    // Обработчик клавиш
    document.addEventListener('keydown', handleKeyDown);


    window.addEventListener('beforeunload', handleBeforeUnload);


    startFileWatching();
});

// === Предупреждение о выходе ===

function handleBeforeUnload(e) {

    const hasUnsavedChanges = Object.values(openFiles).some(f => f.modified);

    if (hasUnsavedChanges) {
        e.preventDefault();
        e.returnValue = '';
        return 'Есть несохраненные изменения. Вы уверены что хотите выйти?';
    }
}

// === Monaco Editor ===

function initMonacoEditor() {
    require.config({ paths: { vs: 'https://cdnjs.cloudflare.com/ajax/libs/monaco-editor/0.45.0/min/vs' } });

    require(['vs/editor/editor.main'], function () {
        editor = monaco.editor.create(document.getElementById('monacoEditor'), {
            value: '',
            language: 'lua',
            theme: 'vs-dark',
            automaticLayout: true,
            fontSize: 14,
            minimap: { enabled: true },
            scrollBeyondLastLine: false,
            renderWhitespace: 'selection',
            suggestOnTriggerCharacters: true,
            quickSuggestions: true,
            tabSize: 4,
            insertSpaces: true,
            placeholder: 'Начните ввод кода или откройте файл...',
        });

        // Отслеживание изменений
        editor.onDidChangeModelContent(() => {
            if (currentFile && openFiles[currentFile]) {
                openFiles[currentFile].modified = true;
                updateTab(currentFile);
            }
        });
    });
}

// === File Tree ===

async function loadFileTree() {
    const treeEl = document.getElementById('fileTree');
    treeEl.innerHTML = '<div class="loading">Загрузка...</div>';

    try {
        const response = await fetch(`/api/ide/${CHAT_ID}/files/`);
        const data = await response.json();

        if (data.success && data.files) {
            treeEl.innerHTML = '';
            if (data.files.length === 0) {
                treeEl.innerHTML = '<div class="loading">Пусто</div>';
            } else {
                data.files.forEach(file => {
                    treeEl.appendChild(createFileTreeItem(file));
                });
            }
        } else {
            treeEl.innerHTML = '<div class="loading">Ошибка загрузки</div>';
        }
    } catch (error) {
        console.error('Ошибка загрузки дерева:', error);
        treeEl.innerHTML = '<div class="loading">Ошибка</div>';
    }
}

function createFileTreeItem(item) {
    const el = document.createElement('div');
    const isDir = item.type === 'directory';

    const itemEl = document.createElement('div');
    itemEl.className = 'file-tree-item';
    itemEl.dataset.path = item.rel_path;
    itemEl.dataset.type = item.type;


    const iconEl = document.createElement('span');
    iconEl.className = 'icon';
    if (isDir) {
        // Устанавливаем стрелочки вместе с папками
        iconEl.innerHTML = item.expanded ? '▼ 🗁' : '▶ 🗀';
        itemEl.classList.add('collapsed');
        if (item.expanded) {
            itemEl.classList.remove('collapsed');
        }
    } else {
        iconEl.innerHTML = '&nbsp;&nbsp;' + (item.is_lua ? 'Ξ' : '📃'); // Отступ для выравнивания файлов
    }
    itemEl.appendChild(iconEl);


    const nameEl = document.createElement('span');
    nameEl.className = 'name';
    nameEl.textContent = item.name;
    itemEl.appendChild(nameEl);


    const actionsEl = document.createElement('div');
    actionsEl.className = 'actions';
    actionsEl.innerHTML = `
        <button class="action-btn" onclick="event.stopPropagation(); quickRename('${item.rel_path.replace(/\\/g, '\\\\')}')" title="Переименовать">🖉</button>
        <button class="action-btn delete" onclick="event.stopPropagation(); quickDelete('${item.rel_path.replace(/\\/g, '\\\\')}')" title="Удалить">🗑</button>
    `;
    itemEl.appendChild(actionsEl);

    el.appendChild(itemEl);

    // Дети для папок
    if (isDir && item.children) {
        const childrenEl = document.createElement('div');
        childrenEl.className = 'file-tree-children';

        if (!item.expanded) {
            childrenEl.style.display = 'none';
        }

        item.children.forEach(child => {
            childrenEl.appendChild(createFileTreeItem(child));
        });
        el.appendChild(childrenEl);


        const toggleFolder = (e) => {
            e.stopPropagation();
            el.classList.toggle('collapsed');
            const isCollapsed = el.classList.contains('collapsed');


            iconEl.innerHTML = isCollapsed ? '▶ 🗀' : '▼ 🗁';


            childrenEl.style.display = isCollapsed ? 'none' : 'block';


            if (!isCollapsed) {
                currentOpenFolder = item.rel_path;
            } else if (currentOpenFolder === item.rel_path) {
                currentOpenFolder = null;
            }
        };

        // Клик для раскрытия/закрытия
        itemEl.addEventListener('click', toggleFolder);


        itemEl.addEventListener('contextmenu', (e) => {
            e.preventDefault();
            e.stopPropagation();
            showContextMenu(e, item.rel_path);
        });


        itemEl.addEventListener('dblclick', toggleFolder);
    } else {

        itemEl.addEventListener('click', (e) => {
            e.stopPropagation();
            openFile(item.rel_path, item.name);
        });


        itemEl.addEventListener('contextmenu', (e) => {
            e.preventDefault();
            e.stopPropagation();
            showContextMenu(e, item.rel_path);
        });
    }

    return el;
}

// === Context Menu ===

let contextMenuPath = null;

function showContextMenu(e, path) {
    e.preventDefault();
    contextMenuPath = path;

    const menu = document.getElementById('contextMenu');
    menu.style.display = 'block';
    menu.style.left = e.clientX + 'px';
    menu.style.top = e.clientY + 'px';

    // Закрыть при клике вне
    const closeMenu = () => {
        menu.style.display = 'none';
        document.removeEventListener('click', closeMenu);
    };
    setTimeout(() => {
        document.addEventListener('click', closeMenu);
    }, 100);
}

function createNewFile() {
    const modal = document.getElementById('newItemModal');
    document.getElementById('modalTitle').textContent = 'Новый файл';
    document.getElementById('newItemName').placeholder = 'filename.lua';
    document.getElementById('newItemName').value = '';
    document.getElementById('newItemPath').value = contextMenuPath || '';
    document.getElementById('newItemType').value = 'file';
    modal.style.display = 'flex';
}

function createNewFolder() {
    const modal = document.getElementById('newItemModal');
    document.getElementById('modalTitle').textContent = 'Новая папка';
    document.getElementById('newItemName').placeholder = 'foldername';
    document.getElementById('newItemName').value = '';
    document.getElementById('newItemPath').value = contextMenuPath || '';
    document.getElementById('newItemType').value = 'folder';
    modal.style.display = 'flex';
}

function deleteCurrentFile() {
    if (!contextMenuPath) return;
    quickDelete(contextMenuPath);
}

function quickDelete(path) {

    const modal = document.getElementById('confirmModal');
    document.getElementById('confirmMessage').textContent = `Удалить "${path}"?`;
    document.getElementById('confirmBtn').onclick = () => {
        closeConfirmModal();
        performDelete(path);
    };
    modal.style.display = 'flex';
}

function performDelete(path) {
    fetch(`/api/ide/${CHAT_ID}/file/delete/?path=${encodeURIComponent(path)}`, {
        method: 'DELETE',
        headers: {
            'X-CSRFToken': getCsrftoken(),
        },
    })
        .then(r => r.json())
        .then(data => {
            if (data.success) {
                showNotification('🗹 Удалено', `Файл "${path}" удален`, 'success');
                loadFileTree();

                if (openFiles[path]) {
                    closeFile(path);
                }
            } else {
                showNotification('🗙 Ошибка', data.error, 'error');
            }
        })
        .catch(err => {
            console.error('Ошибка удаления:', err);
            showNotification('🗙 Ошибка', 'Не удалось удалить', 'error');
        });
}

function closeConfirmModal() {
    document.getElementById('confirmModal').style.display = 'none';
}

function closeModal() {
    document.getElementById('newItemModal').style.display = 'none';
}

// === Rename Functions ===

function renameCurrentItem() {
    if (!contextMenuPath) return;
    openRenameModal(contextMenuPath);
}

function quickRename(path) {
    openRenameModal(path);
}

function openRenameModal(path) {
    const modal = document.getElementById('renameModal');
    // Разделяем по обоим типам слешей (для Windows и Unix)
    const parts = path.split(/[\\/]/);
    const fileName = parts.pop();

    document.getElementById('renameModalTitle').textContent = 'Переименовать';
    document.getElementById('renameItemName').value = fileName;
    document.getElementById('renameItemName').placeholder = fileName;
    document.getElementById('renameItemPath').value = path;
    modal.style.display = 'flex';
}

function closeRenameModal() {
    document.getElementById('renameModal').style.display = 'none';
}

function confirmRenameItem() {
    const newName = document.getElementById('renameItemName').value.trim();
    const oldPath = document.getElementById('renameItemPath').value;

    if (!newName) {
        showNotification('Внимание', 'Введите имя', 'warning');
        return;
    }


    const parts = oldPath.split(/[\\/]/);
    parts.pop();
    const dirPath = parts.join('/');
    const newPath = dirPath ? `${dirPath}/${newName}` : newName;

    fetch(`/api/ide/${CHAT_ID}/file/rename/`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': getCsrftoken(),
        },
        body: JSON.stringify({ old_path: oldPath, new_path: newPath }),
    })
        .then(r => r.json())
        .then(data => {
            if (data.success) {
                showNotification('🗹 Переименовано', `"${oldPath}" → "${newPath}"`, 'success');
                closeRenameModal();
                loadFileTree();
                // Обновить вкладку если открыта
                if (openFiles[oldPath]) {
                    const fileData = openFiles[oldPath];
                    delete openFiles[oldPath];
                    fileData.name = newName;
                    openFiles[newPath] = fileData;

                    // Обновить вкладку
                    const tab = document.getElementById(fileData.tabId);
                    if (tab) {
                        tab.dataset.path = newPath;
                        tab.querySelector('.tab-name').textContent = newName;
                    }

                    if (currentFile === oldPath) {
                        currentFile = newPath;
                    }
                }
            } else {
                showNotification('🗙 Ошибка', data.error, 'error');
            }
        })
        .catch(err => {
            console.error('Ошибка переименования:', err);
            showNotification('🗙 Ошибка', 'Не удалось переименовать', 'error');
        });
}

function confirmCreateItem() {
    const name = document.getElementById('newItemName').value.trim();
    let basePath = document.getElementById('newItemPath').value;
    const type = document.getElementById('newItemType').value;

    if (!name) {
        showNotification('Внимание', 'Введите имя', 'warning');
        return;
    }

    // Если база не указана, используем текущую открытую папку
    if (!basePath && currentOpenFolder) {
        basePath = currentOpenFolder;
    }


    if (basePath) {
        basePath = basePath.replace(/\\/g, '/');
    }

    let fullPath = basePath ? `${basePath}/${name}` : name;

    if (type === 'folder') {
        fullPath = fullPath.replace(/\.lua$/, ''); // Удалить .lua если есть
    } else if (type === 'file') {
        // Добавляем .lua только если нет никакого расширения
        if (!fullPath.includes('.')) {
            fullPath += '.lua';
        }
    }

    fetch(`/api/ide/${CHAT_ID}/file/create/`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': getCsrftoken(),
        },
        body: JSON.stringify({
            path: fullPath,
            content: type === 'file' ? '-- New file\n' : '',
            is_dir: type === 'folder'
        }),
    })
        .then(r => r.json())
        .then(data => {
            if (data.success) {
                showNotification('🗹 Создано', `Файл "${fullPath}" создан`, 'success');
                closeModal();
                loadFileTree();
            } else {
                showNotification('🗙 Ошибка', data.error, 'error');
            }
        })
        .catch(err => {
            console.error('Ошибка создания:', err);
            showNotification('🗙 Ошибка', 'Не удалось создать', 'error');
        });
}

// === File Operations ===

async function openFile(path, name) {

    if (openFiles[path]) {
        switchToFile(path);
        return;
    }

    try {
        const response = await fetch(`/api/ide/${CHAT_ID}/file/?path=${encodeURIComponent(path)}`);
        const data = await response.json();

        if (data.success) {
            openFiles[path] = {
                content: data.content,
                modified: false,
                tabId: 'tab-' + (tabCounter++),
                name: name,
                lastKnownHash: data.hash,
                lastMtime: data.mtime,
            };

            addTab(path, name);
            switchToFile(path);
        } else {
            showNotification('🗙 Ошибка', data.error, 'error');
        }
    } catch (error) {
        console.error('Ошибка открытия:', error);
        showNotification('🗙 Ошибка', 'Не удалось открыть файл', 'error');
    }
}

function addTab(path, name) {
    const tabsBar = document.getElementById('tabsBar');


    const noTabs = tabsBar.querySelector('.no-tabs');
    if (noTabs) noTabs.remove();

    const tab = document.createElement('div');
    tab.className = 'tab';
    tab.id = openFiles[path].tabId;
    tab.dataset.path = path;

    tab.innerHTML = `
        <span class="tab-name">${name}</span>
        <span class="tab-close" onclick="event.stopPropagation(); closeFile('${path}')">×</span>
    `;

    tab.addEventListener('click', () => switchToFile(path));

    tabsBar.appendChild(tab);
}

function switchToFile(path) {
    if (!openFiles[path]) return;

    currentFile = path;


    document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
    const tab = document.getElementById(openFiles[path].tabId);
    if (tab) tab.classList.add('active');


    if (editor) {
        editor.setValue(openFiles[path].content);
    }

    updateFileStatus('');
}

function closeFile(path) {
    if (!openFiles[path]) return;


    if (openFiles[path].modified) {
        if (!confirm('Есть несохраненные изменения. Закрыть?')) return;
    }


    const tab = document.getElementById(openFiles[path].tabId);
    if (tab) tab.remove();


    delete openFiles[path];


    if (currentFile === path) {
        currentFile = null;
        if (editor) editor.setValue('');


        const tabs = document.querySelectorAll('.tab');
        if (tabs.length === 0) {
            document.getElementById('tabsBar').innerHTML = '<div class="no-tabs">Нет открытых файлов</div>';
        } else {

            const lastTab = tabs[tabs.length - 1];
            switchToFile(lastTab.dataset.path);
        }
    }
}

function updateTab(path) {
    const tab = document.getElementById(openFiles[path].tabId);
    if (tab) {
        tab.classList.toggle('modified', openFiles[path].modified);
    }
}

async function saveFile() {
    if (!currentFile || !editor) return;

    const content = editor.getValue();

    try {
        const response = await fetch(`/api/ide/${CHAT_ID}/file/save/`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCsrftoken(),
            },
            body: JSON.stringify({ path: currentFile, content: content }),
        });
        const data = await response.json();

        if (data.success) {
            openFiles[currentFile].content = content;
            openFiles[currentFile].modified = false;
            updateTab(currentFile);
            showNotification('🗹 Сохранено', `Файл "${currentFile}" сохранен`, 'success');
            updateFileStatus('Сохранено', 'success');
        } else {
            showNotification('🗙 Ошибка', data.error, 'error');
            updateFileStatus('Ошибка сохранения', 'error');
        }
    } catch (error) {
        console.error('Ошибка сохранения:', error);
        showNotification('🗙 Ошибка', 'Не удалось сохранить', 'error');
        updateFileStatus('Ошибка', 'error');
    }
}

// === Validation & Run ===

async function validateLua() {
    if (!editor) return;

    const code = editor.getValue();

    try {
        const response = await fetch(`/api/ide/${CHAT_ID}/validate/`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCsrftoken(),
            },
            body: JSON.stringify({ code: code }),
        });
        const data = await response.json();

        if (data.is_valid) {
            showNotification('🗹 Валидно', 'Синтаксис Lua корректен', 'success');
            updateFileStatus('Валидно ✓', 'success');
        } else {
            showNotification('🗙 Ошибка', data.error || 'Невалидный код', 'error');
            updateFileStatus('Ошибка валидации', 'error');
        }

        showOutput(data.is_valid ? '🗹 Синтаксис корректен' : '🗙 ' + (data.error || 'Ошибка'), !data.is_valid);
    } catch (error) {
        console.error('Ошибка валидации:', error);
        showNotification('🗙 Ошибка', 'Не удалось валидировать', 'error');
    }
}

async function runLua() {
    if (!editor) return;

    const code = editor.getValue();

    showNotification('⏳ Запуск...', 'Выполнение кода', 'info');
    updateFileStatus('Выполнение...', '');

    try {
        const response = await fetch(`/api/ide/${CHAT_ID}/run/`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'X-CSRFToken': getCsrftoken(),
            },
            body: JSON.stringify({ code: code, timeout: 10 }),
        });
        const data = await response.json();

        if (data.success) {
            showNotification('🗹 Выполнено', `Время: ${data.execution_time?.toFixed(2) || 0}s`, 'success');
            updateFileStatus('Выполнено ✓', 'success');
        } else {
            showNotification('🗙 Ошибка', data.error || 'Ошибка выполнения', 'error');
            updateFileStatus('Ошибка выполнения', 'error');
        }

        const output = data.output || data.error || 'Нет вывода';
        showOutput(output, !data.success);
    } catch (error) {
        console.error('Ошибка запуска:', error);
        showNotification('🗙 Ошибка', 'Не удалось выполнить', 'error');
        updateFileStatus('Ошибка', 'error');
    }
}

// === Output Panel ===

function showOutput(text, isError = false) {
    const panel = document.getElementById('outputPanel');
    const content = document.getElementById('outputContent');

    content.textContent = text;
    content.className = 'output-content' + (isError ? ' error' : '');
    panel.style.display = 'flex';
}

function toggleOutput() {
    const panel = document.getElementById('outputPanel');
    panel.style.display = panel.style.display === 'none' ? 'flex' : 'none';
}

// === Utilities ===

function updateFileStatus(text, type = '') {
    const el = document.getElementById('fileStatus');
    el.textContent = text;
    el.className = 'file-status' + (type ? ' ' + type : '');
}

function showNotification(title, message = '', type = 'info') {
    const container = document.getElementById('notifications');
    const el = document.createElement('div');
    el.className = `notification ${type}`;
    el.innerHTML = `<strong>${title}</strong>${message ? '<br>' + message : ''}`;
    container.appendChild(el);

    setTimeout(() => {
        el.style.opacity = '0';
        setTimeout(() => el.remove(), 300);
    }, 3000);
}

function handleKeyDown(e) {

    if (e.ctrlKey && e.key === 's') {
        e.preventDefault();
        saveFile();
    }
}

function searchFiles() {
    const query = document.getElementById('fileSearch').value;

    document.querySelectorAll('.file-tree-item').forEach(item => {
        const name = item.querySelector('.name').textContent;
        item.style.display = name.toLowerCase().includes(query.toLowerCase()) ? 'flex' : 'none';
    });
}

// === File Watching (автообновление при изменениях) ===

/**
 * Запуск мониторинга изменений файлов
 */
function startFileWatching() {
    if (fileWatchInterval) return;

    // Проверяем изменения каждые 2 секунды
    fileWatchInterval = setInterval(() => {
        checkFileChanges();
    }, 2000);

    console.log('[IDE] Мониторинг файлов запущен');
}

/**
 * Остановка мониторинга
 */
function stopFileWatching() {
    if (fileWatchInterval) {
        clearInterval(fileWatchInterval);
        fileWatchInterval = null;
        console.log('[IDE] Мониторинг файлов остановлен');
    }
}

/**
 * Проверка изменений в открытых файлах
 */
async function checkFileChanges() {

    const filesToCheck = Object.entries(openFiles).filter(([path, data]) => !data.modified);

    if (filesToCheck.length === 0) return;

    for (const [path, data] of filesToCheck) {
        try {
            const response = await fetch(`/api/ide/${CHAT_ID}/file/meta/?path=${encodeURIComponent(path)}`);
            if (!response.ok) continue;

            const meta = await response.json();
            if (!meta.success) continue;

            // Сравниваем хеш или размер/время
            const hasChanged = meta.hash !== data.lastKnownHash ||
                meta.mtime !== data.lastMtime;

            if (hasChanged && meta.hash) {

                await reloadFile(path);
            }
        } catch (error) {

        }
    }
}

/**
 * Перезагрузка файла
 */
async function reloadFile(path) {
    try {
        const response = await fetch(`/api/ide/${CHAT_ID}/file/?path=${encodeURIComponent(path)}`);
        const data = await response.json();

        if (data.success) {
            openFiles[path].content = data.content;
            openFiles[path].lastKnownHash = data.hash;
            openFiles[path].lastMtime = data.mtime;
            openFiles[path].modified = false;

            if (currentFile === path && editor) {
                editor.setValue(data.content);
            }

            updateTab(path);
        }
    } catch (error) {
        console.error('Ошибка перезагрузки:', error);
    }
}



function getCsrftoken() {
    return window.getCsrfToken ? window.getCsrfToken() : window.csrftoken;
}
