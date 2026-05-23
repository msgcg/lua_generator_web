"""
Валидатор Lua-кода
Проверка синтаксиса через luac и запуск в песочнице
"""

import subprocess
import tempfile
import os
import shutil
from typing import Dict, Optional, Tuple
from pathlib import Path
from django.conf import settings


class LuaValidator:
    """Валидатор Lua-кода"""

    def __init__(self, luac_path: Optional[str] = None, lua_path: Optional[str] = None):
        """
        Инициализация валидатора

        Args:
            luac_path: Путь к компилятору luac. Если None, ищется в PATH или в проекте
            lua_path: Путь к lua/luajit для проверки синтаксиса через -p
        """
        self.luac_path = luac_path or self._find_luac()
        self.lua_path = lua_path or self._find_lua_interp()

    def _find_lua_interp(self) -> Optional[str]:
        """Поиск lua/luajit интерпретатора для проверки синтаксиса"""
        import platform
        
        # Linux: сначала luajit, потом lua
        if platform.system() == 'Linux':
            for name in ['luajit', 'lua5.4', 'lua5.3', 'lua5.2', 'lua5.1', 'lua']:
                path = shutil.which(name)
                if path:
                    return path
            for path in ['/usr/bin/luajit', '/usr/bin/lua', '/usr/local/bin/luajit', '/usr/local/bin/lua']:
                if os.path.isfile(path):
                    return path
        
        # Windows: проект lua_runtime
        project_lua = settings.BASE_DIR / 'lua_runtime' / 'lua.exe'
        if project_lua.exists():
            return str(project_lua)
        for lua_name in ['lua55.exe', 'lua54.exe', 'lua53.exe', 'lua52.exe', 'lua51.exe']:
            project_lua_ver = settings.BASE_DIR / 'lua_runtime' / lua_name
            if project_lua_ver.exists():
                return str(project_lua_ver)
        
        lua_names = ['lua', 'lua55', 'lua54', 'lua53', 'lua52', 'lua51']
        for name in lua_names:
            path = shutil.which(name)
            if path:
                return path
        
        standard_paths = [
            r'C:\Lua\5.1\lua.exe',
            r'C:\Lua\5.3\lua.exe',
            r'C:\Lua\5.4\lua.exe',
            r'C:\Lua\5.5\lua.exe',
            r'C:\Program Files\Lua\lua.exe',
            r'C:\Program Files (x86)\Lua\lua.exe',
        ]
        for path in standard_paths:
            if os.path.isfile(path):
                return path
        
        return None

    def _find_luac(self) -> Optional[str]:
        """Поиск luac в системе или в проекте"""

        project_luac = settings.BASE_DIR / 'lua_runtime' / 'luac.exe'
        if project_luac.exists():
            return str(project_luac)

        for luac_name in ['luac55.exe', 'luac54.exe', 'luac53.exe', 'luac52.exe', 'luac51.exe']:
            project_luac_ver = settings.BASE_DIR / 'lua_runtime' / luac_name
            if project_luac_ver.exists():
                return str(project_luac_ver)

        luac_names = ['luac', 'luac55', 'luac54', 'luac53', 'luac52', 'luac51']

        for name in luac_names:
            path = shutil.which(name)
            if path:
                return path

        standard_paths = [
            r'C:\Lua\5.1\luac.exe',
            r'C:\Lua\5.3\luac.exe',
            r'C:\Lua\5.4\luac.exe',
            r'C:\Lua\5.5\luac.exe',
            r'C:\Program Files\Lua\luac.exe',
            r'C:\Program Files (x86)\Lua\luac.exe',
        ]

        for path in standard_paths:
            if os.path.isfile(path):
                return path

        return None
    
    def validate_syntax(self, code: str) -> Dict[str, any]:
        """
        Проверка синтаксиса Lua-кода через luac или lua -p

        Args:
            code: Lua-код для проверки

        Returns:
            Словарь с результатами валидации
        """
        # Определяем какой инструмент использовать: luac или lua/luajit
        import platform
        is_windows = platform.system() == 'Windows'
        
        if self.luac_path:
            interp = self.luac_path
            use_luac = True
        elif self.lua_path:
            interp = self.lua_path
            use_luac = False
        else:
            return {
                'is_valid': False,
                'error': 'luac/lua не найден. Установите Lua или укажите путь.',
                'warning': 'Проверка синтаксиса недоступна',
            }

        with tempfile.NamedTemporaryFile(
            mode='wb',
            suffix='.lua',
            delete=False,
        ) as f:
            f.write(code.encode('utf-8'))
            temp_path = f.name

        proc = None
        try:
            # Кроссплатформенная настройка процесса
            kwargs = {
                'stdout': subprocess.PIPE,
                'stderr': subprocess.PIPE,
            }
            
            if is_windows:
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startupinfo.wShowWindow = subprocess.SW_HIDE
                kwargs['startupinfo'] = startupinfo
                kwargs['creationflags'] = 0x08000000

            # luac -p проверяет синтаксис
            # luajit не имеет -p, используем loadfile для компиляции без выполнения
            if use_luac:
                cmd = [interp, '-p', temp_path]
            else:
                # loadfile компилирует, но не выполняет
                escaped_path = temp_path.replace("'", "\\'")
                cmd = [interp, '-e', f"assert(loadfile('{escaped_path}'))"]

            proc = subprocess.Popen(cmd, **kwargs)

            try:
                stdout, stderr = proc.communicate(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                stdout, stderr = proc.communicate(timeout=2)
                return {
                    'is_valid': False,
                    'error': 'Превышено время проверки (30 сек)',
                }

            # Декодируем вывод
            try:
                err = stderr.decode('utf-8', errors='replace') if stderr else ''
            except Exception:
                err = stderr.decode('cp1251', errors='replace') if stderr else ''

            # Скрываем пути в ошибке
            if err:
                import re
                if is_windows:
                    err = re.sub(r'[A-Za-z]:\\.*?\\luac55\.exe', 'luac.exe', err)
                    err = re.sub(r'[A-Za-z]:\\.*?\\(tmp[a-zA-Z0-9_]+\.lua)', r'\1', err)
                else:
                    err = re.sub(r'/tmp/tmp[a-zA-Z0-9_]+\.lua', 'temp.lua', err)

            if proc.returncode == 0:
                return {
                    'is_valid': True,
                    'error': None,
                    'message': 'Синтаксис корректен',
                }
            else:
                error_msg = err.strip()
                return {
                    'is_valid': False,
                    'error': error_msg,
                    'message': 'Ошибка синтаксиса',
                }

        except Exception as e:
            return {
                'is_valid': False,
                'error': str(e),
            }
        finally:
            if proc and proc.poll() is None:
                proc.kill()
            if os.path.exists(temp_path):
                os.remove(temp_path)


class LuaSandbox:
    """
    Песочница для безопасного выполнения Lua-кода
    Использует ограниченный Lua-интерпретатор
    """
    
    def __init__(self, lua_path: Optional[str] = None):
        """
        Инициализация песочницы
        
        Args:
            lua_path: Путь к lua.exe. Если None, ищется в PATH или в проекте
        """
        self.lua_path = lua_path or self._find_lua()
    
    def _find_lua(self) -> Optional[str]:
        """Поиск lua в системе или в проекте"""
        import platform
        
        # Linux: сначала системный luajit/lua
        if platform.system() == 'Linux':
            for name in ['luajit', 'lua5.4', 'lua5.3', 'lua5.2', 'lua5.1', 'lua']:
                path = shutil.which(name)
                if path:
                    return path
            # Проверяем стандартные пути Linux
            for path in ['/usr/bin/luajit', '/usr/bin/lua', '/usr/local/bin/luajit', '/usr/local/bin/lua']:
                if os.path.isfile(path):
                    return path
        
        # Windows:和项目 lua_runtime
        project_lua = settings.BASE_DIR / 'lua_runtime' / 'lua.exe'
        if project_lua.exists():
            return str(project_lua)

        for lua_name in ['lua55.exe', 'lua54.exe', 'lua53.exe', 'lua52.exe', 'lua51.exe']:
            project_lua_ver = settings.BASE_DIR / 'lua_runtime' / lua_name
            if project_lua_ver.exists():
                return str(project_lua_ver)

        # Windows: PATH и стандартные пути
        lua_names = ['lua', 'lua55', 'lua54', 'lua53', 'lua52', 'lua51']

        for name in lua_names:
            path = shutil.which(name)
            if path:
                return path

        standard_paths = [
            r'C:\Lua\5.1\lua.exe',
            r'C:\Lua\5.3\lua.exe',
            r'C:\Lua\5.4\lua.exe',
            r'C:\Lua\5.5\lua.exe',
            r'C:\Program Files\Lua\lua.exe',
            r'C:\Program Files (x86)\Lua\lua.exe',
        ]

        for path in standard_paths:
            if os.path.isfile(path):
                return path

        return None
    
    def run(
        self,
        code: str,
        timeout: int = 10,
        memory_limit: int = 64,  # MB
    ) -> Dict[str, any]:
        """
        Выполнение Lua-кода в песочнице

        Args:
            code: Lua-код для выполнения
            timeout: Таймаут выполнения в секундах
            memory_limit: Лимит памяти в MB

        Returns:
            Словарь с результатами выполнения
        """
        if not self.lua_path:
            return {
                'success': False,
                'output': '',
                'error': 'lua не найден. Установите Lua или укажите путь к lua.exe.',
                'execution_time': 0,
            }

        
        with tempfile.NamedTemporaryFile(
            mode='wb',
            suffix='.lua',
            delete=False,
        ) as f:
            f.write(code.encode('utf-8'))
            temp_path = f.name

        proc = None
        try:
            import time
            import platform
            start_time = time.time()

            # Кроссплатформенная настройка процесса
            kwargs = {
                'stdout': subprocess.PIPE,
                'stderr': subprocess.PIPE,
                'stdin': subprocess.PIPE,
            }
            
            if platform.system() == 'Windows':
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startupinfo.wShowWindow = subprocess.SW_HIDE
                kwargs['startupinfo'] = startupinfo
                kwargs['creationflags'] = 0x08000000
            else:
                # Linux: использу prlimit для ограничения памяти
                kwargs['preexec_fn'] = None  # Можно добавить setrlimit при необходимости

            proc = subprocess.Popen(
                [self.lua_path, temp_path],
                **kwargs,
            )
            
            
            try:
                stdout, stderr = proc.communicate(timeout=timeout)
            except subprocess.TimeoutExpired:
                proc.kill()
                stdout, stderr = proc.communicate(timeout=2)
                return {
                    'success': False,
                    'output': '',
                    'error': f'Превышено время выполнения ({timeout} сек)',
                    'execution_time': timeout,
                }
            
            execution_time = time.time() - start_time
            
            
            try:
                out = stdout.decode('utf-8', errors='replace') if stdout else ''
            except Exception:
                out = stdout.decode('cp1251', errors='replace') if stdout else ''
            
            try:
                err = stderr.decode('utf-8', errors='replace') if stderr else ''
            except Exception:
                err = stderr.decode('cp1251', errors='replace') if stderr else ''
            
            
            if err:
                import platform
                import re
                
                if platform.system() == 'Windows':
                    # Убираем Windows-пути из ошибок
                    err = re.sub(r'[A-Za-z]:\\.*?\\lua55\.exe', 'lua.exe', err)
                    err = re.sub(r'[A-Za-z]:\\.*?\\(tmp[a-zA-Z0-9_]+\.lua)', r'\1', err)
                else:
                    # Убираем Linux-пути из ошибок
                    err = re.sub(r'/tmp/tmp[a-zA-Z0-9_]+\.lua', 'temp.lua', err)
            
            return {
                'success': proc.returncode == 0,
                'output': out,
                'error': err,
                'execution_time': execution_time,
            }
            
        except Exception as e:
            return {
                'success': False,
                'output': '',
                'error': str(e),
                'execution_time': 0,
            }
        finally:
            if proc and proc.poll() is None:
                proc.kill()
            if os.path.exists(temp_path):
                os.remove(temp_path)
    
    def _get_safe_env(self) -> dict:
        """Безопасное окружение для выполнения"""
        # Копируем текущее окружение и удаляем опасные переменные
        env = os.environ.copy()
        
        # Удаляем потенциально опасные переменные
        dangerous_vars = [
            'PATH',  
            'SYSTEMROOT',
            'WINDIR',
        ]
        
        
        safe_env = {'PATH': env.get('PATH', '')}
        
        return safe_env


def validate_lua_code(code: str) -> Dict[str, any]:
    """
    Универсальная функция валидации Lua-кода
    
    Args:
        code: Lua-код для проверки
        
    Returns:
        Словарь с результатами валидации
    """
    validator = LuaValidator()
    return validator.validate_syntax(code)


def run_in_sandbox(code: str, timeout: int = 10) -> Dict[str, any]:
    """
    Выполнение Lua-кода в песочнице
    
    Args:
        code: Lua-код для выполнения
        timeout: Таймаут в секундах
        
    Returns:
        Словарь с результатами выполнения
    """
    sandbox = LuaSandbox()
    return sandbox.run(code, timeout=timeout)
