# WSGI конфигурация

import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'lua_generator.settings')
application = get_wsgi_application()
