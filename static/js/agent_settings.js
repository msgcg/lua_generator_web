/**
 * LuaAI - Настройки агентов
 */

// Загрузка настроек чата с сервера
function loadAgentPrompts() {
    if (!currentChatId) return;


    loadChatSettings();


    loadSystemPrompt();
}


function loadSystemPrompt() {
    fetch('/api/system-prompt/')
        .then(r => r.json())
        .then(data => {
            if (data.success) {
                const el = document.getElementById('systemPrompt');
                if (el) {
                    el.value = data.content || '';
                }
            }
        })
        .catch(err => console.error('[SystemPrompt] Ошибка загрузки:', err));
}


function updateSystemPrompt(value) {
    fetch('/api/system-prompt/', {
        method: 'PUT',
        headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': window.getCsrfToken ? window.getCsrfToken() : window.csrftoken,
        },
        body: JSON.stringify({ content: value }),
    })
        .then(r => r.json())
        .then(data => {
            if (data.success) {
                console.log('[SystemPrompt] Сохранено');
            }
        })
        .catch(err => console.error('[SystemPrompt] Ошибка сохранения:', err));
}


function loadChatSettings() {
    if (!currentChatId) return;

    fetch(`/api/chats/${currentChatId}/settings/`)
        .then(r => r.json())
        .then(data => {
            if (data.success && data.settings) {
                const s = data.settings;


                const tempEl = document.getElementById('temperature');
                const tempVal = document.getElementById('temperatureValue');
                if (tempEl && s.temperature) {
                    tempEl.value = s.temperature;
                    if (tempVal) tempVal.textContent = s.temperature;
                }


                const tokensEl = document.getElementById('maxTokens');
                const tokensVal = document.getElementById('maxTokensValue');
                if (tokensEl && s.max_tokens) {
                    tokensEl.value = s.max_tokens;
                    if (tokensVal) tokensVal.textContent = s.max_tokens;
                }


                const topEl = document.getElementById('topP');
                const topVal = document.getElementById('topPValue');
                if (topEl && s.top_p) {
                    topEl.value = s.top_p;
                    if (topVal) topVal.textContent = s.top_p;
                }


                const modelEl = document.getElementById('modelName');
                if (modelEl && s.model_name) {
                    modelEl.value = s.model_name;
                }
            }
        })
        .catch(err => console.error('[Settings] Ошибка загрузки:', err));
}
