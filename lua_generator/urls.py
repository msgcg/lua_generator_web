# URL конфигурация проекта

from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from generator import views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('generate/', views.generate_lua, name='generate'),
    path('', include('generator.urls')),
]

# Media файлы (в production лучше использовать CDN или отдельный сервер)
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
