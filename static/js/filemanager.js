/**
 * File Manager - Встроенный проводник
 */

class FileManager {
    constructor() {
        this.currentPath = '';
        this.modal = null;
        this.onSelectCallback = null;
    }

    // Открытие диалога выбора папки
    async selectFolder(onSelect) {
        this.onSelectCallback = onSelect;


        if (!this.modal) {
            this.createModal();
        }

        this.modal.style.display = 'flex';


        await this.loadDrives();
    }

    createModal() {
        this.modal = document.createElement('div');
        this.modal.className = 'filemanager-modal';
        this.modal.innerHTML = `
            <div class="filemanager-content">
                <div class="filemanager-header">
                    <h3>🗀 Выбор рабочей области</h3>
                    <button class="btn-close" onclick="fileManager.closeModal()">&times;</button>
                </div>
                <div class="filemanager-body">
                    <div class="filemanager-path-bar">
                        <input type="text" id="fmCurrentPath" placeholder="Путь к папке..." onchange="fileManager.onPathChange()">
                        <button onclick="fileManager.selectCurrentPath()" class="btn-select">
                            ✓ Выбрать эту папку
                        </button>
                    </div>
                    <div class="filemanager-toolbar">
                        <button onclick="fileManager.navigateUp()" title="Наверх">⤴</button>
                        <button onclick="fileManager.refresh()" title="Обновить">↺</button>
                        <button onclick="fileManager.pastePath()" title="Вставить путь">⎘</button>
                    </div>
                    <div class="filemanager-list" id="fmFileList"></div>
                </div>
                <div class="filemanager-footer">
                    <p class="filemanager-help">
                        💡 Выберите папку мышкой или вставьте путь (Ctrl+V). Агенты будут создавать файлы в этой папке.
                    </p>
                </div>
            </div>
        `;

        document.body.appendChild(this.modal);
    }

    async loadDrives() {
        const list = document.getElementById('fmFileList');
        list.innerHTML = '<div class="fm-loading">Загрузка...</div>';

        try {
            const response = await fetch('/api/filemanager/drives/');
            const data = await response.json();

            if (data.success) {
                this.renderList(data.drives, '');
            } else {
                list.innerHTML = `<div class="fm-error">Ошибка: ${data.error}</div>`;
            }
        } catch (error) {
            list.innerHTML = `<div class="fm-error">Ошибка: ${error.message}</div>`;
        }
    }

    async loadDirectory(path) {
        const list = document.getElementById('fmFileList');
        list.innerHTML = '<div class="fm-loading">Загрузка...</div>';

        try {
            const response = await fetch(`/api/filemanager/list/?path=${encodeURIComponent(path)}`);
            const data = await response.json();

            if (data.success) {
                this.currentPath = path;
                document.getElementById('fmCurrentPath').value = path;
                this.renderList(data.items, path);
            } else {
                list.innerHTML = `<div class="fm-error">Ошибка: ${data.error}</div>`;
            }
        } catch (error) {
            list.innerHTML = `<div class="fm-error">Ошибка: ${error.message}</div>`;
        }
    }

    renderList(items, parentPath) {
        const list = document.getElementById('fmFileList');

        if (!items || items.length === 0) {
            list.innerHTML = '<div class="fm-empty">Папка пуста</div>';
            return;
        }

        list.innerHTML = items.map(item => `
            <div class="fm-item ${item.type}" onclick="fileManager.onItemClick('${item.path.replace(/\\/g, '\\\\').replace(/'/g, "\\'")}', '${item.type}')">
                <span class="fm-icon">${this.getIcon(item.type)}</span>
                <span class="fm-name">${item.name}</span>
                ${item.size > 0 ? `<span class="fm-size">${this.formatSize(item.size)}</span>` : ''}
            </div>
        `).join('');
    }

    getIcon(type) {
        const icons = {
            'drive': '⎙',
            'directory': '🗀',
            'file': 'Ξ',
            'parent': '🗁',
            'home': '⌂',
        };
        return icons[type] || 'Ξ';
    }

    formatSize(bytes) {
        if (bytes === 0) return '0 B';
        const k = 1024;
        const sizes = ['B', 'KB', 'MB', 'GB'];
        const i = Math.floor(Math.log(bytes) / Math.log(k));
        return Math.round(bytes / Math.pow(k, i) * 100) / 100 + ' ' + sizes[i];
    }

    onItemClick(path, type) {
        if (type === 'parent' || type === 'directory' || type === 'drive' || type === 'home') {
            this.loadDirectory(path);
        }

    }

    navigateUp() {
        if (this.currentPath) {
            const parent = this.currentPath.substring(0, this.currentPath.lastIndexOf('\\'));
            if (parent) {
                this.loadDirectory(parent);
            } else {

                this.loadDrives();
            }
        }
    }

    refresh() {
        if (this.currentPath) {
            this.loadDirectory(this.currentPath);
        } else {
            this.loadDrives();
        }
    }

    onPathChange() {
        const path = document.getElementById('fmCurrentPath').value;
        if (path) {
            this.loadDirectory(path);
        }
    }

    async pastePath() {
        try {
            const text = await navigator.clipboard.readText();
            document.getElementById('fmCurrentPath').value = text;
            this.loadDirectory(text);
        } catch (error) {
            showNotification('Ошибка', 'Не удалось вставить путь из буфера', 'error');
        }
    }

    selectCurrentPath() {
        const path = document.getElementById('fmCurrentPath').value;
        if (path && this.onSelectCallback) {
            this.closeModal();
            this.onSelectCallback(path);
        }
    }

    closeModal() {
        if (this.modal) {
            this.modal.style.display = 'none';
        }
    }
}


window.fileManager = new FileManager();
