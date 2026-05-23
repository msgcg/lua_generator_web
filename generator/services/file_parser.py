"""
Сервис для чтения и парсинга текстовых файлов
Поддерживает популярные форматы, которые можно конвертировать в текст
"""

import os
import io
from typing import Dict, List, Optional, Tuple
from pathlib import Path


class FileParserService:
    """Сервис для парсинга текстовых файлов"""
    
    # Поддерживаемые расширения
    SUPPORTED_EXTENSIONS = {
        
        '.py': 'python',
        '.lua': 'lua',
        '.js': 'javascript',
        '.ts': 'typescript',
        '.jsx': 'javascript',
        '.tsx': 'typescript',
        '.html': 'html',
        '.css': 'css',
        '.scss': 'scss',
        '.sass': 'sass',
        '.less': 'less',
        '.json': 'json',
        '.xml': 'xml',
        '.yaml': 'yaml',
        '.yml': 'yaml',
        '.toml': 'toml',
        '.ini': 'ini',
        '.cfg': 'config',
        '.conf': 'config',
        '.sh': 'shell',
        '.bash': 'shell',
        '.bat': 'batch',
        '.cmd': 'batch',
        '.sql': 'sql',
        '.md': 'markdown',
        '.rst': 'rst',
        '.txt': 'text',
        '.log': 'log',
        
        '.csv': 'csv',
        '.tsv': 'tsv',
        
        '.xlsx': 'excel',
        '.xls': 'excel',
        '.docx': 'word',
        '.doc': 'word',
        '.pdf': 'pdf',
        '.pptx': 'powerpoint',
    }
    
    # Максимальные размеры — берутся из settings
    @classmethod
    def _get_max_file_size(cls):
        from django.conf import settings
        return getattr(settings, 'MAX_FILE_SIZE_MB', 1) * 1024 * 1024
    
    @classmethod
    def _get_max_total_size(cls):
        from django.conf import settings
        return getattr(settings, 'MAX_TOTAL_SIZE_MB', 2) * 1024 * 1024
    
    @classmethod
    def _get_max_total_length(cls):
        from django.conf import settings
        return getattr(settings, 'MAX_TOTAL_LENGTH', 50000)
    
    @classmethod
    def is_supported(cls, filename: str) -> bool:
        """Проверка поддерживается ли файл"""
        ext = Path(filename).suffix.lower()
        return ext in cls.SUPPORTED_EXTENSIONS
    
    @classmethod
    def get_file_type(cls, filename: str) -> Optional[str]:
        """Получить тип файла"""
        ext = Path(filename).suffix.lower()
        return cls.SUPPORTED_EXTENSIONS.get(ext)
    
    @classmethod
    def _parse_excel(cls, file_content: bytes) -> str:
        """Парсинг Excel файлов"""
        try:
            from openpyxl import load_workbook
        except ImportError:
            raise ImportError("Установите openpyxl: pip install openpyxl")
        
        import tempfile
        import os
        import time
        
        tmp_path = None
        max_retries = 3
        
        for attempt in range(max_retries):
            try:
                
                with tempfile.NamedTemporaryFile(delete=False, suffix='.xlsx') as tmp:
                    tmp.write(file_content)
                    tmp_path = tmp.name
                
                
                wb = load_workbook(filename=tmp_path, read_only=True, data_only=True)
                result = []
                
                for sheet_name in wb.sheetnames:
                    result.append(f"=== Лист: {sheet_name} ===")
                    sheet = wb[sheet_name]
                    
                    for row in sheet.iter_rows(values_only=True):
                        row_values = [str(cell) if cell is not None else '' for cell in row]
                        result.append('\t'.join(row_values))
                    
                    result.append('')
                
                
                wb.close()
                
                return '\n'.join(result)
                
            except PermissionError as e:
                
                if attempt < max_retries - 1:
                    time.sleep(0.1)
                    continue
                raise
            finally:
                
                if tmp_path and os.path.exists(tmp_path):
                    try:
                        os.remove(tmp_path)
                    except:
                        pass  
        
        return "Ошибка парсинга Excel"
    
    @classmethod
    def _parse_word(cls, file_content: bytes) -> str:
        """Парсинг Word файлов"""
        try:
            from docx import Document
        except ImportError:
            raise ImportError("Установите python-docx: pip install python-docx")
        
        doc = Document(io.BytesIO(file_content))
        result = []
        
        for para in doc.paragraphs:
            if para.text.strip():
                result.append(para.text)
        
        # Таблицы
        for table in doc.tables:
            result.append('\n[Таблица]')
            for row in table.rows:
                row_values = [cell.text for cell in row.cells]
                result.append(' | '.join(row_values))
        
        return '\n'.join(result)
    
    @classmethod
    def _parse_pdf(cls, file_content: bytes) -> str:
        """Парсинг PDF файлов"""
        try:
            import pdfplumber
        except ImportError:
            raise ImportError("Установите pdfplumber: pip install pdfplumber")
        
        result = []
        
        with pdfplumber.open(io.BytesIO(file_content)) as pdf:
            for i, page in enumerate(pdf.pages):
                result.append(f"=== Страница {i+1} ===")
                
                
                text = page.extract_text()
                if text:
                    result.append(text)
                
                
                tables = page.extract_tables()
                for table in tables:
                    result.append('\n[Таблица]')
                    for row in table:
                        result.append(' | '.join(str(cell) for cell in row if cell))
                
                result.append('')
        
        return '\n'.join(result)
    
    @classmethod
    def parse_file(cls, file) -> Tuple[bool, str, str]:
        """
        Парсинг файла
        
        Args:
            file: Django File объект
            
        Returns:
            (success, file_type, content_or_error)
        """
        
        file_size = file.size if hasattr(file, 'size') else len(file.read())
        max_file_size = cls._get_max_file_size()
        
        if file_size > max_file_size:
            return False, 'error', f'Файл слишком большой (макс. {max_file_size // 1024 // 1024}MB)'
        
        
        filename = file.name if hasattr(file, 'name') else 'unknown'
        if not cls.is_supported(filename):
            return False, 'error', f'Неподдерживаемый формат: {Path(filename).suffix}'
        
        file_type = cls.get_file_type(filename)
        
        
        try:
            file_content = file.read()
            
            # Если это bytes
            if isinstance(file_content, bytes):
                
                if file_type in ['excel', 'word', 'pdf', 'powerpoint']:
                    if file_type == 'excel':
                        content = cls._parse_excel(file_content)
                    elif file_type == 'word':
                        content = cls._parse_word(file_content)
                    elif file_type == 'pdf':
                        content = cls._parse_pdf(file_content)
                    else:
                        return False, 'error', f'Формат {file_type} пока не поддерживается'
                else:
                    
                    try:
                        content = file_content.decode('utf-8')
                    except UnicodeDecodeError:
                        try:
                            content = file_content.decode('cp1251')
                        except:
                            return False, 'error', 'Не удалось прочитать файл (не UTF-8)'
            else:
                content = file_content
            
            # Ограничиваем размер
            max_length = cls._get_max_total_length()
            if len(content) > max_length:
                content = content[:max_length] + f'\n\n... (обрезано, показано {max_length} из {len(content)} символов)'
            
            return True, file_type, content
            
        except ImportError as e:
            return False, 'error', f'Требуется библиотека: {str(e)}'
        except Exception as e:
            return False, 'error', f'Ошибка чтения: {str(e)}'
    
    @classmethod
    def format_for_prompt(cls, files_data: List[Dict]) -> str:
        """
        Форматирование файлов для промпта
        
        Args:
            files_data: Список словарей {'name': str, 'type': str, 'content': str}
            
        Returns:
            Отформатированный текст для промпта
        """
        if not files_data:
            return ''
        
        result = ['\n\n=== ADDED FILES ===']
        
        for file_data in files_data:
            result.append(f'\n\nΞ Файл: {file_data["name"]} ({file_data["type"]})')
            result.append(f'```\n{file_data["content"]}\n```')
        
        return '\n'.join(result)
    
    @classmethod
    def validate_files(cls, files: List) -> Tuple[bool, List[Dict]]:
        """
        Валидация списка файлов

        Args:
            files: Список файлов

        Returns:
            (all_valid, [{name, size, type, valid, error}])
        """
        results = []
        total_size = 0
        max_file_size = cls._get_max_file_size()
        max_total_size = cls._get_max_total_size()

        for file in files:
            filename = file.name if hasattr(file, 'name') else 'unknown'
            file_size = file.size if hasattr(file, 'size') else 0
            total_size += file_size

            is_supported = cls.is_supported(filename)
            is_too_large = file_size > max_file_size

            results.append({
                'name': filename,
                'size': file_size,
                'size_mb': round(file_size / 1024 / 1024, 2),
                'type': cls.get_file_type(filename) if is_supported else 'unknown',
                'valid': is_supported and not is_too_large,
                'error': None if is_supported and not is_too_large else (
                    f'Неподдерживаемый формат' if not is_supported else
                    f'Слишком большой (макс. {max_file_size // 1024 // 1024}MB)'
                )
            })

        
        if total_size > max_total_size:
            for r in results:
                if r['valid']:
                    r['valid'] = False
                    r['error'] = f'Превышен общий лимит (макс. {max_total_size // 1024 // 1024}MB)'
        
        return all(r['valid'] for r in results), results
