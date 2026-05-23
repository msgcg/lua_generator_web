/**
 * Менеджер файлов для LuaAI
 * Управление загрузкой, парсингом и валидацией файлов
 */

class FileManager {
    constructor() {
        this.files = [];
        this.parsedFiles = [];
        this.isParsing = false;
        this.maxFiles = 5;
        this.maxTotalSizeMB = 5;
        this.maxFileSizeMB = 2;
    }

    // Добавление файлов
    addFiles(fileList) {
        const newFiles = Array.from(fileList);

        // Проверка количества
        if (this.files.length + newFiles.length > this.maxFiles) {
            showNotification('Ошибка', `Максимум ${this.maxFiles} файлов`, 'error')
            return false;
        }

        this.files = [...this.files, ...newFiles];
        return true;
    }

    // Удаление файла
    removeFile(index) {
        if (index >= 0 && index < this.files.length) {
            this.files.splice(index, 1);
            this.renderFileList();
        }
    }

    // Очистка всех файлов
    clearFiles() {
        this.files = [];
        this.parsedFiles = [];
        this.renderFileList();
    }

    // Валидация файлов
    validateFiles() {
        const results = [];
        let totalSize = 0;

        for (const file of this.files) {
            const ext = file.name.split('.').pop().toLowerCase();
            const supportedExts = [
                'py', 'lua', 'js', 'ts', 'jsx', 'tsx', 'html', 'css',
                'json', 'xml', 'yaml', 'yml', 'txt', 'md', 'log',
                'csv', 'tsv', 'xlsx', 'xls', 'docx', 'doc', 'pdf'
            ];

            const isSupported = supportedExts.includes(ext);
            const isTooLarge = file.size > this.maxFileSizeMB * 1024 * 1024;
            totalSize += file.size;

            results.push({
                name: file.name,
                size: file.size,
                sizeMB: (file.size / 1024 / 1024).toFixed(2),
                ext: ext,
                valid: isSupported && !isTooLarge,
                error: !isSupported ? 'Неподдерживаемый формат' :
                    isTooLarge ? `Слишком большой (макс. ${this.maxFileSizeMB}MB)` : null
            });
        }


        const totalSizeMB = totalSize / 1024 / 1024;
        if (totalSizeMB > this.maxTotalSizeMB) {
            for (const r of results) {
                if (r.valid) {
                    r.valid = false;
                    r.error = `Превышен общий лимит (${this.maxTotalSizeMB}MB)`;
                }
            }
        }

        return {
            allValid: results.every(r => r.valid),
            totalSizeMB: totalSizeMB.toFixed(2),
            files: results
        };
    }


    async parseFiles() {
        this.isParsing = true;
        this.renderFileList();


        await new Promise(resolve => setTimeout(resolve, 500));

        this.isParsing = false;
        this.renderFileList();

        return this.validateFiles();
    }

    // Рендеринг списка файлов
    renderFileList() {
        const container = document.getElementById('fileListContainer');
        if (!container) return;

        if (this.files.length === 0) {
            container.innerHTML = '<div class="file-list-empty">Файлы не выбраны</div>';
            return;
        }

        const validation = this.validateFiles();

        let html = '<div class="file-list">';

        validation.files.forEach((file, index) => {
            const statusClass = file.valid ? 'file-valid' : 'file-error';
            const statusIcon = file.valid ? '✓' : '⚠️';

            html += `
                <div class="file-item ${statusClass}">
                    <div class="file-info">
                        <span class="file-name">${file.name}</span>
                        <span class="file-size">${file.sizeMB} MB</span>
                        ${file.error ? `<span class="file-error-msg">${file.error}</span>` : ''}
                    </div>
                    <button class="file-remove-btn" onclick="fileManager.removeFile(${index})">
                        ✕
                    </button>
                </div>
            `;
        });

        html += `
            <div class="file-list-summary">
                <span>Всего: ${validation.files.length} файл(ов), ${validation.totalSizeMB} MB</span>
                ${!validation.allValid ? '<span class="summary-error">⚠️ Есть ошибки</span>' : '<span class="summary-ok">✓ Все файлы корректны</span>'}
            </div>
        `;

        html += '</div>';
        container.innerHTML = html;


        const attachBtn = document.getElementById('btnAttachFiles');
        if (attachBtn) {
            attachBtn.disabled = !validation.allValid || this.files.length === 0;
        }
    }


    getFilesForUpload() {
        return this.files;
    }


    reset() {
        this.clearFiles();
    }
}


window.fileManager = new FileManager();
