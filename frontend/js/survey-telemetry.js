/**
 * FRAS Survey Telemetry
 * Ghi nhận thầm lặng khi làm khảo sát: mã thiết bị, thời điểm mở form, thời gian thực sự thao tác và
 * vị trí thiết bị (chỉ khi người dùng cho phép). Chỉ để cơ quan quản lý kiểm soát chất lượng khảo sát.
 *
 * Mọi lỗi ở đây đều bị bỏ qua: việc ghi nhận không bao giờ được làm hỏng hay chặn việc nộp phiếu.
 */
(function () {
    const DEVICE_KEY = 'fras_device_id_v1';
    const TICK_MS = 1000;
    const IDLE_LIMIT_MS = 60 * 1000;          // quá 60 giây không thao tác thì ngừng tính giờ
    const GEO_TIMEOUT_MS = 8000;
    const GEO_MAX_AGE_MS = 5 * 60 * 1000;
    const ACTIVITY_EVENTS = ['pointerdown', 'keydown', 'touchstart', 'scroll', 'input'];

    let openedAt = null;      // ISO UTC
    let activeMs = 0;
    let lastActivity = 0;
    let timer = null;
    let geo = null;           // { lat, lng, accuracy }
    let geoPromise = null;

    function newId() {
        try {
            if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
        } catch (e) { /* dùng cách dự phòng bên dưới */ }
        return 'd' + Date.now().toString(36) + Math.random().toString(36).slice(2, 12);
    }

    function getDeviceId() {
        try {
            let id = localStorage.getItem(DEVICE_KEY);
            if (!id) {
                id = newId();
                localStorage.setItem(DEVICE_KEY, id);
            }
            return id;
        } catch (e) {
            return null;
        }
    }

    function markActivity() {
        lastActivity = Date.now();
    }

    function tick() {
        if (document.visibilityState === 'visible' && Date.now() - lastActivity <= IDLE_LIMIT_MS) {
            activeMs += TICK_MS;
        }
    }

    function start() {
        if (timer) return;
        if (!openedAt) openedAt = new Date().toISOString();
        markActivity();
        ACTIVITY_EVENTS.forEach(ev => window.addEventListener(ev, markActivity, { passive: true, capture: true }));
        timer = setInterval(tick, TICK_MS);
    }

    function reset() {
        openedAt = new Date().toISOString();
        activeMs = 0;
        markActivity();
    }

    function serialize() {
        return { openedAt, activeMs: Math.round(activeMs) };
    }

    function restore(saved) {
        if (!saved || typeof saved.openedAt !== 'string') return;
        openedAt = saved.openedAt;
        activeMs = Math.max(0, Number(saved.activeMs) || 0);
    }

    // Xin vị trí thiết bị một lần, không chặn người dùng; từ chối hoặc lỗi thì bỏ qua
    function requestDeviceLocation() {
        if (geoPromise || !('geolocation' in navigator)) return;
        geoPromise = new Promise(resolve => {
            try {
                navigator.geolocation.getCurrentPosition(
                    pos => {
                        geo = { lat: pos.coords.latitude, lng: pos.coords.longitude, accuracy: pos.coords.accuracy };
                        resolve();
                    },
                    () => resolve(),
                    { enableHighAccuracy: false, timeout: GEO_TIMEOUT_MS, maximumAge: GEO_MAX_AGE_MS }
                );
            } catch (e) {
                resolve();
            }
        });
    }

    // Chờ tối đa maxMs cho yêu cầu vị trí đang dở (nếu có), tránh làm chậm việc nộp phiếu
    function waitForLocation(maxMs) {
        if (!geoPromise) return Promise.resolve();
        return Promise.race([geoPromise, new Promise(resolve => setTimeout(resolve, maxMs))]);
    }

    function snapshot() {
        return {
            device_id: getDeviceId(),
            form_opened_at: openedAt,
            active_seconds: Math.round(activeMs / 1000),
            device_lat: geo ? geo.lat : null,
            device_lng: geo ? geo.lng : null,
            device_accuracy: geo ? geo.accuracy : null,
        };
    }

    window.SurveyTelemetry = { start, reset, serialize, restore, requestDeviceLocation, waitForLocation, snapshot };
})();
