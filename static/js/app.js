/* AGRISMART AI - MAIN JAVASCRIPT */

/* API HANDLER */
async function API(url, opts = {}) {
    opts.headers = {
        'X-Requested-With': 'AgriSmart',
        ...(opts.headers || {})
    };

    if (opts.body && !(opts.body instanceof FormData) && typeof opts.body !== 'string') {
        opts.headers['Content-Type'] = 'application/json';
        opts.body = JSON.stringify(opts.body);
    }

    let response;

    try {
        response = await fetch(url, opts);
    } catch (error) {
        console.error('Network error:', error);
        throw new Error('Unable to connect to the server.');
    }

    if (response.status === 401 && !opts.noRedirect) {
        location.href = '/login';
        throw new Error('Session expired. Please log in again.');
    }

    let data = {};

    try {
        data = await response.json();
    } catch (error) {
        console.error('Invalid JSON response:', error);
    }

    if (!response.ok) {
        const message =
            data.message ||
            data.error ||
            data.banner_en ||
            `Server error: HTTP ${response.status}`;

        const apiError = new Error(message);
        apiError.status = response.status;
        apiError.data = data;

        console.error('API ERROR:', url, response.status, data);

        throw apiError;
    }

    return data;
}


/* TOAST NOTIFICATION */
function toast(msg, type = 'success') {
    let container = document.getElementById('toasts');

    if (!container) {
        container = document.createElement('div');
        container.id = 'toasts';
        container.className = 'toast-container position-fixed bottom-0 end-0 p-3';
        document.body.appendChild(container);
    }

    const element = document.createElement('div');

    element.className = `toast align-items-center text-bg-${type} border-0 show`;

    element.innerHTML = `
        <div class="d-flex">
            <div class="toast-body"></div>
            <button class="btn-close btn-close-white m-auto me-2" aria-label="Close"></button>
        </div>
    `;

    element.querySelector('.toast-body').textContent = msg;

    element.querySelector('.btn-close').onclick = () => {
        element.remove();
    };

    container.appendChild(element);

    setTimeout(() => {
        element.remove();
    }, 5000);
}


/* ERROR HANDLER */
const fail = error => {
    console.error('Application error:', error);
    toast(error.message || t('error'), 'danger');
};


/* HTML ESCAPE */
const esc = s => String(s ?? '').replace(
    /[&<>"']/g,
    c => ({
        '&': '&amp;',
        '<': '&lt;',
        '>': '&gt;',
        '"': '&quot;',
        "'": '&#39;'
    }[c])
);


/* LOGOUT */
async function logout() {
    await API('/api/auth/logout', {
        method: 'POST'
    }).catch(error => {
        console.error('Logout error:', error);
    });

    localStorage.removeItem('lang_synced');
    location.href = '/';
}


/* SELECT DROPDOWN */
function fillSelect(sel, items, { blank = true } = {}) {
    if (!sel) return;

    sel.innerHTML =
        (blank ? `<option value="">${t('select')}</option>` : '') +
        items.map(i =>
            `<option value="${esc(i.v)}">${esc(i.l)}</option>`
        ).join('');
}


/* APPLICATION META */
async function loadMeta() {
    window.META = window.META || await API('/api/meta');
    return window.META;
}


/* CROP NAME */
function cropName(c) {
    return pick(c, 'crop');
}


/* VOICE LANGUAGE */
function speechLang() {
    return LANG() === 'te' ? 'te-IN' : 'en-IN';
}


/* VOICE INPUT */
function startVoice(cb) {
    const Recognition =
        window.SpeechRecognition ||
        window.webkitSpeechRecognition;

    if (!Recognition) {
        toast('Voice input is not supported in this browser. Use Chrome.', 'warning');
        return;
    }

    const recognition = new Recognition();

    recognition.lang = speechLang();
    recognition.interimResults = false;

    recognition.onresult = event => {
        cb(event.results[0][0].transcript);
    };

    recognition.onerror = event => {
        console.error('Voice error:', event.error);
        toast(t('error'), 'warning');
    };

    recognition.start();
}


/* VOICE OUTPUT */
function speak(text) {
    if (!('speechSynthesis' in window)) {
        toast('Voice output is not supported.', 'warning');
        return;
    }

    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = speechLang();

    const voice = speechSynthesis.getVoices().find(v =>
        v.lang.startsWith(LANG() === 'te' ? 'te' : 'en')
    );

    if (!voice && LANG() === 'te') {
        toast('No Telugu voice installed on this device.', 'warning');
    }

    if (voice) {
        utterance.voice = voice;
    }

    speechSynthesis.cancel();
    speechSynthesis.speak(utterance);
}


/* IMAGE UPLOAD PREVIEW */
function bindDrop(zone, input, preview) {
    if (!zone || !input) return;

    zone.onclick = () => input.click();

    input.onchange = () => {
        const file = input.files[0];

        if (file && preview) {
            preview.src = URL.createObjectURL(file);
            preview.classList.remove('d-none');
        }
    };
}


/* GLOBAL ERROR LOGGING */
window.addEventListener('unhandledrejection', event => {
    console.error('Unhandled promise rejection:', event.reason);
});

window.addEventListener('error', event => {
    console.error(
        'JavaScript error:',
        event.message,
        event.filename,
        event.lineno
    );
});