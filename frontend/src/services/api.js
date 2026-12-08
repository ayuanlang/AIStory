import axios from 'axios';
import { API_URL, BASE_URL, FALLBACK_API_URL } from '../config';
import { entityTokenMatchesName, normalizeEntityToken } from '../lib/entityToken';

// Use API_URL from config which supports production env vars
export const api = axios.create({
  baseURL: API_URL,
  timeout: 600000, // 10 minutes timeout for long LLM generation tasks
});

// Automatically clean up absolute localhost urls from the backend when running in production
api.interceptors.response.use((response) => {
    if (response.data && typeof response.data === 'object') {
        const isProd = typeof window !== 'undefined' && window.location.hostname !== 'localhost' && window.location.hostname !== '127.0.0.1';
        if (isProd) {
            try {
                let str = JSON.stringify(response.data);
                if (str.includes('localhost:') || str.includes('127.0.0.1:')) {
                    // Replace "http://localhost:8000/uploads" with "/uploads", etc.
                    str = str.replace(/https?:\/\/(localhost|127\.0\.0\.1):\d+/g, '');
                    response.data = JSON.parse(str);
                }
            } catch (e) {
                console.warn('Failed to sanitize localhost URLs from response', e);
            }
        }
    }
    return response;
});

const isRenderHost = (hostname) => /\.onrender\.com$/i.test(String(hostname || '').trim());

const isSameOriginRenderApiMiss = (error) => {
    if (typeof window === 'undefined') return false;

    const status = Number(error?.response?.status || 0);
    if (status !== 404) return false;

    const currentHost = String(window.location?.hostname || '').trim();
    if (!isRenderHost(currentHost)) return false;

    const configUrl = String(error?.config?.url || '').trim();
    if (!configUrl.startsWith('/')) return false;

    const configBaseUrl = String(error?.config?.baseURL || '').trim();
    const responseUrl = String(
        error?.request?.responseURL
        || error?.response?.request?.responseURL
        || ''
    ).trim();

    if (configBaseUrl && /^https?:\/\//i.test(configBaseUrl)) {
        try {
            const requestHost = new URL(configBaseUrl, window.location.origin).hostname;
            if (requestHost && requestHost !== currentHost) return false;
        } catch (_) {
            return false;
        }
    }

    if (!responseUrl) {
        return configBaseUrl.startsWith('/') || !configBaseUrl;
    }

    try {
        const parsed = new URL(responseUrl, window.location.origin);
        return parsed.hostname === currentHost && parsed.pathname.startsWith('/api/');
    } catch (_) {
        return false;
    }
};

const shouldRetryWithFallback = (error) => {
    const status = Number(error?.response?.status || 0);
    const code = String(error?.code || '');
    const message = String(error?.message || '').toLowerCase();
    const payload = error?.response?.data;
    const payloadText = typeof payload === 'string' ? payload.toLowerCase() : '';
    const looksLikeProxyHtml500 = status === 500
        && (
            payloadText.includes('<!doctype html')
            || payloadText.includes('<html')
            || payloadText.includes('<pre>internal server error</pre>')
        );

    if (code === 'ERR_NETWORK') return true;
    if (code === 'ERR_INSUFFICIENT_RESOURCES') return false;
    // Only retry on gateway errors (502/504), NOT on 500/503 which are meaningful responses
    if (status === 502 || status === 504) return true;

    // Frontend proxy occasionally returns an HTML 500 page on transient upstream failures.
    // Treat this as retryable so we can recover via in-place retry/fallback host.
    if (looksLikeProxyHtml500) return true;

    if (status === 404 && payloadText.includes('cannot get /api/')) {
        return true;
    }

    if (isSameOriginRenderApiMiss(error)) {
        return true;
    }

    return message.includes('network error');
};

const RETRYABLE_LOGIN_PATHS = ['/login', '/login/access-token'];

const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const getRetryLimit = (config = {}) => {
    if (!isRetryableNetworkRequest(config)) return 0;
    const method = String(config?.method || 'get').trim().toLowerCase();
    if (['get', 'head', 'options'].includes(method)) return 1;
    return 2;
};

const isRetryableNetworkRequest = (config = {}) => {
    const method = String(config?.method || 'get').trim().toLowerCase();
    if (['get', 'head', 'options'].includes(method)) return true;

    const url = String(config?.url || '').trim().toLowerCase();
    if (!url) return false;
    return RETRYABLE_LOGIN_PATHS.some((path) => url.endsWith(path));
};

api.interceptors.response.use(
    (response) => {
        try {
            const method = String(response.config?.method || '').toLowerCase();
            const url = String(response.config?.url || '').toLowerCase();
            
            const isMutation = ['post', 'put', 'patch', 'delete'].includes(method);
            const isRelevantUrl = url.includes('/entities') || url.includes('/shots') || url.includes('/scenes') || url.includes('/episodes') || url.includes('/projects');
            
            let shouldDispatch = isMutation && isRelevantUrl;

            if (!shouldDispatch && method === 'get' && response.data && typeof response.data === 'object' && (url.includes('/tasks/') || url.includes('/jobs/'))) {
                const status = String(response.data.status || response.data.state || '').toLowerCase();
                if (status === 'completed' || status === 'succeeded' || status === 'success') {
                    shouldDispatch = true;
                }
            }

            if (shouldDispatch && typeof window !== 'undefined') {
                window.dispatchEvent(new Event('aistory:workflow_stage_check'));
            }
        } catch(e) {}
        return response;
    },
    async (error) => {
        const originalConfig = error?.config || {};
        if (!shouldRetryWithFallback(error)) {
            return Promise.reject(error);
        }

        const retryLimit = getRetryLimit(originalConfig);
        const retryCount = Number(originalConfig.__networkRetryCount || 0);
        if (retryCount < retryLimit) {
            const nextRetryCount = retryCount + 1;
            await delay(300 * nextRetryCount);
            return api.request({
                ...originalConfig,
                __networkRetryCount: nextRetryCount,
            });
        }

        if (!FALLBACK_API_URL || originalConfig.__fallbackRetried) {
            return Promise.reject(error);
        }

        const retryConfig = {
            ...originalConfig,
            __fallbackRetried: true,
            baseURL: FALLBACK_API_URL,
        };

        return api.request(retryConfig);
    }
);

// Merge duplicate concurrent requests (single-flight) for hot Settings endpoints.
const inFlightRequestMap = new Map();

const buildSingleFlightKey = (prefix, params = null) => {
    if (params === null || params === undefined) return prefix;
    if (typeof params === 'string') return `${prefix}|${params}`;
    try {
        if (Array.isArray(params)) {
            return `${prefix}|${JSON.stringify(params)}`;
        }
        if (typeof params === 'object') {
            const sorted = Object.keys(params)
                .sort((a, b) => a.localeCompare(b))
                .reduce((acc, key) => {
                    acc[key] = params[key];
                    return acc;
                }, {});
            return `${prefix}|${JSON.stringify(sorted)}`;
        }
    } catch (_) {
        // Ignore serialization failures and fall back to prefix-only key.
    }
    return prefix;
};

const runSingleFlight = (key, producer) => {
    const existing = inFlightRequestMap.get(key);
    if (existing) return existing;

    const task = (async () => {
        try {
            return await producer();
        } finally {
            inFlightRequestMap.delete(key);
        }
    })();

    inFlightRequestMap.set(key, task);
    return task;
};

let reviewRoutesUnsupported = false;

const isUnsupportedReviewRouteError = (error) => {
    const status = Number(error?.response?.status || 0);
    const path = String(error?.config?.url || '').trim().toLowerCase();
    const isReviewPath = path.includes('/review_threads') || path.includes('/review_rounds');
    if (!isReviewPath) return false;

    if (status === 404) return true;

    if (status === 503) {
        const detail = String(error?.response?.data?.detail || '').trim().toLowerCase();
        if (detail.includes('project asset review is temporarily unavailable')) {
            return true;
        }
    }

    return false;
};

const markReviewRoutesUnsupported = (error) => {
    if (!isUnsupportedReviewRouteError(error)) return false;
    reviewRoutesUnsupported = true;
    return true;
};

const ensureReviewRoutesAvailable = () => {
    if (!reviewRoutesUnsupported) return;
    const error = new Error('Project review routes are not available on the current backend.');
    error.code = 'REVIEW_ROUTES_UNAVAILABLE';
    throw error;
};

// ── Async LLM task polling utilities ────────────────────────────────────
// Backend LLM endpoints accept ?async=1 and return { task_id, async: true }.
// pollTask() polls GET /tasks/{task_id} until completed or failed.

const LLM_POLL_INTERVAL = 2500;   // ms between polls
const LLM_POLL_TIMEOUT  = 3600000; // 60 min max wait
const LLM_TASK_NOT_FOUND_GRACE_MS = 25000; // tolerate short eventual-consistency lag

const isTaskNotFoundPollingError = (error) => {
        const status = Number(error?.response?.status || 0);
        if (status !== 404) return false;
        const detail = String(error?.response?.data?.detail || '').trim().toLowerCase();
        return detail.includes('task not found');
};

const isResourceExhaustedPollingError = (error) => {
    const code = String(error?.code || '').trim().toUpperCase();
    const message = String(error?.message || '').trim().toLowerCase();
    return code === 'ERR_INSUFFICIENT_RESOURCES'
        || message.includes('err_insufficient_resources')
        || message.includes('insufficient resources');
};

async function pollTask(taskId, {
    interval = LLM_POLL_INTERVAL,
    timeout = LLM_POLL_TIMEOUT,
    baseURL = undefined,
    notFoundGraceMs = LLM_TASK_NOT_FOUND_GRACE_MS,
} = {}) {
    const toStableStatus = (value) => String(value || '').trim().toLowerCase();
    const isCompletedStatus = (value) => {
        const status = toStableStatus(value);
        return status === 'completed' || status === 'success' || status === 'succeeded' || status === 'done' || status === 'finished';
    };
    const isFailedStatus = (value) => {
        const status = toStableStatus(value);
        return status === 'failed' || status === 'error' || status === 'timeout';
    };
    const isCanceledStatus = (value) => {
        const status = toStableStatus(value);
        return status === 'canceled' || status === 'cancelled' || status === 'stopped';
    };

    const startedAt = Date.now();
    let attempts = 0;
  const deadline = Date.now() + timeout;
    let notFoundSince = 0;
  while (Date.now() < deadline) {
                attempts += 1;
        try {
            const reqConfig = {
                ...(baseURL ? { baseURL } : {}),
                // Prevent proxy/browser stale-cache from pinning task status at "running".
                params: { _ts: Date.now() },
                // Per-poll timeout: fail fast and retry instead of blocking on the global 10m axios default.
                timeout: Math.max(15000, Math.min(60000, Number(interval || LLM_POLL_INTERVAL) * 4)),
                skipAuthRedirect: true,
            };
            const res = await api.get(`/tasks/${taskId}`, reqConfig);
            notFoundSince = 0;
            const info = res.data;

            if (!info || typeof info !== 'object') {
const err = new Error('Task polling received an invalid response format (not an object). This could indicate a proxy error or large payload truncation.');
                err.response = { status: 502 }; // Treat as bad gateway to trigger retry below
                throw err;
            }

            const stableStatus = toStableStatus(info.status);
            const hasResult = Object.prototype.hasOwnProperty.call(info, 'result');

            if (isCompletedStatus(stableStatus) || (!stableStatus && hasResult)) {
                return hasResult ? info.result : info;
            }
            if (isFailedStatus(stableStatus)) {
                const err = new Error(info.error || 'Task failed');
                err.errorCode = info.error_code || 500;
                err.isTaskFailure = true;
                err.response = { status: info.error_code || 500, data: { detail: info.error } };
                throw err;
            }
            if (isCanceledStatus(stableStatus)) {
                const err = new Error(info.error || 'Task canceled');
                err.errorCode = info.error_code || 499;
                err.isCanceled = true;
                err.response = { status: info.error_code || 499, data: { detail: info.error || 'Task canceled' } };
                throw err;
            }
            await new Promise(r => setTimeout(r, interval));
        } catch (error) {
            if (error.isTaskFailure || error.isCanceled) {
                throw error;
            }
            if (isResourceExhaustedPollingError(error)) {
                await new Promise(r => setTimeout(r, Math.max(interval * 4, 15000)));
                continue;
            }
            if (isTaskNotFoundPollingError(error)) {
                const now = Date.now();
                if (!notFoundSince) notFoundSince = now;
                if ((now - notFoundSince) <= Math.max(0, Number(notFoundGraceMs || 0))) {
                    await new Promise(r => setTimeout(r, Math.min(interval, 1500)));
                    continue;
                }
            }
            
            // Tolerate network blips or generic 502/503/504 errors during long polling
            const isRetriable = !error?.response || [502, 503, 504, 429].includes(Number(error?.response?.status));
            if (isRetriable) {
                const now = Date.now();
                if (!notFoundSince) notFoundSince = now; // reuse this grace period or add another
// We'll give network errors a generous 360s tolerance window
                if ((now - notFoundSince) <= 360000) {
                    await new Promise(r => setTimeout(r, Math.max(interval, 3000)));
                    continue;
                }
            }

            throw error;
    }
  }
    const elapsedMs = Math.max(0, Date.now() - startedAt);
    throw new Error(`LLM task polling timed out after ${elapsedMs}ms (task_id=${taskId}, attempts=${attempts})`);
}

const waitForAsyncTaskSingleFlight = async (taskId, pollOptions = {}) => {
        const baseURL = String(pollOptions?.baseURL || api.defaults.baseURL || '').trim();
        // One poll loop per task id — do not include timeout/interval in the key (resume vs submit used to fork polls).
        const key = `TASK_POLL:${baseURL}:${taskId}`;
        return runSingleFlight(key, () => pollTask(taskId, pollOptions || {}));
};

export const isAsyncTaskPollInFlight = (taskId, baseURL = api.defaults.baseURL) => {
        const stableTaskId = String(taskId || '').trim();
        if (!stableTaskId) return false;
        const stableBaseURL = String(baseURL || api.defaults.baseURL || '').trim();
        return inFlightRequestMap.has(`TASK_POLL:${stableBaseURL}:${stableTaskId}`);
};

/**
 * Wrapper: POST to an LLM endpoint with ?async=1, then poll for result.
 * Falls back to direct response if backend doesn't return task_id (backward compat).
 */
async function asyncLLMPost(url, data, config = {}) {
  const sep = url.includes('?') ? '&' : '?';
  const res = await api.post(`${url}${sep}async_mode=1`, data, config);
  if (res.data && res.data.task_id && res.data.async) {
        if (typeof config.onTaskCreated === 'function') {
            try {
                config.onTaskCreated(res.data.task_id, { baseURL: res?.config?.baseURL || api.defaults.baseURL });
            } catch (_) {
                // Ignore callback errors to avoid breaking normal request flow.
            }
        }
        const submitBaseURL = res?.config?.baseURL || api.defaults.baseURL;
        return await waitForAsyncTaskSingleFlight(res.data.task_id, {
            ...(config.pollOptions || {}),
            // Keep polling on the same backend host that created the task.
            baseURL: (config.pollOptions && config.pollOptions.baseURL) || submitBaseURL,
        });
  }
  return res.data;
}

export const waitForAsyncTask = async (taskId, pollOptions = {}) => {
    if (!taskId) throw new Error('Missing taskId');
    return await waitForAsyncTaskSingleFlight(taskId, pollOptions || {});
};

export const stopAsyncTask = async (taskId) => {
    if (!taskId) throw new Error('Missing taskId');
    const response = await api.post(`/tasks/${taskId}/cancel`);
    return response.data;
};

export const deleteMontageResult = async (projectId, url) => {
    if (!projectId) throw new Error('Missing projectId');
    if (!url) throw new Error('Missing montage url');
    const response = await api.delete(`/projects/${projectId}/montage`, {
        data: { url },
    });
    return response.data;
};

const VIDEO_JOB_TIMEOUT_MS_DEFAULT = (() => {
    const parsed = Number(import.meta?.env?.VITE_VIDEO_JOB_TIMEOUT_MS || 15 * 60 * 1000);
    if (!Number.isFinite(parsed) || parsed <= 0) {
        return 15 * 60 * 1000;
    }
    return Math.min(15 * 60 * 1000, Math.max(60 * 1000, parsed));
})();

// Client → backend /generate/{image|video}/submit only (not job poll / callback wait).
const MEDIA_SUBMIT_TIMEOUT_MS = (() => {
    const parsed = Number(import.meta?.env?.VITE_MEDIA_SUBMIT_TIMEOUT_MS || 120000);
    if (!Number.isFinite(parsed) || parsed <= 0) {
        return 120000;
    }
    return Math.max(15000, Math.min(180000, Math.floor(parsed)));
})();

const IMAGE_STATUS_MAX_CONCURRENT = (() => {
    const parsed = Number(import.meta?.env?.VITE_IMAGE_STATUS_MAX_CONCURRENT || 2);
    if (!Number.isFinite(parsed)) return 2;
    return Math.max(1, Math.min(4, Math.floor(parsed)));
})();

let imageStatusInFlight = 0;
const imageStatusWaitQueue = [];
const imageStatusSingleFlight = new Map();

const acquireImageStatusSlot = async () => {
    if (imageStatusInFlight < IMAGE_STATUS_MAX_CONCURRENT) {
        imageStatusInFlight += 1;
        return;
    }
    await new Promise((resolve) => {
        imageStatusWaitQueue.push(resolve);
    });
    imageStatusInFlight += 1;
};

const releaseImageStatusSlot = () => {
    imageStatusInFlight = Math.max(0, imageStatusInFlight - 1);
    const next = imageStatusWaitQueue.shift();
    if (typeof next === 'function') {
        next();
    }
};

const fetchImageJobStatusLimited = async (jobId, { baseURL } = {}) => {
    const stableJobId = String(jobId || '').trim();
    if (!stableJobId) {
        throw new Error('Missing image job id');
    }

    const singleFlightKey = `${String(baseURL || '')}::${stableJobId}`;
    const existing = imageStatusSingleFlight.get(singleFlightKey);
    if (existing) {
        return existing;
    }

    const pending = (async () => {
        await acquireImageStatusSlot();
        try {
            const response = await api.get(
                `/generate/image/jobs/${stableJobId}`,
                buildNoCachePollConfig(baseURL)
            );
            return response?.data || {};
        } finally {
            releaseImageStatusSlot();
        }
    })();

    imageStatusSingleFlight.set(singleFlightKey, pending);
    try {
        return await pending;
    } finally {
        imageStatusSingleFlight.delete(singleFlightKey);
    }
};

const VIDEO_STATUS_MAX_CONCURRENT = (() => {
    const parsed = Number(import.meta?.env?.VITE_VIDEO_STATUS_MAX_CONCURRENT || 2);
    if (!Number.isFinite(parsed)) return 2;
    return Math.max(1, Math.min(4, Math.floor(parsed)));
})();

let videoStatusInFlight = 0;
const videoStatusWaitQueue = [];
const videoStatusSingleFlight = new Map();

const acquireVideoStatusSlot = async () => {
    if (videoStatusInFlight < VIDEO_STATUS_MAX_CONCURRENT) {
        videoStatusInFlight += 1;
        return;
    }
    await new Promise((resolve) => {
        videoStatusWaitQueue.push(resolve);
    });
    videoStatusInFlight += 1;
};

const releaseVideoStatusSlot = () => {
    videoStatusInFlight = Math.max(0, videoStatusInFlight - 1);
    const next = videoStatusWaitQueue.shift();
    if (typeof next === 'function') {
        next();
    }
};

const fetchVideoJobStatusLimited = async (jobId, { baseURL } = {}) => {
    const stableJobId = String(jobId || '').trim();
    if (!stableJobId) {
        throw new Error('Missing video job id');
    }

    const singleFlightKey = `${String(baseURL || '')}::${stableJobId}`;
    const existing = videoStatusSingleFlight.get(singleFlightKey);
    if (existing) {
        return existing;
    }

    const pending = (async () => {
        await acquireVideoStatusSlot();
        try {
            const response = await api.get(
                `/generate/video/jobs/${stableJobId}`,
                buildNoCachePollConfig(baseURL)
            );
            return response?.data || {};
        } finally {
            releaseVideoStatusSlot();
        }
    })();

    videoStatusSingleFlight.set(singleFlightKey, pending);
    try {
        return await pending;
    } finally {
        videoStatusSingleFlight.delete(singleFlightKey);
    }
};

const normalizeVideoJobTimeoutMs = (value) => {
    const parsed = Number(value);
    if (!Number.isFinite(parsed) || parsed <= 0) {
        return VIDEO_JOB_TIMEOUT_MS_DEFAULT;
    }
    return Math.min(15 * 60 * 1000, Math.max(60 * 1000, parsed));
};

const buildApiErrorMessage = (error) => {
    const extractMessageFromPayload = (payload) => {
        if (payload == null) return '';

        if (typeof payload === 'string') {
            const trimmed = payload.trim();
            if (!trimmed) return '';
            try {
                const parsed = JSON.parse(trimmed);
                return extractMessageFromPayload(parsed) || trimmed;
            } catch {
                return trimmed;
            }
        }

        if (Array.isArray(payload)) {
            const joined = payload
                .map((item) => extractMessageFromPayload(item))
                .filter(Boolean)
                .join('; ');
            return joined;
        }

        if (typeof payload !== 'object') {
            return String(payload || '').trim();
        }

        if (Array.isArray(payload.detail)) {
            const joined = payload.detail
                .map((item) => {
                    if (!item) return '';
                    if (typeof item === 'string') return item;
                    const loc = Array.isArray(item.loc) ? item.loc.join('.') : '';
                    const msg = item.msg || item.message || '';
                    return loc ? `${loc}: ${msg}` : msg;
                })
                .filter(Boolean)
                .join('; ');
            if (joined) return joined;
        }

        const candidates = [
            payload.detail,
            payload.message,
            payload.error,
            payload.reason,
            payload.msg,
            payload.description,
        ];

        for (const candidate of candidates) {
            const text = extractMessageFromPayload(candidate);
            if (text) return text;
        }

        return '';
    };

    const responseData = error?.response?.data;
    const extractedFromResponse = extractMessageFromPayload(responseData);
    if (extractedFromResponse) {
        return extractedFromResponse;
    }

    const detail = responseData?.detail;

    if (Array.isArray(detail)) {
        const joined = detail
            .map((item) => {
                if (!item) return '';
                if (typeof item === 'string') return item;
                const loc = Array.isArray(item.loc) ? item.loc.join('.') : '';
                const msg = item.msg || item.message || '';
                return loc ? `${loc}: ${msg}` : msg;
            })
            .filter(Boolean)
            .join('; ');
        if (joined) return joined;
    }

    if (typeof detail === 'string' && detail.trim()) {
        return detail.trim();
    }

    if (detail && typeof detail === 'object') {
        const fallback = detail.message || detail.error || detail.reason;
        if (typeof fallback === 'string' && fallback.trim()) return fallback.trim();
        try {
            return JSON.stringify(detail);
        } catch {
            // no-op
        }
    }

    if (typeof responseData === 'string' && responseData.trim()) {
        return responseData.trim();
    }

    if (responseData && typeof responseData === 'object') {
        const fallback = responseData.message || responseData.error || responseData.reason;
        if (typeof fallback === 'string' && fallback.trim()) return fallback.trim();
    }

    if (error?.code === 'ECONNABORTED') {
        return 'Request timeout. Please try again.';
    }

    const rawResponseText = error?.request?.responseText;
    const extractedFromRawResponse = extractMessageFromPayload(rawResponseText);
    if (extractedFromRawResponse) {
        return extractedFromRawResponse;
    }

    if (!error?.response) {
        return 'Network error. Please check your connection and backend service.';
    }

    return error?.message || 'Request failed';
};

const summarizePromptDebug = (debugPayload) => {
    if (!debugPayload || typeof debugPayload !== 'object') return '';

    const segments = [];
    const alias = String(debugPayload.alias || '').trim();
    if (alias) {
        segments.push(`alias=${alias}`);
    }

    const candidates = Array.isArray(debugPayload.candidates) ? debugPayload.candidates : [];
    if (candidates.length > 0) {
        const compactCandidates = candidates.map((candidate) => {
            const ref = String(candidate?.ref || '').trim() || '(empty)';
            const type = String(candidate?.type || '').trim() || 'unknown';
            if (type === 'skill') {
                const directExists = candidate?.direct_exists ? 'direct:yes' : 'direct:no';
                const registryFound = candidate?.registry_skill_found ? 'registry:yes' : 'registry:no';
                return `${ref} [${type}, ${directExists}, ${registryFound}]`;
            }
            const exists = candidate?.exists ? 'exists:yes' : 'exists:no';
            return `${ref} [${type}, ${exists}]`;
        });
        segments.push(`candidates=${compactCandidates.join('; ')}`);
    }

    return segments.join(' | ');
};

const IMAGE_SUBMIT_IDEMPOTENCY_WINDOW_MS = 30 * 1000;
const imageSubmitIdempotencyCache = new Map();
const VIDEO_SUBMIT_IDEMPOTENCY_WINDOW_MS = 30 * 1000;
const videoSubmitIdempotencyCache = new Map();

const normalizeRefImageValue = (value) => {
    if (Array.isArray(value)) {
        return value
            .map((item) => String(item || '').trim())
            .filter(Boolean);
    }
    const raw = String(value || '').trim();
    return raw ? [raw] : [];
};

const buildImageSubmitSignature = (payload) => {
    const signatureSource = {
        prompt: String(payload?.prompt || '').trim(),
        negative_prompt: String(payload?.negative_prompt || '').trim(),
        provider: String(payload?.provider || '').trim(),
        model: String(payload?.model || '').trim(),
        seed: payload?.seed ?? null,
        cfg: payload?.cfg ?? null,
        mode: payload?.mode ?? null,
        ref_image_url: normalizeRefImageValue(payload?.ref_image_url),
        project_id: payload?.project_id ?? null,
        shot_id: payload?.shot_id ?? null,
        shot_number: payload?.shot_number ?? null,
        shot_name: payload?.shot_name ?? null,
        entity_id: payload?.entity_id ?? null,
        entity_name: payload?.entity_name ?? null,
        subject_name: payload?.subject_name ?? null,
        subject_type: payload?.subject_type ?? null,
        entity_type: payload?.entity_type ?? null,
        asset_type: payload?.asset_type ?? null,
    };
    return JSON.stringify(signatureSource);
};

const getOrCreateImageSubmitIdempotencyKey = (payload, explicitKey = null) => {
    const custom = String(explicitKey || '').trim();
    if (custom) return custom;

    const now = Date.now();
    for (const [signature, info] of imageSubmitIdempotencyCache.entries()) {
        if (!info || (now - Number(info.createdAt || 0)) > IMAGE_SUBMIT_IDEMPOTENCY_WINDOW_MS) {
            imageSubmitIdempotencyCache.delete(signature);
        }
    }

    const signature = buildImageSubmitSignature(payload);
    const cached = imageSubmitIdempotencyCache.get(signature);
    if (cached && (now - Number(cached.createdAt || 0)) <= IMAGE_SUBMIT_IDEMPOTENCY_WINDOW_MS) {
        return cached.key;
    }

    const key = `img-${now}-${Math.random().toString(36).slice(2, 12)}`;
    imageSubmitIdempotencyCache.set(signature, {
        key,
        createdAt: now,
    });
    return key;
};

const buildVideoSubmitSignature = (payload) => {
    const source = { ...(payload || {}) };
    delete source.callback_url;
    delete source.callbackUrl;
    delete source.callBackUrl;
    return JSON.stringify(source);
};

const getOrCreateVideoSubmitIdempotencyKey = (payload, explicitKey = null) => {
    const custom = String(explicitKey || '').trim();
    if (custom) return custom;

    const now = Date.now();
    for (const [signature, info] of videoSubmitIdempotencyCache.entries()) {
        if (!info || (now - Number(info.createdAt || 0)) > VIDEO_SUBMIT_IDEMPOTENCY_WINDOW_MS) {
            videoSubmitIdempotencyCache.delete(signature);
        }
    }

    const signature = buildVideoSubmitSignature(payload);
    const cached = videoSubmitIdempotencyCache.get(signature);
    if (cached && (now - Number(cached.createdAt || 0)) <= VIDEO_SUBMIT_IDEMPOTENCY_WINDOW_MS) {
        return cached.key;
    }

    const key = `vid-${now}-${Math.random().toString(36).slice(2, 12)}`;
    videoSubmitIdempotencyCache.set(signature, {
        key,
        createdAt: now,
    });
    return key;
};

// Add a request interceptor to include the token
api.interceptors.request.use(
    (config) => {
        const token = localStorage.getItem('token');
        if (token) {
            config.headers.Authorization = `Bearer ${token}`;
        }
        return config;
    },
    (error) => {
        return Promise.reject(error);
    }
);

let authRedirectInFlight = false;

// Add a response interceptor to handle 401 errors
api.interceptors.response.use(
    (response) => response,
    (error) => {
        const normalizedMessage = buildApiErrorMessage(error);
        if (normalizedMessage) {
            error.message = normalizedMessage;
            error.userMessage = normalizedMessage;
            error.detail = normalizedMessage;
        }

        if (error.response) {
            if (error.response.status === 401) {
                const requestUrl = String(error.config?.url || '');
                const skipAuthRedirect = Boolean(error.config?.skipAuthRedirect)
                    || /\/batch\/status$/.test(requestUrl)
                    || requestUrl.includes('/generate/jobs/pool')
                    || requestUrl.includes('/cost_estimation')
                    || requestUrl.includes('/admin/maintenance-status');
                if (!skipAuthRedirect && localStorage.getItem('token')) {
                    localStorage.removeItem('token');
                    window.dispatchEvent(new Event('AUTH_LOGOUT'));
                    if (
                        typeof window !== 'undefined'
                        && !window.location.pathname.startsWith('/auth')
                        && !authRedirectInFlight
                    ) {
                        authRedirectInFlight = true;
                        window.location.replace('/auth');
                    }
                }
            } else if (
                error.response.status === 402
                || (
                    error.response.status === 422
                    && /insufficient[_\s-]?credits|积分不足|个人积分不足|组积分不足/i.test(String(normalizedMessage || ''))
                    && !/供应商/.test(String(normalizedMessage || ''))
                )
            ) {
                // User credit miss: 402 from billing, or a 422 that wrapped 积分不足 (e.g. scene orchestration).
                window.dispatchEvent(new Event('SHOW_RECHARGE_MODAL'));
            }
        }
        return Promise.reject(error);
    }
);

export const sendAgentCommand = async (query, context = {}, history = []) => {
    return await asyncLLMPost('/agent/command', {
        query,
        context,
        history
    });
};

export const sendSystemManagementAgentCommand = async (query, context = {}, history = []) => {
    return await asyncLLMPost('/agent/system-management/command', {
        query,
        context,
        history,
    });
};

// ── SSE Streaming Agent Commands ────────────────────────────────────────

/**
 * Stream an agent command via SSE (Server-Sent Events).
 * @param {string} url - API path (e.g. '/agent/command/stream')
 * @param {object} body - Request body {query, context, history}
 * @param {object} callbacks - { onToken(text,event), onPhase(phase,message,event), onToolStart, onToolResult, onDone(result), onError(msg), onEvent(event), signal }
 * @returns {Promise<object>} The final "done" payload
 */
async function streamSSE(url, body, callbacks = {}) {
    const token = localStorage.getItem('token');
    const baseURL = api.defaults.baseURL || '';
    const fullURL = `${baseURL}${url}`;

    const response = await fetch(fullURL, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify(body),
        signal: callbacks.signal,
    });

    if (!response.ok) {
        let detail = `HTTP ${response.status}`;
        try {
            const errJson = await response.json();
            detail = errJson.detail || detail;
        } catch (_) { /* ignore */ }
        const err = new Error(detail);
        err.response = { status: response.status, data: { detail } };
        throw err;
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';
    let finalResult = null;
    let streamError = null;

    while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop(); // keep incomplete line in buffer

        let currentEventType = 'message';
        for (const line of lines) {
            if (line.startsWith('event:')) {
                currentEventType = line.slice(6).trim();
                continue;
            }
            if (line.startsWith('data:')) {
                const dataStr = line.slice(5).trim();
                if (!dataStr) continue;
                try {
                    const event = JSON.parse(dataStr);
                    const type = event.type || currentEventType;
                    if (typeof callbacks.onEvent === 'function') {
                        try { callbacks.onEvent(event); } catch (_) { /* ignore */ }
                    }

                    if (type === 'token' && callbacks.onToken) {
                        callbacks.onToken(event.content || '', event);
                    } else if (type === 'phase' && callbacks.onPhase) {
                        callbacks.onPhase(event.phase || '', event.message || '', event);
                    } else if (type === 'tool_start' && callbacks.onToolStart) {
                        callbacks.onToolStart(event.tool, event.parameters, event);
                    } else if (type === 'tool_result' && callbacks.onToolResult) {
                        callbacks.onToolResult(event.tool, event.status, event.result, event);
                    } else if (type === 'done') {
                        finalResult = event;
                        if (callbacks.onDone) callbacks.onDone(event);
                    } else if (type === 'error') {
                        streamError = event.message || 'Unknown error';
                        if (callbacks.onError) callbacks.onError(streamError, event);
                    }
                } catch (_) { /* ignore malformed JSON */ }
            }
            if (line === '') {
                currentEventType = 'message'; // reset after blank line
            }
        }
    }

    if (streamError && !finalResult) {
        const err = new Error(streamError);
        err.isStreamError = true;
        throw err;
    }

    return finalResult || {};
}

export const streamAgentCommand = async (query, context = {}, history = [], callbacks = {}) => {
    return await streamSSE('/agent/command/stream', { query, context, history }, callbacks);
};

export const streamSystemManagementAgentCommand = async (query, context = {}, history = [], callbacks = {}) => {
    return await streamSSE('/agent/system-management/command/stream', { query, context, history }, callbacks);
};

export const streamAnalyzeScene = async (payload, callbacks = {}) => {
    return await streamSSE('/analyze_scene/stream', payload, callbacks);
};


export const fetchProjects = async (skip = 0, limit = 100, options = {}) => {
    const params = { skip, limit };
    if (options?.summary) params.summary = 1;
    const response = await api.get('/projects/', { params });
    return response.data;
}

export const fetchProjectCardCovers = async ({ ids = [], promoIds = [] } = {}) => {
    const params = {};
    const storyIds = (Array.isArray(ids) ? ids : []).filter((id) => Number(id) > 0);
    const promoIdList = (Array.isArray(promoIds) ? promoIds : []).filter((id) => Number(id) > 0);
    if (storyIds.length) params.ids = storyIds.join(',');
    if (promoIdList.length) params.promo_ids = promoIdList.join(',');
    if (!params.ids && !params.promo_ids) return { items: [] };
    const response = await api.get('/projects/card_covers', { params });
    return response.data;
}

export const createProject = async (data) => {
    const response = await api.post('/projects/', data);
    return response.data;
}

export const fetchProjectShares = async (projectId) => {
    const response = await api.get(`/projects/${projectId}/shares`);
    return response.data;
}

export const createProjectShare = async (projectId, target_user, options = {}) => {
    const response = await api.post(`/projects/${projectId}/shares`, {
        target_user,
        role: options?.role,
        permissions: options?.permissions,
    });
    return response.data;
}

export const deleteProjectShare = async (projectId, sharedUserId) => {
    const response = await api.delete(`/projects/${projectId}/shares/${sharedUserId}`);
    return response.data;
}

export const fetchProjectReviewThreads = async (projectId) => {
    if (reviewRoutesUnsupported) return [];
    try {
        const response = await api.get(`/projects/${projectId}/review_threads`);
        return response.data;
    } catch (error) {
        if (markReviewRoutesUnsupported(error)) return [];
        throw error;
    }
}

export const fetchReviewInboxThreads = async () => {
    if (reviewRoutesUnsupported) return [];
    try {
        const response = await api.get('/projects/review_threads/inbox');
        return response.data;
    } catch (error) {
        if (markReviewRoutesUnsupported(error)) return [];
        throw error;
    }
}

export const fetchReviewOutboxThreads = async () => {
    if (reviewRoutesUnsupported) return [];
    try {
        const response = await api.get('/projects/review_threads/outbox');
        return response.data;
    } catch (error) {
        if (markReviewRoutesUnsupported(error)) return [];
        throw error;
    }
}

export const createProjectReviewThread = async (projectId, payload) => {
    ensureReviewRoutesAvailable();
    const response = await api.post(`/projects/${projectId}/review_threads`, payload || {});
    return response.data;
}

export const fetchReviewThread = async (threadId) => {
    ensureReviewRoutesAvailable();
    const response = await api.get(`/review_threads/${threadId}`);
    return response.data;
}

export const markReviewThreadRead = async (threadId) => {
    ensureReviewRoutesAvailable();
    const response = await api.post(`/review_threads/${threadId}/read`, { read: true });
    return response.data;
}

export const updateReviewThreadStatus = async (threadId, status) => {
    ensureReviewRoutesAvailable();
    const response = await api.patch(`/review_threads/${threadId}/status`, { status });
    return response.data;
}

export const fetchReviewThreadRounds = async (threadId) => {
    ensureReviewRoutesAvailable();
    const response = await api.get(`/review_threads/${threadId}/rounds`);
    return response.data;
}

export const createReviewThreadRound = async (threadId, payload) => {
    ensureReviewRoutesAvailable();
    const response = await api.post(`/review_threads/${threadId}/rounds`, payload || {});
    return response.data;
}

export const fetchReviewRoundMessages = async (roundId) => {
    ensureReviewRoutesAvailable();
    const response = await api.get(`/review_rounds/${roundId}/messages`);
    return response.data;
}

export const createReviewRoundMessage = async (roundId, payload) => {
    ensureReviewRoutesAvailable();
    const response = await api.post(`/review_rounds/${roundId}/messages`, payload || {});
    return response.data;
}


export const reportPromptSecurityIncident = async (payload = {}) => {
    try {
        const response = await api.post('/script_analysis/prompt_security_incident', payload || {}, {
            skipAuthRedirect: true,
            timeout: 15000,
        });
        return response.data;
    } catch (error) {
        return {
            ok: false,
            recorded: false,
            error: error?.response?.data?.detail || error?.message || String(error),
        };
    }
}

export const recordSystemLogAction = async (payload = {}) => {
    try {
        const response = await api.post('/system_logs/actions', payload || {});
        return response.data;
    } catch (error) {
        return {
            ok: false,
            error: error?.response?.data?.detail || error?.message || String(error),
        };
    }
}

export const persistUiSystemLogs = async (payload = {}) => {
    try {
        const response = await api.post('/system_logs/ui', payload || {}, {
            skipAuthRedirect: true,
            timeout: 15000,
        });
        return response.data;
    } catch (error) {
        return {
            ok: false,
            written: 0,
            error: error?.response?.data?.detail || error?.message || String(error),
        };
    }
}

export const fetchUiSystemLogs = async (limit = 100) => {
    try {
        const response = await api.get('/system_logs/ui', {
            params: { limit: Math.max(1, Math.min(Number(limit) || 100, 100)) },
            skipAuthRedirect: true,
            timeout: 15000,
        });
        return response.data;
    } catch (error) {
        return {
            ok: false,
            entries: [],
            error: error?.response?.data?.detail || error?.message || String(error),
        };
    }
}

export const runScriptAnalysisAiDiagnosis = async (payload = {}) => {
    return await asyncLLMPost('/script_analysis/ai_diagnosis', payload || {}, {
        timeout: 180000,
    });
}

export const fetchProject = async (id) => {
    const response = await api.get(`/projects/${id}`);
    return response.data;
}

/** Superuser-only: load a project by id for temporary read-only viewing on project cards. */
export const peekProjectAsSuperuser = async (id) => {
    const response = await api.get(`/projects/${id}/superuser-peek`);
    return response.data;
}

export const updateProject = async (id, data) => {
    const response = await api.put(`/projects/${id}`, data);
    return response.data;
}

export const exportProjectBackup = async (projectId) => {
    const response = await api.get(`/projects/${projectId}/backup_export`);
    return response.data;
}

export const importProjectBackup = async (payload) => {
    const response = await api.post(`/projects/import_backup`, payload || {});
    return response.data;
}

export const generateProjectStoryGlobal = async (projectId, payload, config = {}) => {
    const fnName = 'script_analysis';
    const sysReq = {
        ...payload,
        function_name: fnName,
        system_api_id: resolveScriptAnalysisSystemApiId(fnName, payload?.system_api_id),
    };
    return await asyncLLMPost(`/projects/${projectId}/story_generator/global`, sysReq, config);
}

const withScriptAnalysisApiPayload = (payload = {}) => {
    const fnName = 'script_analysis';
    return {
        ...payload,
        function_name: fnName,
        system_api_id: resolveScriptAnalysisSystemApiId(fnName, payload?.system_api_id),
    };
};

export const analyzeProjectNovel = async (projectId, payload) => {
    return await asyncLLMPost(`/projects/${projectId}/story_generator/analyze_novel`, withScriptAnalysisApiPayload(payload));
}

export const structureProjectCreativeInput = async (projectId, payload, config = {}) => {
    return await asyncLLMPost(`/projects/${projectId}/story_generator/structure_creative_input`, withScriptAnalysisApiPayload(payload), config);
}

export const fetchTrendingAiShortDramas = async (projectId, payload = {}) => {
    return await asyncLLMPost(`/projects/${projectId}/story_generator/trending_ai_short_dramas`, withScriptAnalysisApiPayload(payload));
}

export const fetchIndustryAnalysisAiShortDramas = async (projectId, payload = {}) => {
    return await asyncLLMPost(`/projects/${projectId}/story_generator/industry_analysis_ai_short_dramas`, withScriptAnalysisApiPayload(payload));
}

export const listMarketIntelReports = async (projectId, params = {}) => {
    const response = await api.get(`/projects/${projectId}/market_intel/reports`, { params });
    return response.data;
}

export const getMarketIntelReport = async (projectId, reportId) => {
    const response = await api.get(`/projects/${projectId}/market_intel/reports/${reportId}`);
    return response.data;
}

export const fetchPromoProjects = async (skip = 0, limit = 100, options = {}) => {
    const params = { skip, limit };
    if (options?.summary) params.summary = 1;
    const response = await api.get(`/promo-projects/`, { params });
    return response.data;
};

export const createPromoProject = async (data) => {
    const payload = { ...(data || {}), kind: 'promo' };
    try {
        const response = await api.post('/promo-projects', payload);
        return response.data;
    } catch (error) {
        const status = Number(error?.response?.status || 0);
        if (status === 404 || status === 405) {
            const fallback = await api.post('/projects/', payload);
            if (fallback?.data?.kind === 'promo') return fallback.data;
            const createdId = Number(fallback?.data?.id || 0);
            if (createdId > 0) {
                try { await api.delete(`/projects/${createdId}`); } catch (_) { /* ignore rollback */ }
            }
            throw Object.assign(new Error('宣传片接口尚未加载，请重启后端调试后再创建'), {
                response: { data: { detail: '宣传片接口尚未加载，请重启后端调试后再创建' } },
            });
        }
        throw error;
    }
};

export const fetchPromoProject = async (id) => {
    const response = await api.get(`/promo-projects/${id}`);
    return response.data;
};

export const updatePromoProject = async (id, data) => {
    const response = await api.put(`/promo-projects/${id}`, data || {});
    return response.data;
};

export const deletePromoProject = async (id) => {
    const response = await api.delete(`/promo-projects/${id}`);
    return response.data;
};

export const fetchPromoEnterprises = async (params = {}) => {
    const response = await api.get(`/promo-enterprises/`, { params });
    return response.data;
};

export const createPromoEnterprise = async (data) => {
    const response = await api.post(`/promo-enterprises/`, data || {});
    return response.data;
};

export const updatePromoEnterprise = async (id, data) => {
    const response = await api.put(`/promo-enterprises/${id}`, data || {});
    return response.data;
};

export const deletePromoEnterprise = async (id) => {
    const response = await api.delete(`/promo-enterprises/${id}`);
    return response.data;
};

export const fetchPromoBrands = async (params = {}) => {
    const response = await api.get(`/promo-brands/`, { params });
    return response.data;
};

export const createPromoBrand = async (data) => {
    const response = await api.post(`/promo-brands/`, data || {});
    return response.data;
};

export const updatePromoBrand = async (id, data) => {
    const response = await api.put(`/promo-brands/${id}`, data || {});
    return response.data;
};

export const deletePromoBrand = async (id) => {
    const response = await api.delete(`/promo-brands/${id}`);
    return response.data;
};

export const fetchPromoCatalogAssets = async (params = {}) => {
    const response = await api.get(`/promo-catalog-assets/`, { params });
    return response.data;
};

export const createPromoCatalogAsset = async (data) => {
    const response = await api.post(`/promo-catalog-assets/`, data || {});
    return response.data;
};

export const updatePromoCatalogAsset = async (id, data) => {
    const response = await api.put(`/promo-catalog-assets/${id}`, data || {});
    return response.data;
};

export const deletePromoCatalogAsset = async (id) => {
    const response = await api.delete(`/promo-catalog-assets/${id}`);
    return response.data;
};

export const analyzePromoCatalogAsset = async (id, payload = {}) => {
    return await asyncLLMPost(`/promo-catalog-assets/${id}/analyze`, withScriptAnalysisApiPayload(payload || {}));
};

export const fetchPromoProducts = async (params = {}) => {
    const response = await api.get(`/promo-products/`, { params });
    return response.data;
};

export const createPromoProduct = async (data) => {
    const response = await api.post(`/promo-products/`, data || {});
    return response.data;
};

export const updatePromoProduct = async (id, data) => {
    const response = await api.put(`/promo-products/${id}`, data || {});
    return response.data;
};

export const deletePromoProduct = async (id) => {
    const response = await api.delete(`/promo-products/${id}`);
    return response.data;
};

export const generatePromoProjectPlanner = async (projectId, payload) => {
    return await asyncLLMPost(`/promo-projects/${projectId}/planner/generate`, withScriptAnalysisApiPayload(payload));
};

export const analyzePromoProjectAsset = async (projectId, payload) => {
    return await asyncLLMPost(`/promo-projects/${projectId}/planner/analyze-asset`, withScriptAnalysisApiPayload(payload || {}));
};

export const generatePromoProjectScript = async (projectId, payload) => {
    return await asyncLLMPost(`/promo-projects/${projectId}/scripts/generate`, withScriptAnalysisApiPayload(payload || {}));
};

export const fetchPromoProjectScript = async (projectId) => {
    const response = await api.get(`/promo-projects/${projectId}/script`);
    return response.data;
};

export const ensurePromoProjectScript = async (projectId) => {
    const response = await api.post(`/promo-projects/${projectId}/script/ensure`);
    return response.data;
};

export const savePromoProjectScript = async (projectId, payload) => {
    const response = await api.put(`/promo-projects/${projectId}/script`, payload || {});
    return response.data;
};

export const savePromoProjectPlannerInput = async (projectId, payload) => {
    const response = await api.put(`/promo-projects/${projectId}/planner/input`, payload || {});
    return response.data;
};

export const savePromoProjectPlannerResult = async (projectId, payload) => {
    const response = await api.put(`/promo-projects/${projectId}/planner/result`, payload || {});
    return response.data;
};

export const generateProjectPromoPlanner = generatePromoProjectPlanner;
export const saveProjectPromoPlannerInput = savePromoProjectPlannerInput;
export const saveProjectPromoPlannerResult = savePromoProjectPlannerResult;

export const saveProjectStoryGeneratorGlobalInput = async (projectId, payload) => {
    const response = await api.put(`/projects/${projectId}/story_generator/global/input`, payload);
    return response.data;
}

export const exportProjectStoryGlobalPackage = async (projectId) => {
    const response = await api.get(`/projects/${projectId}/story_generator/global/export`);
    return response.data;
}

export const importProjectStoryGlobalPackage = async (projectId, payload) => {
    const response = await api.put(`/projects/${projectId}/story_generator/global/import`, payload);
    return response.data;
}

const sanitizeEpisodePayload = (episode) => {
    if (!episode || typeof episode !== 'object') return episode;
    return {
        ...episode,
        episode_info: {},
    };
};

// Episodes
export const fetchEpisodes = async (projectId) => {
    const response = await api.get(`/projects/${projectId}/episodes`);
    const rows = Array.isArray(response.data) ? response.data : [];
    return rows.map(sanitizeEpisodePayload);
}

export const fetchEpisode = async (episodeId, options = {}) => {
    const view = String(options?.view || '').trim();
    const response = await api.get(`/episodes/${episodeId}`, {
        params: view ? { view } : undefined,
    });
    const ext = response.data;
    if (ext.script_content === null) ext.script_content = "";
    return sanitizeEpisodePayload(ext);
}

export const createEpisode = async (projectId, data) => {
    const payload = { ...(data || {}) };
    delete payload.episode_info;
    const response = await api.post(`/projects/${projectId}/episodes`, payload);
    return sanitizeEpisodePayload(response.data);
}

export const updateEpisode = async (episodeId, data) => {
    const payload = { ...(data || {}) };
    delete payload.episode_info;
    const response = await api.put(`/episodes/${episodeId}`, payload);
    return sanitizeEpisodePayload(response.data);
}

export const updateEpisodeSegments = async (episodeId, segments) => {
    const response = await api.put(`/episodes/${episodeId}/segments`, segments);
    return response.data;
}

export const deleteEpisode = async (episodeId) => {
    const response = await api.delete(`/episodes/${episodeId}`);
    return response.data;
}

// Scenes
export const fetchScenes = async (episodeId, params = {}) => {
    const key = buildSingleFlightKey('GET:/episodes/scenes', { episodeId, params });
    return runSingleFlight(key, async () => {
        const response = await api.get(`/episodes/${episodeId}/scenes`, { params });
        return response.data;
    });
}

export const createScene = async (episodeId, data) => {
    const response = await api.post(`/episodes/${episodeId}/scenes`, data);
    return response.data;
}

export const batchUpsertScenes = async (episodeId, scenes, options = {}) => {
    const payload = {
        scenes: Array.isArray(scenes) ? scenes : [],
        recompute_cost: options?.recomputeCost !== false,
        // Default true: do not overwrite scenes that already exist in the workspace.
        skip_existing: options?.skipExisting !== false,
    };
    const response = await api.post(`/episodes/${episodeId}/scenes/batch_upsert`, payload);
    return response.data;
}

export const purgeEpisodeScenes = async (episodeId, options = {}) => {
    const payload = {
        clear_progress: options?.clearProgress !== false,
    };
    const response = await api.post(`/episodes/${episodeId}/scenes/purge`, payload);
    return response.data;
}

export const updateScene = async (sceneId, data) => {
    const response = await api.put(`/scenes/${sceneId}`, data);
    return response.data;
}

export const deleteScene = async (sceneId) => {
    const response = await api.delete(`/scenes/${sceneId}`);
    return response.data;
}

export const regenerateScene = async (sceneId, payload) => {
    return await asyncLLMPost(`/scenes/${sceneId}/regenerate`, payload || {});
}

// Shots
export const fetchEpisodeShots = async (episodeId, params = {}) => {
    const response = await api.get(`/episodes/${episodeId}/shots`, { params });
    return response.data;
}

const parseDownloadFilenameFromDisposition = (headerValue, fallbackName) => {
    const rawHeader = String(headerValue || '').trim();
    if (!rawHeader) return fallbackName;

    const utf8Match = rawHeader.match(/filename\*\s*=\s*UTF-8''([^;]+)/i);
    if (utf8Match?.[1]) {
        try {
            return decodeURIComponent(utf8Match[1]);
        } catch {
            return utf8Match[1];
        }
    }

    const plainMatch = rawHeader.match(/filename\s*=\s*"([^"]+)"|filename\s*=\s*([^;]+)/i);
    const rawName = String(plainMatch?.[1] || plainMatch?.[2] || '').trim();
    return rawName || fallbackName;
};

export const downloadEpisodeShotVideosZip = async (episodeId, fallbackName = null) => {
    const response = await api.get(`/episodes/${episodeId}/shots/download-zip`, {
        responseType: 'blob',
    });
    const disposition = response.headers?.['content-disposition'] || response.headers?.['Content-Disposition'];
    const filename = parseDownloadFilenameFromDisposition(
        disposition,
        fallbackName || `episode_${episodeId}_shot_videos.zip`
    );
    const blob = response.data instanceof Blob
        ? response.data
        : new Blob([response.data], { type: 'application/zip' });
    const objectUrl = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = objectUrl;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
    document.body.removeChild(anchor);
    URL.revokeObjectURL(objectUrl);
    return {
        filename,
        count: Number(response.headers?.['x-aistory-download-count'] || 0),
        failures: Number(response.headers?.['x-aistory-download-failures'] || 0),
    };
};

export const fetchShot = async (shotId) => {
    const response = await api.get(`/shots/${shotId}`);
    return response.data;
}

export const fetchShots = async (sceneId) => {
    const response = await api.get(`/scenes/${sceneId}/shots`);
    return response.data;
}

export const createShot = async (sceneId, data) => {
    const response = await api.post(`/scenes/${sceneId}/shots`, data);
    return response.data;
}

export const batchCreateShots = async (episodeId, items, options = {}) => {
    const payload = {
        items: Array.isArray(items) ? items : [],
        recompute_cost: options?.recomputeCost === true,
    };
    const response = await api.post(`/episodes/${episodeId}/shots/batch_create`, payload);
    return response.data;
}

export const updateShot = async (shotId, data) => {
    const response = await api.put(`/shots/${shotId}`, data);
    return response.data;
}

export const deleteShot = async (shotId) => {
    const response = await api.delete(`/shots/${shotId}`);
    return response.data;
}

export const fetchSceneShotsPrompt = async (sceneId) => {
    const response = await api.get(`/scenes/${sceneId}/ai_prompt_preview`);
    return response.data;
}

const enrichSceneShotsPayload = (promptData = null) => {
    const enrichedPromptData = promptData ? { ...promptData } : {};
    enrichedPromptData.function_name = 'script_analysis';
    enrichedPromptData.system_api_id = Number(localStorage.getItem('func_api_script_analysis')) || null;
    const apiContextStr = localStorage.getItem('__function_api_context');
    if (apiContextStr) {
        try {
            const ctx = JSON.parse(apiContextStr);
            if (ctx['script_analysis'] && ctx['script_analysis'].system_api_id) {
                enrichedPromptData.system_api_id = ctx['script_analysis'].system_api_id;
            }
        } catch (e) {
            console.warn('[API] enrichSceneShotsPayload: Failed to parse function API context', e);
        }
    }
    return enrichedPromptData;
};

export const streamGenerateSceneShots = async (sceneId, promptData = null, callbacks = {}) => {
    const enrichedPromptData = enrichSceneShotsPayload(promptData);
    try {
        const doneEvent = await streamSSE(
            `/scenes/${sceneId}/ai_generate_shots/stream`,
            enrichedPromptData,
            callbacks,
        );
        return doneEvent?.result || doneEvent || {};
    } catch (error) {
        console.error('[API] streamGenerateSceneShots failed', {
            sceneId,
            status: error?.response?.status,
            detail: error?.response?.data?.detail,
            message: error?.message,
        });
        throw error;
    }
};

export const generateSceneShots = async (sceneId, promptData = null, runtimeHooks = {}) => {
    const enrichedPromptData = enrichSceneShotsPayload(promptData);
    const preferStream = runtimeHooks?.stream !== false;
    const hasStreamCallbacks = Boolean(
        runtimeHooks?.onToken
        || runtimeHooks?.onPhase
        || runtimeHooks?.onEvent
        || runtimeHooks?.onToolStart
        || runtimeHooks?.onToolResult
    );

    // Interactive UI path: continuous Agent SSE delivery.
    if (preferStream && (hasStreamCallbacks || runtimeHooks?.forceStream)) {
        try {
            return await streamGenerateSceneShots(sceneId, enrichedPromptData, {
                onToken: runtimeHooks?.onToken,
                onPhase: runtimeHooks?.onPhase,
                onToolStart: runtimeHooks?.onToolStart,
                onToolResult: runtimeHooks?.onToolResult,
                onEvent: runtimeHooks?.onEvent,
                onDone: runtimeHooks?.onDone,
                onError: runtimeHooks?.onError,
                signal: runtimeHooks?.signal,
            });
        } catch (error) {
            if (runtimeHooks?.fallbackAsync === false) throw error;
            console.warn('[API] streamGenerateSceneShots failed; falling back to async poll', error?.message || error);
        }
    }

    try {
        return await asyncLLMPost(`/scenes/${sceneId}/ai_generate_shots`, enrichedPromptData, {
            onTaskCreated: runtimeHooks?.onTaskCreated,
            pollOptions: runtimeHooks?.pollOptions,
        });
    } catch (error) {
        console.error('[API] generateSceneShots failed', {
            sceneId,
            status: error?.response?.status,
            detail: error?.response?.data?.detail,
            responseData: error?.response?.data,
            message: error?.message,
        });
        throw error;
    }
}

export const regenerateSceneShots = async (sceneId, payload = null, runtimeHooks = {}) => {
    payload = payload || {};
    payload.function_name = 'script_analysis';
    payload.system_api_id = Number(localStorage.getItem('func_api_script_analysis')) || null;
    try {
        const enrichedPayload = payload ? { ...payload } : {};
        enrichedPayload.function_name = 'script_analysis';
        if (!enrichedPayload.system_api_id) {
            enrichedPayload.system_api_id = Number(localStorage.getItem('func_api_script_analysis')) || null;
        }
        const apiContextStr = localStorage.getItem('__function_api_context');
        if (apiContextStr) {
            try {
                const ctx = JSON.parse(apiContextStr);
                if (ctx['script_analysis'] && ctx['script_analysis'].system_api_id) {
                    enrichedPayload.system_api_id = ctx['script_analysis'].system_api_id;
                }
            } catch (e) {
                console.warn('[API] regenerateSceneShots: Failed to parse function API context', e);
            }
        }

        return await asyncLLMPost(`/scenes/${sceneId}/ai_regenerate_shots`, enrichedPayload, {
            onTaskCreated: runtimeHooks?.onTaskCreated,
            pollOptions: runtimeHooks?.pollOptions,
        });
    } catch (error) {
        console.error('[API] regenerateSceneShots failed', {
            sceneId,
            status: error?.response?.status,
            detail: error?.response?.data?.detail,
            responseData: error?.response?.data,
            message: error?.message,
        });
        throw error;
    }
}

export const checkShotDerivedSubjects = async (sceneId, shotId) => {
    const response = await api.post(`/scenes/${sceneId}/shots/${shotId}/derived_subject_check`);
    return response.data;
}

export const regenerateShotDerivedSubject = async (sceneId, shotId) => {
    return await asyncLLMPost(`/scenes/${sceneId}/shots/${shotId}/regenerate_derived_subject`, {
        function_name: 'script_analysis',
        system_api_id: Number(localStorage.getItem('func_api_script_analysis')) || null,
    });
}

export const getSceneLatestAIResult = async (sceneId) => {
    const response = await api.get(`/scenes/${sceneId}/latest_ai_result`);
    return response.data;
}

export const updateSceneLatestAIResult = async (sceneId, content) => {
    const response = await api.put(`/scenes/${sceneId}/latest_ai_result`, { content });
    return response.data;
}

export const applySceneAIResult = async (sceneId, data = null) => {
    // data is optional { content: [] } to override stored
    const response = await api.post(`/scenes/${sceneId}/apply_ai_result`, data);
    return response.data;
}

// Episode Character Canon
export const generateEpisodeCharacterProfile = async (episodeId, payload) => {
    return await asyncLLMPost(`/episodes/${episodeId}/character_profiles/generate`, payload);
}

// Project Character Canon (Overview)
export const generateProjectCharacterProfile = async (projectId, payload) => {
    return await asyncLLMPost(`/projects/${projectId}/character_profiles/generate`, withScriptAnalysisApiPayload(payload));
}

// Project Character Canon draft input persistence (no LLM call)
export const saveProjectCharacterCanonInput = async (projectId, payload) => {
    const response = await api.put(`/projects/${projectId}/character_canon/input`, payload);
    return response.data;
}

export const saveProjectCharacterCanonCategories = async (projectId, payload) => {
    const response = await api.put(`/projects/${projectId}/character_canon/categories`, payload);
    return response.data;
}

export const fetchEpisodeCharacterProfiles = async (episodeId) => {
    const response = await api.get(`/episodes/${episodeId}/character_profiles`);
    return response.data;
}

export const fetchProjectCharacterProfiles = async (projectId) => {
    const response = await api.get(`/projects/${projectId}/character_profiles`);
    return response.data;
}

export const updateEpisodeCharacterProfiles = async (episodeId, character_profiles) => {
    const response = await api.put(`/episodes/${episodeId}/character_profiles`, { character_profiles });
    return response.data;
}

export const updateProjectCharacterProfiles = async (projectId, character_profiles) => {
    const response = await api.put(`/projects/${projectId}/character_profiles`, { character_profiles });
    return response.data;
}

export const generateEpisodeScenes = async (episodeId, payload) => {
    return await asyncLLMPost(`/episodes/${episodeId}/script_generator/scenes`, payload);
}

// Project Script Generator (Episodes -> Script drafts)
export const generateProjectEpisodeScripts = async (projectId, payload) => {
    return await asyncLLMPost(
        `/projects/${projectId}/script_generator/episodes/scripts`,
        withScriptAnalysisApiPayload(payload),
        { pollOptions: { timeout: 30 * 60 * 1000 } }
    );
}

export const getProjectEpisodeScriptsStatus = async (projectId) => {
    const response = await api.get(`/projects/${projectId}/script_generator/episodes/scripts/status`);
    return response.data;
}

export const stopProjectEpisodeScripts = async (projectId) => {
    const response = await api.post(`/projects/${projectId}/script_generator/episodes/scripts/stop`);
    return response.data;
}

export const startSceneAiShotsBatch = async (episodeId, payload = {}) => {
const enrichedPayload = { ...payload };
    enrichedPayload.function_name = 'script_analysis';
    if (!enrichedPayload.system_api_id) {
        enrichedPayload.system_api_id = Number(localStorage.getItem('func_api_script_analysis')) || null;
    }
    const apiContextStr = localStorage.getItem('__function_api_context');
    if (apiContextStr) {
        try {
            const ctx = JSON.parse(apiContextStr);
            if (ctx['script_analysis'] && ctx['script_analysis'].system_api_id) {
                enrichedPayload.system_api_id = ctx['script_analysis'].system_api_id;
            }
        } catch (e) {
            console.warn('[API] startSceneAiShotsBatch: Failed to parse function API context', e);
        }
    }

    const response = await api.post(`/episodes/${episodeId}/scenes/ai_shots/batch/start`, enrichedPayload);
    return response.data;
}

export const getSceneAiShotsBatchStatus = async (episodeId) => {
    const response = await api.get(`/episodes/${episodeId}/scenes/ai_shots/batch/status`, {
        skipAuthRedirect: true,
    });
    return response.data;
}

export const stopSceneAiShotsBatch = async (episodeId) => {
    const response = await api.post(`/episodes/${episodeId}/scenes/ai_shots/batch/stop`);
    return response.data;
}

export const startEpisodeScenesGeneration = async (episodeId, payload) => {
    const response = await api.post(`/episodes/${episodeId}/script_generator/scenes/start`, payload);
    return response.data;
}

export const getEpisodeScenesGenerationStatus = async (episodeId) => {
    const response = await api.get(`/episodes/${episodeId}/script_generator/scenes/status`);
    return response.data;
}

export const stopEpisodeScenesGeneration = async (episodeId) => {
    const response = await api.post(`/episodes/${episodeId}/script_generator/scenes/stop`);
    return response.data;
}

export const startShotMediaBatch = async (episodeId, payload) => {
    const response = await api.post(`/episodes/${episodeId}/shots/batch-media/start`, payload);
    return response.data;
}

export const getShotMediaBatchStatus = async (episodeId) => {
    const response = await api.get(`/episodes/${episodeId}/shots/batch-media/status`);
    return response.data;
}

export const stopShotMediaBatch = async (episodeId) => {
    const response = await api.post(`/episodes/${episodeId}/shots/batch-media/stop`);
    return response.data;
}

// Entities
export const fetchEntities = async (projectId, typeOrOptions = null, options = {}) => {
    let type = null;
    let extraParams = {};

    if (typeOrOptions && typeof typeOrOptions === 'object' && !Array.isArray(typeOrOptions)) {
        extraParams = { ...typeOrOptions };
    } else {
        type = typeOrOptions;
        extraParams = options && typeof options === 'object' ? { ...options } : {};
    }

    const params = {
        ...extraParams,
        ...(type ? { type } : {}),
    };
    const key = buildSingleFlightKey('GET:/projects/entities', { projectId, params });
    return runSingleFlight(key, async () => {
        const response = await api.get(`/projects/${projectId}/entities`, { params });
        return response.data;
    });
}

export const batchSupplementMissingEntities = async (projectId, payload) => {
    const response = await api.post(`/projects/${projectId}/batch_supplement_missing_entities`, payload || {});
    return response.data;
};

const normalizeAnchorDescriptionForApi = (value) => {
    if (value == null) return value;
    if (Array.isArray(value)) {
        return value
            .flatMap((item) => (Array.isArray(item) ? item : [item]))
            .map((item) => String(item || '').trim())
            .filter(Boolean)
            .join(', ');
    }
    if (typeof value === 'string') return value;
    return String(value);
};

const withNormalizedEntityPayload = (data) => {
    if (!data || typeof data !== 'object' || !('anchor_description' in data)) return data;
    return {
        ...data,
        anchor_description: normalizeAnchorDescriptionForApi(data.anchor_description),
    };
};

export const createEntity = async (projectId, data) => {
    const response = await api.post(`/projects/${projectId}/entities`, withNormalizedEntityPayload(data));
    return response.data;
}

export const cloneEntityWithLLM = async (projectId, entityId, payload) => {
    const response = await api.post(`/projects/${projectId}/entities/${entityId}/clone_with_llm`, payload);
    return response.data;
}

export const updateEntity = async (entityId, data) => {
    const response = await api.put(`/entities/${entityId}`, withNormalizedEntityPayload(data));
    return response.data;
}

export const generateEnvironmentLayout = async (entityId, options = {}) => {
    const response = await api.post(`/entities/${entityId}/layout`, null, {
        signal: options?.signal,
    });
    return response.data;
}

export const ensureEnvironmentLayoutLine = async (entityId) => {
    const response = await api.post(`/entities/${entityId}/layout/line`);
    return response.data;
}

export const adjustEnvironmentCamera = async (entityId, instruction, options = {}) => {
    const response = await api.post(`/entities/${entityId}/layout/camera`, {
        instruction: String(instruction || ''),
    }, {
        signal: options?.signal,
    });
    return response.data;
}

export const deleteEntity = async (entityId) => {
    const response = await api.delete(`/entities/${entityId}`);
    return response.data;
}

export const deleteAllEntities = async (projectId, episodeId, subjectType = null) => {
    const params = {};
    if (subjectType) {
        params.subject_type = subjectType;
    }
    const response = await api.delete(`/projects/${projectId}/episodes/${episodeId}/entities`, { params });
    return response.data;
}


// Generation
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

const AUTO_DOWNLOAD_PREF_KEY_PREFIX = 'aistory.autoDownloadLocal';
const DRAFT_MODE_PREF_KEY_PREFIX = 'aistory.draftMode';
const PROMPT_SUBMIT_LANG_PREF_KEY_PREFIX = 'aistory.promptSubmitLang';
const USER_PREFERENCES_CACHE_KEY_PREFIX = 'aistory.userPreferences';

const DEFAULT_USER_PREFERENCES = {
    prompt_submit_language: 'en',
    auto_download_local: false,
    draft_mode: false,
    generation: {},
    advanced_model: {
        temperature: 0.7,
        seed: null,
        cfg: null,
        reasoning_effort: 'high',
    },
};

const decodeJwtPayload = (token) => {
    try {
        const parts = String(token || '').split('.');
        if (parts.length < 2) return null;
        const base64Url = parts[1].replace(/-/g, '+').replace(/_/g, '/');
        const padded = base64Url.padEnd(Math.ceil(base64Url.length / 4) * 4, '=');
        return JSON.parse(atob(padded));
    } catch {
        return null;
    }
};

const resolveCurrentUserStorageScope = () => {
    const token = localStorage.getItem('token');
    if (!token) return 'anonymous';
    const payload = decodeJwtPayload(token);
    const rawUser = payload?.sub ?? payload?.user_id ?? payload?.id ?? payload?.email ?? payload?.username;
    const scope = String(rawUser || '').trim();
    return scope || 'anonymous';
};

const autoDownloadPreferenceStorageKey = () => `${AUTO_DOWNLOAD_PREF_KEY_PREFIX}:${resolveCurrentUserStorageScope()}`;
const draftModePreferenceStorageKey = () => `${DRAFT_MODE_PREF_KEY_PREFIX}:${resolveCurrentUserStorageScope()}`;
const promptSubmitLanguageStorageKey = () => `${PROMPT_SUBMIT_LANG_PREF_KEY_PREFIX}:${resolveCurrentUserStorageScope()}`;
const userPreferencesStorageKey = () => `${USER_PREFERENCES_CACHE_KEY_PREFIX}:${resolveCurrentUserStorageScope()}`;

const normalizeReasoningEffort = (value) => {
    const raw = String(value || '').trim().toLowerCase();
    return ['low', 'medium', 'high'].includes(raw) ? raw : 'high';
};

export const normalizeUserPreferences = (value) => {
    const raw = value && typeof value === 'object' ? value : {};
    const generation = raw.generation && typeof raw.generation === 'object' ? raw.generation : {};
    const advanced = raw.advanced_model && typeof raw.advanced_model === 'object' ? raw.advanced_model : {};
    const temperatureNum = Number(advanced.temperature);
    const cfgNum = Number(advanced.cfg);
    const seedNum = Number(advanced.seed);

    return {
        prompt_submit_language: normalizePromptSubmitLanguagePreference(raw.prompt_submit_language),
        auto_download_local: !!raw.auto_download_local,
        draft_mode: !!raw.draft_mode,
        generation,
        advanced_model: {
            temperature: Number.isFinite(temperatureNum) ? Math.max(0, Math.min(2, temperatureNum)) : 0.7,
            seed: Number.isFinite(seedNum) && seedNum > 0 ? Math.trunc(seedNum) : null,
            cfg: Number.isFinite(cfgNum) && cfgNum > 0 ? cfgNum : null,
            reasoning_effort: normalizeReasoningEffort(advanced.reasoning_effort),
        },
    };
};

export const getCachedUserPreferences = () => {
    try {
        const raw = localStorage.getItem(userPreferencesStorageKey());
        if (!raw) return null;
        return normalizeUserPreferences(JSON.parse(raw));
    } catch {
        return null;
    }
};

const setCachedUserPreferences = (next) => {
    try {
        const normalized = normalizeUserPreferences(next);
        localStorage.setItem(userPreferencesStorageKey(), JSON.stringify(normalized));
        return normalized;
    } catch {
        return normalizeUserPreferences(next);
    }
};

export const getUserPreferences = async () => {
    const response = await api.get('/settings/preferences');
    const data = { ...(response?.data || {}) };
    // Migrate legacy local-only draft_mode (set before backend supported the field).
    try {
        const draftRaw = localStorage.getItem(draftModePreferenceStorageKey());
        if (draftRaw === '1' && !data.draft_mode) {
            data.draft_mode = true;
            void api.put('/settings/preferences', { draft_mode: true }).catch(() => {});
        }
    } catch {
        // ignore
    }
    return setCachedUserPreferences(data);
};

export const getHomepageShareLink = async () => {
    const response = await api.get('/settings/homepage-share-link');
    return response?.data || {};
};

export const updateUserPreferences = async (payload = {}) => {
    const response = await api.put('/settings/preferences', payload || {});
    return setCachedUserPreferences(response?.data || {});
};

export const normalizePromptSubmitLanguagePreference = (value) => {
    const raw = String(value || '').trim().toLowerCase();
    if (raw === 'auto') return 'auto';
    if (raw === 'cn' || raw === 'zh' || raw === 'zh-cn') return 'cn';
    return 'en';
};

export const getDraftModePreference = () => {
    // Prefer the dedicated key so Settings toggles take effect immediately,
    // and legacy local-only values are not masked by a cache default of false.
    try {
        const raw = localStorage.getItem(draftModePreferenceStorageKey());
        if (raw === '1') return true;
        if (raw === '0') return false;
    } catch {
        // ignore
    }
    const cached = getCachedUserPreferences();
    if (cached && typeof cached.draft_mode === 'boolean') {
        return cached.draft_mode;
    }
    return false;
};

export const setDraftModePreference = (enabled) => {
    try {
        localStorage.setItem(draftModePreferenceStorageKey(), enabled ? '1' : '0');
        const current = getCachedUserPreferences() || DEFAULT_USER_PREFERENCES;
        setCachedUserPreferences({
            ...current,
            draft_mode: !!enabled,
        });
    } catch {
        // ignore storage failures
    }
};

export const getAutoDownloadLocalPreference = () => {
    const cached = getCachedUserPreferences();
    if (cached && typeof cached.auto_download_local === 'boolean') {
        return cached.auto_download_local;
    }
    try {
        const raw = localStorage.getItem(autoDownloadPreferenceStorageKey());
        if (raw === '1') return true;
        if (raw === '0') return false;
    } catch {
        // ignore
    }
    return null;
};

export const setAutoDownloadLocalPreference = (enabled) => {
    try {
        localStorage.setItem(autoDownloadPreferenceStorageKey(), enabled ? '1' : '0');
        const current = getCachedUserPreferences() || DEFAULT_USER_PREFERENCES;
        setCachedUserPreferences({
            ...current,
            auto_download_local: !!enabled,
        });
    } catch {
        // ignore storage failures
    }
};

export const getPromptSubmitLanguagePreference = () => {
    const cached = getCachedUserPreferences();
    if (cached && cached.prompt_submit_language) {
        return normalizePromptSubmitLanguagePreference(cached.prompt_submit_language);
    }
    try {
        const raw = localStorage.getItem(promptSubmitLanguageStorageKey());
        if (!raw) return 'en';
        return normalizePromptSubmitLanguagePreference(raw);
    } catch {
        return 'en';
    }
};

export const setPromptSubmitLanguagePreference = (value) => {
    try {
        const normalized = normalizePromptSubmitLanguagePreference(value);
        localStorage.setItem(promptSubmitLanguageStorageKey(), normalized);
        const current = getCachedUserPreferences() || DEFAULT_USER_PREFERENCES;
        setCachedUserPreferences({
            ...current,
            prompt_submit_language: normalized,
        });
    } catch {
        // ignore storage failures
    }
};

export const resolvePromptSubmitLanguage = (uiLang = 'en', preference = null) => {
    const normalized = normalizePromptSubmitLanguagePreference(
        preference == null ? getPromptSubmitLanguagePreference() : preference
    );
    if (normalized === 'cn' || normalized === 'en') return normalized;
    return String(uiLang || '').toLowerCase().startsWith('zh') ? 'cn' : 'en';
};

const shouldAutoDownloadByUserSetting = () => {
    const explicitUserPref = getAutoDownloadLocalPreference();
    if (explicitUserPref !== null) {
        return explicitUserPref;
    }
    try {
        const raw = localStorage.getItem('generationConfig');
        if (!raw) return false;
        const parsed = JSON.parse(raw);
        if (parsed && Object.prototype.hasOwnProperty.call(parsed, 'autoDownloadLocal')) {
            return !!parsed.autoDownloadLocal;
        }
    } catch {
        // ignore parsing issues and fallback to default disabled behavior
    }
    return false;
};

const shouldAutoDownloadForRequest = (options = {}) => {
    if (Object.prototype.hasOwnProperty.call(options || {}, 'auto_download_local')) {
        return options?.auto_download_local !== false;
    }
    return shouldAutoDownloadByUserSetting();
};

const resolveMediaDownloadUrl = (url) => {
    const raw = String(url || '').trim();
    if (!raw) return '';
    if (raw.startsWith('blob:') || raw.startsWith('data:')) return raw;
    if (/^https?:\/\//i.test(raw)) return raw;

    let normalizedPath = raw;
    if (!normalizedPath.includes('/') && /^[A-Za-z0-9_.-]+$/.test(normalizedPath)) {
        normalizedPath = `/uploads/${normalizedPath}`;
    }

    if (normalizedPath.startsWith('/')) {
        const prefix = String(BASE_URL || '').trim();
        if (prefix) {
            return `${prefix}${normalizedPath}`;
        }
        return `${window.location.origin}${normalizedPath}`;
    }
    return normalizedPath;
};

const inferFilenameFromUrl = (url, fallbackName) => {
    try {
        const pathname = new URL(url).pathname || '';
        const name = pathname.split('/').pop();
        if (name && name.includes('.')) return name;
    } catch {
        // ignore
    }
    return fallbackName;
};

export const downloadMediaToLocal = async (url, fallbackName) => {
    const downloadUrl = resolveMediaDownloadUrl(url);
    if (!downloadUrl) return;
    const response = await fetch(downloadUrl, { credentials: 'include' });
    if (!response.ok) {
        throw new Error(`Download failed: ${response.status}`);
    }
    const blob = await response.blob();
    const objectUrl = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = objectUrl;
    a.download = inferFilenameFromUrl(downloadUrl, fallbackName);
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(objectUrl);
};

const isTransientPollingError = (error) => {
    const status = Number(error?.response?.status || 0);
    // 404 means the task no longer exists, DO NOT treat as transient
    if (status === 404) return false;
    // 408 Timeout, 409 Conflict, 429 Too Many Requests -> Transient
    if (status === 408 || status === 409 || status === 429) return true;
    if (status >= 500 && status < 600) return true;
    const code = String(error?.code || '').toUpperCase();
    if (code === 'ECONNABORTED' || code === 'ERR_NETWORK') return true;
    const msg = String(error?.message || '').toLowerCase();
    return msg.includes('network error') || msg.includes('failed to fetch');
};

const buildNoCachePollConfig = (baseURL) => ({
    ...(baseURL ? { baseURL } : {}),
    params: { _ts: Date.now() },
    headers: {
        'Cache-Control': 'no-cache, no-store, max-age=0',
        Pragma: 'no-cache',
    },
});

const normalizeGenerationResult = (payload) => {
    const root = (payload && typeof payload === 'object') ? payload : {};
    const nested = (root.result && typeof root.result === 'object') ? root.result : {};
    const url = [
        nested?.url,
        nested?.image_url,
        nested?.imageUrl,
        nested?.video_url,
        nested?.videoUrl,
        nested?.generated_url,
        root?.url,
        root?.image_url,
        root?.imageUrl,
        root?.video_url,
        root?.videoUrl,
        root?.generated_url,
    ].map((value) => String(value || '').trim()).find(Boolean) || '';

    if (!url) {
        return nested;
    }

    return {
        ...(nested || {}),
        url,
    };
};

const extractGenerationFailureReason = (payload, depth = 0) => {
    if (!payload || depth > 4) return '';
    if (typeof payload === 'string') return '';
    if (Array.isArray(payload)) {
        for (const item of payload.slice(0, 5)) {
            const found = extractGenerationFailureReason(item, depth + 1);
            if (found) return found;
        }
        return '';
    }
    if (typeof payload === 'object') {
        for (const key of ['failure_reason', 'failedReason', 'reason']) {
            const value = String(payload?.[key] || '').trim();
            if (value) return value;
        }
        for (const key of ['details', 'data', 'result', 'record', 'raw']) {
            const found = extractGenerationFailureReason(payload?.[key], depth + 1);
            if (found) return found;
        }
    }
    return '';
};

const extractGenerationFailureMessage = (payload, depth = 0) => {
    if (payload == null || depth > 4) return '';
    if (typeof payload === 'string') return payload.trim();
    if (Array.isArray(payload)) {
        for (const item of payload.slice(0, 5)) {
            const found = extractGenerationFailureMessage(item, depth + 1);
            if (found) return found;
        }
        return '';
    }
    if (typeof payload === 'object') {
        for (const key of ['error', 'message', 'msg', 'failMsg', 'detail']) {
            const found = extractGenerationFailureMessage(payload?.[key], depth + 1);
            if (found && !['success', 'ok', 'true', '0'].includes(found.toLowerCase())) {
                return found;
            }
        }
        for (const key of ['details', 'data', 'result', 'record', 'raw']) {
            const found = extractGenerationFailureMessage(payload?.[key], depth + 1);
            if (found && !['success', 'ok', 'true', '0'].includes(found.toLowerCase())) {
                return found;
            }
        }
    }
    return '';
};

const buildGenerationFailureMessage = (payload, fallbackMessage) => {
    const baseError = String(payload?.error || '').trim();
    const detailMessage = extractGenerationFailureMessage(payload?.details);
    const failureReason = String(payload?.failure_reason || payload?.failedReason || '').trim()
        || extractGenerationFailureReason(payload?.details);

    let message = baseError || detailMessage || fallbackMessage;
    if (detailMessage && detailMessage !== message && !message.toLowerCase().includes(detailMessage.toLowerCase())) {
        const generic = ['generation failed', 'image generation job failed', 'video generation job failed'];
        if (generic.includes(message.toLowerCase())) {
            message = detailMessage;
        } else {
            message = `${message}: ${detailMessage}`;
        }
    }
    if (failureReason && !message.toLowerCase().includes(failureReason.toLowerCase())) {
        message = `${message} [failure_reason=${failureReason}]`;
    }
    return message || fallbackMessage;
};

const isLocalLikeHostname = (hostname) => {
    const host = String(hostname || '').trim().toLowerCase();
    if (!host) return false;
    if (host === 'localhost' || host === '127.0.0.1' || host === '::1') return true;
    if (host.endsWith('.local')) return true;
    if (host.startsWith('10.')) return true;
    if (host.startsWith('192.168.')) return true;
    if (/^172\.(1[6-9]|2\d|3[0-1])\./.test(host)) return true;
    return false;
};

const isLocalDeployment = () => {
    try {
        const apiHost = new URL(String(API_URL || ''), window.location.origin).hostname;
        if (isLocalLikeHostname(apiHost)) return true;
    } catch {
        // ignore
    }

    try {
        if (isLocalLikeHostname(window.location.hostname)) return true;
    } catch {
        // ignore
    }

    return false;
};

const resolveDefaultCallbackPollingEnabled = () => {
    const explicit = String(import.meta?.env?.VITE_GENERATION_CALLBACK_POLLING || '').trim().toLowerCase();
    if (explicit === '1' || explicit === 'true' || explicit === 'yes' || explicit === 'on') {
        return true;
    }
    if (explicit === '0' || explicit === 'false' || explicit === 'no' || explicit === 'off') {
        return false;
    }
    return false;
};

const DEFAULT_CALLBACK_POLLING_ENABLED = resolveDefaultCallbackPollingEnabled();

const createGenerationCallbackTicket = (kind = 'gen') => {
    const now = Date.now();
    const rand = Math.random().toString(36).slice(2, 10);
    return `${kind}-${now}-${rand}`;
};

const buildGenerationCallbackUrl = (ticket) => {
    const stableTicket = String(ticket || '').trim();
    if (!stableTicket) return '';
    const base = String(API_URL || '').trim().replace(/\/$/, '');
    if (!base) return '';
    return `${base}/generate/callback/${encodeURIComponent(stableTicket)}`;
};

const resolvePollTimeoutMs = (timeoutMs, fallbackMs) => {
    const parsed = Number(timeoutMs);
    if (Number.isFinite(parsed) && parsed > 0) return parsed;
    const fallback = Number(fallbackMs);
    return Number.isFinite(fallback) && fallback > 0 ? fallback : 10 * 60 * 1000;
};

const throwIfPollTimedOut = (start, timeoutMs, message, cancelledRef) => {
    if (Date.now() - start <= timeoutMs) return;
    if (cancelledRef && typeof cancelledRef === 'object') {
        cancelledRef.current = true;
    }
    throw new Error(message);
};

const isPollTimeoutError = (error) => /timed out/i.test(String(error?.message || ''));

const pollGenerationCallbackUntilDone = async (
    ticket,
    { timeoutMs = 10 * 60 * 1000, pollIntervalMs = 2000, kind = 'generation', cancelledRef } = {}
) => {
    const stableTicket = String(ticket || '').trim();
    if (!stableTicket) throw new Error('Missing callback ticket');

    const start = Date.now();
    const effectiveTimeoutMs = resolvePollTimeoutMs(timeoutMs, 10 * 60 * 1000);
    const intervalMs = Math.max(1500, Number(pollIntervalMs || 2000));
    const timeoutMessage = `${kind} generation timed out while waiting callback result`;

    while (true) {
        if (cancelledRef?.current) throw new Error(`${kind} callback polling cancelled`);
        throwIfPollTimedOut(start, effectiveTimeoutMs, timeoutMessage, cancelledRef);
        try {
            const response = await api.get(
                `/generate/callback/${encodeURIComponent(stableTicket)}`,
                buildNoCachePollConfig()
            );
            const data = response?.data || {};
            const received = !!data?.received;

            if (received) {
                const payload = (data?.payload && typeof data.payload === 'object') ? data.payload : {};
                const status = String(payload?.status || '').toLowerCase();
                const result = normalizeGenerationResult(payload);

                if (result?.url) {
                    return result;
                }
                if (status === 'succeeded' || status === 'completed') {
                    return result || payload?.result || {};
                }
                if (status === 'failed' || status === 'error' || status === 'canceled' || status === 'cancelled') {
                    throw new Error(buildGenerationFailureMessage(payload, `${kind} callback returned ${status}`));
                }
            }

            throwIfPollTimedOut(start, effectiveTimeoutMs, timeoutMessage, cancelledRef);
            await sleep(intervalMs);
        } catch (error) {
            if (isPollTimeoutError(error)) throw error;
            if (cancelledRef?.current) throw new Error(`${kind} callback polling cancelled`);
            if (!isTransientPollingError(error)) {
                throw error;
            }
            throwIfPollTimedOut(start, effectiveTimeoutMs, timeoutMessage, cancelledRef);
            await sleep(intervalMs);
        }
    }
};

const pollImageJobUntilDone = async (
    jobId,
    { timeoutMs = 10 * 60 * 1000, pollIntervalMs = 2000, cancelledRef, baseURL } = {}
) => {
    const start = Date.now();
    const effectiveTimeoutMs = resolvePollTimeoutMs(timeoutMs, 10 * 60 * 1000);
    const intervalMs = Math.max(1500, Number(pollIntervalMs || 2000));
    const timeoutMessage = 'Image generation timed out while polling job status';
    while (true) {
        if (cancelledRef?.current) throw new Error('Image job polling cancelled');
        throwIfPollTimedOut(start, effectiveTimeoutMs, timeoutMessage, cancelledRef);
        try {
            const data = await fetchImageJobStatusLimited(jobId, { baseURL });
            const status = String(data.status || '').toLowerCase();
            const result = normalizeGenerationResult(data);

            if (result?.url) {
                return result;
            }
            if (status === 'succeeded' || status === 'completed') {
                return result || data.result || {};
            }
            if (status === 'failed' || status === 'error' || status === 'canceled' || status === 'cancelled') {
                throw new Error(buildGenerationFailureMessage(data, 'Image generation job failed'));
            }

            throwIfPollTimedOut(start, effectiveTimeoutMs, timeoutMessage, cancelledRef);
            await sleep(intervalMs);
        } catch (error) {
            if (isPollTimeoutError(error)) throw error;
            if (cancelledRef?.current) throw new Error('Image job polling cancelled');
            if (!isTransientPollingError(error)) {
                throw error;
            }
            throwIfPollTimedOut(start, effectiveTimeoutMs, timeoutMessage, cancelledRef);
            await sleep(intervalMs);
        }
    }
};

const pollVideoJobUntilDone = async (
    jobId,
    { timeoutMs = VIDEO_JOB_TIMEOUT_MS_DEFAULT, pollIntervalMs = 2500, cancelledRef, baseURL, on_status } = {}
) => {
    const start = Date.now();
    const effectiveTimeoutMs = resolvePollTimeoutMs(timeoutMs, VIDEO_JOB_TIMEOUT_MS_DEFAULT);
    const intervalMs = Math.max(2000, Number(pollIntervalMs || 2500));
    const timeoutMessage = 'Video generation timed out while polling job status';
    while (true) {
        if (cancelledRef?.current) throw new Error('Video job polling cancelled');
        throwIfPollTimedOut(start, effectiveTimeoutMs, timeoutMessage, cancelledRef);
        try {
            const data = await fetchVideoJobStatusLimited(jobId, { baseURL });
            const status = String(data.status || '').toLowerCase();
            if (typeof on_status === 'function') { try { on_status(status, data); } catch (e) {} }
            const result = normalizeGenerationResult(data);

            if (result?.url) {
                return result;
            }
            // storing_asset / success: provider URL may already be on the job while OSS finishes in background.
            if (
                status === 'succeeded'
                || status === 'completed'
                || status === 'success'
                || status === 'done'
                || status === 'storing_asset'
            ) {
                return result || data.result || {};
            }
            if (status === 'failed' || status === 'error' || status === 'canceled' || status === 'cancelled') {
                throw new Error(buildGenerationFailureMessage(data, 'Video generation job failed'));
            }

            throwIfPollTimedOut(start, effectiveTimeoutMs, timeoutMessage, cancelledRef);
            await sleep(intervalMs);
        } catch (error) {
            if (isPollTimeoutError(error)) throw error;
            if (cancelledRef?.current) throw new Error('Video job polling cancelled');
            if (!isTransientPollingError(error)) {
                throw error;
            }
            throwIfPollTimedOut(start, effectiveTimeoutMs, timeoutMessage, cancelledRef);
            await sleep(intervalMs);
        }
    }
};

export const getVideoGenerationJobStatus = async (jobId, options = {}) => {
    return await fetchVideoJobStatusLimited(jobId, options);
};

export const queryVideoJobProviderTask = async (jobId, { apply_recovery = false } = {}) => {
    const stableJobId = String(jobId || '').trim();
    if (!stableJobId) {
        throw new Error('job_id is required');
    }
    const response = await api.post(
        `/generate/video/jobs/${encodeURIComponent(stableJobId)}/query-provider-task`,
        { apply_recovery: Boolean(apply_recovery) },
    );
    return response?.data || {};
};

export const queryVideoShotProviderTask = async (shotId, { apply_recovery = false } = {}) => {
    const stableShotId = String(shotId || '').trim();
    if (!stableShotId) {
        throw new Error('shot_id is required');
    }
    const response = await api.post(
        `/generate/video/shots/${encodeURIComponent(stableShotId)}/query-provider-task`,
        { apply_recovery: Boolean(apply_recovery) },
    );
    return response?.data || {};
};

export const getLatestVideoJobForShot = async (shotId) => {
    const stableShotId = String(shotId || '').trim();
    if (!stableShotId) {
        throw new Error('shot_id is required');
    }
    const response = await api.get(
        `/generate/video/shots/${encodeURIComponent(stableShotId)}/latest-job`,
        { skipAuthRedirect: true },
    );
    return response?.data || {};
};

export const getGenerationJobPool = async (params = {}) => {
    const response = await api.get('/generate/jobs/pool', { params, skipAuthRedirect: true });
    return response?.data || {};
};

export const stopGenerationJob = async (kind, jobId, { force = false } = {}) => {
    if (kind === 'image' || kind === 'all') {
        imageSubmitIdempotencyCache.clear();
    }
    const response = await api.post(`/generate/jobs/${kind}/${jobId}/stop`, null, {
        params: force ? { force: true } : undefined,
    });
    return response?.data || {};
};

export const deleteGenerationJob = async (kind, jobId) => {
    if (kind === 'image' || kind === 'all') {
        imageSubmitIdempotencyCache.clear();
    }
    const response = await api.delete(`/generate/jobs/${kind}/${jobId}`);       
    return response?.data || {};
};

export const stopAllGenerationJobs = async (kind = 'all', { force = false } = {}) => {
    if (kind === 'image' || kind === 'all') {
        imageSubmitIdempotencyCache.clear();
    }
    const response = await api.post('/generate/jobs/stop-all', null, {
        params: force ? { kind, force: true } : { kind },
    });
    return response?.data || {};
};

const isMediaParallelLimitError = (error) => {
    const status = Number(error?.response?.status || 0);
    if (status !== 429) return false;
    const detail = String(error?.response?.data?.detail || error?.message || '');
    // Backend parallel-cap detail, plus generic 429 / vendor throttle.
    return /并行|parallel|上限|is_active|Too Many|rate.?limit|RESOURCE_EXHAUSTED|请等待进行中的任务完成/i.test(detail)
        || status === 429;
};

const waitWithCancel = async (totalMs, shouldCancel = null, sliceMs = 5000) => {
    const deadline = Date.now() + Math.max(0, Number(totalMs) || 0);
    const step = Math.max(200, Number(sliceMs) || 5000);
    while (Date.now() < deadline) {
        if (typeof shouldCancel === 'function' && shouldCancel()) {
            return false;
        }
        const remaining = deadline - Date.now();
        if (remaining <= 0) break;
        await delay(Math.min(step, remaining));
    }
    return !(typeof shouldCancel === 'function' && shouldCancel());
};

/**
 * Submit image/video jobs; on account parallel-cap 429, poll-wait for free slots
 * (default 1 minute) then resubmit instead of failing out immediately.
 */
const postMediaGenerationSubmitWithParallelLimitRetry = async (path, payload, config = {}, options = {}) => {
    // Keep retrying while slots are full: image jobs often take minutes to finish.
    const maxAttempts = Math.max(1, Number(options.maxAttempts || 120));
    const pollIntervalMs = Math.max(
        1000,
        Number(
            options.pollIntervalMs
            ?? options.baseDelayMs
            ?? 60_000
        )
    );
    const shouldCancel = typeof options.shouldCancel === 'function' ? options.shouldCancel : null;
    const submitConfig = {
        ...config,
        timeout: Number.isFinite(Number(config?.timeout))
            ? Number(config.timeout)
            : MEDIA_SUBMIT_TIMEOUT_MS,
    };
    let lastError = null;
    for (let attempt = 1; attempt <= maxAttempts; attempt += 1) {
        if (shouldCancel?.()) {
            const cancelError = new Error('Media generation submit cancelled while waiting for parallel slot');
            cancelError.code = 'PARALLEL_LIMIT_WAIT_CANCELLED';
            cancelError.cause = lastError;
            throw cancelError;
        }
        try {
            return await api.post(path, payload, submitConfig);
        } catch (error) {
            lastError = error;
            if (!isMediaParallelLimitError(error) || attempt >= maxAttempts) {
                throw error;
            }
            // Wait for in-flight image/video jobs to complete and free a slot, then resubmit.
            const keptWaiting = await waitWithCancel(pollIntervalMs, shouldCancel);
            if (!keptWaiting) {
                const cancelError = new Error('Media generation submit cancelled while waiting for parallel slot');
                cancelError.code = 'PARALLEL_LIMIT_WAIT_CANCELLED';
                cancelError.cause = error;
                throw cancelError;
            }
        }
    }
    throw lastError || new Error('Media generation submit failed');
};

export const generateImage = async (prompt, provider = null, ref_image_url = null, options = {}, negative_prompt = null) => {
    const {
        job_timeout_ms,
        job_poll_interval_ms,
        on_job_created,
        shouldCancel,
        parallel_limit_max_attempts,
        parallel_limit_poll_ms,
        ...requestOptions
    } = options || {};

    const effectiveRequestOptions = { ...(requestOptions || {}) };
    let derivedFnName = effectiveRequestOptions.function_name;
    if (!derivedFnName && effectiveRequestOptions.asset_type) {
        if (['start_frame', 'end_frame', 'keyframe', 'joint_diptych'].includes(effectiveRequestOptions.asset_type)) {
            derivedFnName = 'generate_shot_images';
        } else if (['subject', 'character', 'prop', 'scene'].includes(effectiveRequestOptions.asset_type)) {
            derivedFnName = 'generate_subjects';
        } else if (effectiveRequestOptions.asset_type === 'cover') {
            derivedFnName = 'generate_cover';
        }
    }
    if (derivedFnName) {
        effectiveRequestOptions.function_name = derivedFnName;
        effectiveRequestOptions.system_api_id = Number(localStorage.getItem('func_api_' + derivedFnName)) || null;
    }
    const userPrefs = getCachedUserPreferences() || DEFAULT_USER_PREFERENCES;
    const advanced = userPrefs?.advanced_model && typeof userPrefs.advanced_model === 'object'
        ? userPrefs.advanced_model
        : {};
    if (!Object.prototype.hasOwnProperty.call(effectiveRequestOptions, 'seed')) {
        const seedNum = Number(advanced.seed);
        if (Number.isFinite(seedNum) && seedNum > 0) {
            effectiveRequestOptions.seed = Math.trunc(seedNum);
        }
    }
    if (!Object.prototype.hasOwnProperty.call(effectiveRequestOptions, 'cfg')) {
        const cfgNum = Number(advanced.cfg);
        if (Number.isFinite(cfgNum) && cfgNum > 0) {
            effectiveRequestOptions.cfg = cfgNum;
        }
    }

    const effectiveNegativePrompt = String(negative_prompt ?? options?.negative_prompt ?? '').trim();
    const callbackPollingEnabled = Object.prototype.hasOwnProperty.call(options || {}, 'callback_polling')
        ? options?.callback_polling !== false
        : DEFAULT_CALLBACK_POLLING_ENABLED;
    const callbackTicket = callbackPollingEnabled ? createGenerationCallbackTicket('img') : '';
    const callbackUrl = callbackPollingEnabled ? buildGenerationCallbackUrl(callbackTicket) : '';
    const payload = {
        prompt,
        provider,
        ref_image_url,
        ...effectiveRequestOptions,
        ...(effectiveNegativePrompt ? { negative_prompt: effectiveNegativePrompt } : {}),
        ...(callbackUrl ? { callback_url: callbackUrl } : {}),
    };
    const idempotencyKey = getOrCreateImageSubmitIdempotencyKey(payload, options?.idempotency_key);

    let submitResp;
    try {
        submitResp = await postMediaGenerationSubmitWithParallelLimitRetry('/generate/image/submit', payload, {
            headers: {
                'X-Idempotency-Key': idempotencyKey,
            },
        }, {
            shouldCancel,
            ...(Number.isFinite(Number(parallel_limit_max_attempts))
                ? { maxAttempts: Number(parallel_limit_max_attempts) }
                : {}),
            ...(Number.isFinite(Number(parallel_limit_poll_ms))
                ? { pollIntervalMs: Number(parallel_limit_poll_ms) }
                : {}),
        });
    } catch (error) {
        const status = Number(error?.response?.status || 0);
        const shouldFallback = status === 404 || status === 405 || status === 501;
        if (!shouldFallback) {
            throw error;
        }

        const response = await api.post('/generate/image', payload);
        if (shouldAutoDownloadForRequest(options) && response?.data?.url) {
            try {
                await downloadMediaToLocal(response.data.url, `generated_image_${Date.now()}.png`);
            } catch (downloadError) {
                console.warn('[generateImage] auto local download failed:', downloadError);
            }
        }
        return response.data;
    }

    const jobId = submitResp?.data?.job_id;
    if (!jobId) {
        throw new Error('Missing image job_id from submit response');
    }
    const submitBaseURL = submitResp?.config?.baseURL || api.defaults.baseURL;
    if (typeof on_job_created === 'function') {
        try {
            on_job_created(jobId);
        } catch {
            // ignore callback errors
        }
    }

    let result;
    if (callbackUrl && callbackTicket) {
        const cancelledRef = { current: false };
        const effectiveTimeoutMs = Number(job_timeout_ms || 10 * 60 * 1000);
        const effectivePollMs = Number(job_poll_interval_ms || 2000);
        const isPollCancelledError = (err) => /polling cancelled/i.test(String(err?.message || ''));
        result = await new Promise((resolve, reject) => {
            let settled = false;
            const finish = (fn) => (value) => {
                if (settled) return;
                settled = true;
                cancelledRef.current = true;
                fn(value);
            };
            pollImageJobUntilDone(jobId, {
                timeoutMs: effectiveTimeoutMs,
                pollIntervalMs: effectivePollMs,
                cancelledRef,
                baseURL: submitBaseURL,
            }).then(finish(resolve), finish(reject));
            pollGenerationCallbackUntilDone(callbackTicket, {
                timeoutMs: effectiveTimeoutMs,
                pollIntervalMs: effectivePollMs,
                kind: 'image',
                cancelledRef,
            }).then(finish(resolve), (err) => {
                if (settled || isPollCancelledError(err)) return;
                finish(reject)(err);
            });
        });
    } else {
        result = await pollImageJobUntilDone(jobId, {
            timeoutMs: Number(job_timeout_ms || 10 * 60 * 1000),
            pollIntervalMs: Number(job_poll_interval_ms || 2000),
            baseURL: submitBaseURL,
        });
    }

    if (shouldAutoDownloadForRequest(options) && result?.url) {
        try {
            await downloadMediaToLocal(result.url, `generated_image_${Date.now()}.png`);
        } catch (downloadError) {
            console.warn('[generateImage] auto local download failed:', downloadError);
        }
    }

    try { window.dispatchEvent(new CustomEvent('aistory:generation-complete', { detail: { type: 'image' } })); } catch {}

    return result;
}

export const submitImageGenerationJob = async (prompt, provider = null, ref_image_url = null, options = {}, negative_prompt = null) => {
    const {
        shouldCancel,
        parallel_limit_max_attempts,
        parallel_limit_poll_ms,
        ...restOptions
    } = options || {};
    const effectiveOptions = { ...restOptions };
    if (effectiveOptions.function_name) { 
        effectiveOptions.system_api_id = Number(localStorage.getItem('func_api_' + effectiveOptions.function_name)) || null; 
    }
    const effectiveNegativePrompt = String(negative_prompt ?? effectiveOptions?.negative_prompt ?? '').trim();
    const callbackPollingEnabled = Object.prototype.hasOwnProperty.call(effectiveOptions || {}, 'callback_polling')
        ? effectiveOptions?.callback_polling !== false
        : DEFAULT_CALLBACK_POLLING_ENABLED;
    const callbackTicket = callbackPollingEnabled ? createGenerationCallbackTicket('img') : '';
    const callbackUrl = callbackPollingEnabled ? buildGenerationCallbackUrl(callbackTicket) : '';
    const payload = {
        prompt,
        provider,
        ref_image_url,
        ...effectiveOptions,
        ...(callbackUrl ? { callback_url: callbackUrl } : {}),
        ...(effectiveNegativePrompt ? { negative_prompt: effectiveNegativePrompt } : {}),
    };
    const response = await postMediaGenerationSubmitWithParallelLimitRetry('/generate/image/submit', payload, {}, {
        shouldCancel,
        ...(Number.isFinite(Number(parallel_limit_max_attempts))
            ? { maxAttempts: Number(parallel_limit_max_attempts) }
            : {}),
        ...(Number.isFinite(Number(parallel_limit_poll_ms))
            ? { pollIntervalMs: Number(parallel_limit_poll_ms) }
            : {}),
    });
    return response.data;
};

export const getImageGenerationJobStatus = async (jobId) => {
    return await fetchImageJobStatusLimited(jobId);
};

export const generateVideo = async (prompt, provider = null, ref_image_url = null, ref_video_urls = null, last_frame_url = null, duration = 5, options = {}, keyframes = [], negative_prompt = null) => {
    const effectiveNegativePrompt = String(negative_prompt ?? options?.negative_prompt ?? '').trim();
    
    let {
        job_timeout_ms,
        job_poll_interval_ms,
        on_job_created,
        shouldCancel,
        parallel_limit_max_attempts,
        parallel_limit_poll_ms,
        ...restOptions
    } = options || {};

    const requestOptions = { ...(restOptions || {}) };
    let derivedFnName = requestOptions.function_name || 'generate_videos';
    requestOptions.function_name = derivedFnName;
    if (!Object.prototype.hasOwnProperty.call(restOptions || {}, 'system_api_id')) {
        requestOptions.system_api_id = Number(localStorage.getItem('func_api_' + derivedFnName)) || null;
    }
    const callbackPollingEnabled = Object.prototype.hasOwnProperty.call(options || {}, 'callback_polling')
        ? options?.callback_polling !== false
        : DEFAULT_CALLBACK_POLLING_ENABLED;
    const callbackTicket = callbackPollingEnabled ? createGenerationCallbackTicket('vid') : '';
    const callbackUrl = callbackPollingEnabled ? buildGenerationCallbackUrl(callbackTicket) : '';
    const payload = {
        prompt,
        duration,
        ...requestOptions,
        ...(callbackUrl ? { callback_url: callbackUrl } : {}),
        ...(provider ? { provider } : {}),
        ...(ref_image_url !== null && ref_image_url !== undefined && ref_image_url !== '' ? { ref_image_url } : {}),
        ...(Array.isArray(ref_video_urls) && ref_video_urls.length > 0 ? { ref_video_urls } : {}),
        ...(last_frame_url !== null && last_frame_url !== undefined && last_frame_url !== '' ? { last_frame_url } : {}),
        ...(Array.isArray(keyframes) && keyframes.length > 0 ? { keyframes } : {}),
        ...(effectiveNegativePrompt ? { negative_prompt: effectiveNegativePrompt } : {}),
    };

    const idempotencyKey = getOrCreateVideoSubmitIdempotencyKey(payload, options?.idempotency_key);

    let submitResp;
    try {
        submitResp = await postMediaGenerationSubmitWithParallelLimitRetry('/generate/video/submit', payload, {
            headers: {
                'X-Idempotency-Key': idempotencyKey,
            },
        }, {
            shouldCancel,
            ...(Number.isFinite(Number(parallel_limit_max_attempts))
                ? { maxAttempts: Number(parallel_limit_max_attempts) }
                : {}),
            ...(Number.isFinite(Number(parallel_limit_poll_ms))
                ? { pollIntervalMs: Number(parallel_limit_poll_ms) }
                : {}),
        });
    } catch (error) {
        const status = Number(error?.response?.status || 0);
        const shouldFallback = status === 404 || status === 405 || status === 501;
        if (!shouldFallback) {
            throw error;
        }

        const response = await api.post('/generate/video', payload);
        if (shouldAutoDownloadForRequest(options) && response?.data?.url) {
            try {
                await downloadMediaToLocal(response.data.url, `generated_video_${Date.now()}.mp4`);
            } catch (downloadError) {
                console.warn('[generateVideo] auto local download failed:', downloadError);
            }
        }
        return response.data;
    }

    const jobId = submitResp?.data?.job_id;
    if (!jobId) {
        throw new Error('Missing video job_id from submit response');
    }
    const submitBaseURL = submitResp?.config?.baseURL || api.defaults.baseURL;
    if (typeof on_job_created === 'function') {
        try {
            on_job_created(jobId);
        } catch {
            // ignore callback errors
        }
    }

    let result;
    if (callbackUrl && callbackTicket) {
        const cancelledRef = { current: false };
        const effectiveTimeoutMs = normalizeVideoJobTimeoutMs(job_timeout_ms);
        const effectivePollMs = Number(job_poll_interval_ms || 2500);
        const isPollCancelledError = (err) => /polling cancelled/i.test(String(err?.message || ''));
        // First terminal outcome wins (success OR failure). Do not wait for the sibling poll
        // via Promise.any — that keeps the UI spinning after provider/job failure.
        result = await new Promise((resolve, reject) => {
            let settled = false;
            const finish = (fn) => (value) => {
                if (settled) return;
                settled = true;
                cancelledRef.current = true;
                fn(value);
            };
            pollVideoJobUntilDone(jobId, {
                timeoutMs: effectiveTimeoutMs,
                pollIntervalMs: effectivePollMs,
                cancelledRef,
                baseURL: submitBaseURL,
                on_status: typeof options?.on_job_status === 'function' ? options.on_job_status : undefined,
            }).then(finish(resolve), finish(reject));
            pollGenerationCallbackUntilDone(callbackTicket, {
                timeoutMs: effectiveTimeoutMs,
                pollIntervalMs: effectivePollMs,
                kind: 'video',
                cancelledRef,
            }).then(finish(resolve), (err) => {
                if (settled || isPollCancelledError(err)) return;
                finish(reject)(err);
            });
        });
    } else {
        result = await pollVideoJobUntilDone(jobId, {
            timeoutMs: normalizeVideoJobTimeoutMs(job_timeout_ms),
            pollIntervalMs: Number(job_poll_interval_ms || 2500),
            baseURL: submitBaseURL,
            on_status: typeof options?.on_job_status === 'function' ? options.on_job_status : undefined,
        });
    }

    if (shouldAutoDownloadForRequest(options) && result?.url) {
        try {
            await downloadMediaToLocal(result.url, `generated_video_${Date.now()}.mp4`);
        } catch (downloadError) {
            console.warn('[generateVideo] auto local download failed:', downloadError);
        }
    }

    try { window.dispatchEvent(new CustomEvent('aistory:generation-complete', { detail: { type: 'video' } })); } catch {}

    return result;
}

export const fetchSceneScores = async (episodeId) => {
    const response = await api.get(`/episodes/${episodeId}/scene-scores`);
    return response.data;
};

export const fetchSceneAudiovisual = async (episodeId, sceneMarker) => {
    const response = await api.get(`/episodes/${episodeId}/scene-audiovisual`, {
        params: { scene_marker: sceneMarker },
    });
    return response.data;
};

export const generateSceneScore = async (episodeId, payload) => {
    const response = await api.post(`/episodes/${episodeId}/scene-scores`, payload, {
        timeout: 600000,
    });
    return response.data;
};

export const generateShotWhiteModel = async (shotId, mode = 'animation') => {
    const response = await api.post(`/shots/${shotId}/white-model`, null, {
        timeout: 600000,
        params: { mode: mode === 'still' ? 'still' : 'animation' },
    });
    return response.data;
};

export const fetchShotBeatClay = async (shotId) => {
    const response = await api.get(`/shots/${shotId}/beat-clay`);
    return response.data;
};

export const mergeShotBeatClay = async (shotId) => {
    const response = await api.post(`/shots/${shotId}/beat-clay-motion`, null, {
        timeout: 600000,
    });
    return response.data;
};

export const generateSceneWhiteModel = async (episodeId, sceneMarker) => {
    const response = await api.post(`/episodes/${episodeId}/scene-white-model`, {
        scene_marker: sceneMarker,
    }, {
        timeout: 600000,
    });
    return response.data;
};

export const fetchBeatWhiteModel = async (episodeId, sceneMarker, beatId) => {
    const response = await api.get(`/episodes/${episodeId}/scene-beat-white-model`, {
        params: { scene_marker: sceneMarker, beat_id: beatId },
    });
    return response.data;
};

export const generateBeatWhiteModel = async (episodeId, sceneMarker, beatId, kind) => {
    const response = await api.post(`/episodes/${episodeId}/scene-beat-white-model`, {
        scene_marker: sceneMarker,
        beat_id: beatId,
        kind,
    }, {
        timeout: 600000,
    });
    return response.data;
};

export const generateVoice = async (prompt, provider = null, model = null, options = {}) => {
    const payload = {
        prompt,
        ...options,
        ...(provider ? { provider } : {}),
        ...(model ? { model } : {}),
    };
    const response = await api.post('/generate/voice', payload);
    try { window.dispatchEvent(new CustomEvent('aistory:generation-complete', { detail: { type: 'voice' } })); } catch {}
    return response.data;
}

export const deleteProject = async (projectId) => {
    const response = await api.delete(`/projects/${projectId}`);
    return response.data;
}

export const fetchDeletionBatches = async ({ projectId, includeRestored = false, skip = 0, limit = 50 } = {}) => {
    const params = { skip, limit };
    if (projectId != null) params.project_id = projectId;
    if (includeRestored) params.include_restored = true;
    const response = await api.get('/deletion-batches', { params });
    return response.data;
};

export const restoreDeletionBatch = async (batchId) => {
    const response = await api.post(`/deletion-batches/${batchId}/restore`);
    return response.data;
};

export const backfillEpisodeMediaFromLibrary = async (projectId, episodeId, payload = {}) => {
    const response = await api.post('/assets/rebind-shot-media', {
        project_id: Number(projectId),
        episode_id: Number(episodeId),
        include_entities: payload.include_entities !== false,
        include_shots: payload.include_shots !== false,
        limit: payload.limit ?? 10000,
        dry_run: payload.dry_run ?? false,
        overwrite_existing: payload.overwrite_existing !== false,
    });
    return response.data;
};

export const registerUser = async (data) => {
    // data: { username, email, password, full_name, homepage_referral_token? }
    const response = await api.post('/users/', data);
    return response.data;
}

export const sendEmailVerificationCode = async (email) => {
    const response = await api.post('/users/verification/send', { email });
    return response.data;
}

export const confirmEmailVerificationCode = async (email, code) => {
    const response = await api.post('/users/verification/confirm', { email, code });
    return response.data;
}

export const apiLogin = async (username, password) => {
    const payload = new URLSearchParams();
    payload.set('username', String(username || ''));
    payload.set('password', String(password || ''));

    const response = await api.post('/login/access-token', payload, {
        headers: {
            'Content-Type': 'application/x-www-form-urlencoded',
        },
        timeout: 45000,
    });
    return response.data;
}

export const forgotPassword = async (email) => {
    const response = await api.post('/password/forgot', { email });
    return response.data;
}

export const resetPassword = async (token, new_password) => {
    const response = await api.post('/password/reset', { token, new_password });
    return response.data;
}

export const getSettings = async () => {
    return runSingleFlight('GET:/settings', async () => {
        const response = await api.get('/settings');
        return response.data;
    });
}

export const getSettingDefaults = async () => {
    const response = await api.get('/settings/defaults');
    return response.data;
}

export const getSystemSettings = async () => {
    return runSingleFlight('GET:/settings/system', async () => {
        const response = await api.get('/settings/system', {
            params: { _ts: Date.now() },
            headers: {
                'Cache-Control': 'no-cache',
                Pragma: 'no-cache',
            },
        });
        return response.data;
    });
}

export const getSystemSettingsCatalog = async () => {
    return runSingleFlight('GET:/settings/system/catalog', async () => {
        const response = await api.get('/settings/system/catalog');
        return response.data;
    });
}

export const selectSystemSetting = async (setting_id, api_strategy = 'smart_default', mode = null) => {
    const payload = { setting_id, api_strategy };
    const modeText = String(mode == null ? '' : mode).trim();
    if (modeText) {
        payload.mode = modeText;
    }
    const response = await api.post('/settings/system/select', payload);
    return response.data;
}

export const getSystemSettingsManage = async () => {
    return runSingleFlight('GET:/settings/system/manage', async () => {
        const response = await api.get('/settings/system/manage', {
            params: { _ts: Date.now() },
            headers: {
                'Cache-Control': 'no-cache',
                Pragma: 'no-cache',
            },
        });
        return response.data;
    });
}

export const getSystemApisMissingBillingRulesManage = async () => {
    // Compatibility-first implementation:
    // derive "missing billing rules" from stable endpoints to avoid noisy 405/422
    // in mixed deployments where /missing-billing-rules is not consistently routable.
    const [settingsRes, rulesRes] = await Promise.all([
        api.get('/settings/system/manage', {
            params: { _ts: Date.now() },
            headers: {
                'Cache-Control': 'no-cache',
                Pragma: 'no-cache',
            },
        }),
        api.get('/settings/system/manage/billing-rules', {
            params: { _ts: Date.now() },
            headers: {
                'Cache-Control': 'no-cache',
                Pragma: 'no-cache',
            },
        }),
    ]);

    const settings = Array.isArray(settingsRes?.data) ? settingsRes.data : [];
    const groupedRules = (rulesRes?.data && typeof rulesRes.data === 'object') ? rulesRes.data : {};

    const billedApiIds = new Set(
        Object.keys(groupedRules)
            .map((x) => Number(x || 0))
            .filter((id) => Number.isFinite(id) && id > 0)
    );

    return settings
        .filter((row) => {
            const id = Number(row?.id || 0);
            if (!Number.isFinite(id) || id <= 0) return false;
            if (Boolean(row?.deprecated)) return false;
            if (!Boolean(row?.is_active)) return false;
            return !billedApiIds.has(id);
        })
        .map((row) => ({
            id: Number(row?.id || 0),
            name: row?.name || null,
            category: row?.category || '',
            provider: row?.provider || '',
            model: row?.model || null,
            base_model: row?.base_model || null,
            deprecated: Boolean(row?.deprecated),
            is_active: Boolean(row?.is_active),
        }));
}

export const createSystemSettingManage = async (data) => {
    const response = await api.post('/settings/system/manage', data);
    return response.data;
}

export const updateSystemSettingManage = async (settingId, data) => {
    const response = await api.post(`/settings/system/manage/${settingId}`, data);
    return response.data;
}

export const toggleSystemSettingDeprecatedManage = async (settingId, deprecated = null) => {
    const payload = deprecated === null || deprecated === undefined ? {} : { deprecated: !!deprecated };
    const response = await api.post(`/settings/system/manage/${settingId}/deprecated`, payload);
    return response.data;
}

export const toggleSystemSettingDeprecatedByKeyManage = async ({ provider, category, model = null, setting_id = null, deprecated = null }) => {
    const payload = {
        provider,
        category,
        ...(model !== null && model !== undefined ? { model } : {}),
        ...(setting_id !== null && setting_id !== undefined ? { setting_id } : {}),
        ...(deprecated === null || deprecated === undefined ? {} : { deprecated: !!deprecated }),
    };
    if (setting_id !== null && setting_id !== undefined) {
        const fallbackPayload = deprecated === null || deprecated === undefined ? {} : { deprecated: !!deprecated };
        const fallback = await api.post(`/settings/system/manage/${Number(setting_id)}/deprecated`, fallbackPayload);
        return fallback.data;
    }
    try {
        const response = await api.post('/settings/system/manage/deprecated/by-key', payload);
        return response.data;
    } catch (error) {
        const status = Number(error?.response?.status || 0);
        if (status === 404) return null;
        throw error;
    }
}

export const batchToggleSystemProviderDeprecatedManage = async (provider, deprecated, category = null) => {
    const payload = {
        deprecated: !!deprecated,
        ...(category ? { category } : {}),
    };
    const response = await api.post(`/settings/system/manage/provider/${encodeURIComponent(provider)}/deprecated`, payload);
    return response.data;
}

export const getSystemProviderKeysManage = async (provider) => {
    const response = await api.get(`/settings/system/manage/provider/${encodeURIComponent(provider)}/keys`);
    return response.data;
}

export const setSystemProviderKeysManage = async (provider, keys = [], strategy = null, weights = null) => {
    const payload = {
        keys,
        ...(strategy ? { strategy } : {}),
        ...(Array.isArray(weights) ? { weights } : {}),
    };
    const response = await api.post(`/settings/system/manage/provider/${encodeURIComponent(provider)}/keys`, payload);
    return response.data;
}

export const deleteSystemSettingManage = async (settingId) => {
    const response = await api.delete(`/settings/system/manage/${settingId}`);
    return response.data;
}

export const listTaskDefaultApisManage = async () => {
    const response = await api.get('/settings/system/manage/task-default-apis');
    return response.data;
}

export const createTaskDefaultApiManage = async (payload) => {
    const response = await api.post('/settings/system/manage/task-default-apis', payload || {});
    return response.data;
}

export const updateTaskDefaultApiManage = async (taskCategory, payload) => {
    const response = await api.post(`/settings/system/manage/task-default-apis/${encodeURIComponent(taskCategory)}`, payload || {});
    return response.data;
}

export const deleteTaskDefaultApiManage = async (taskCategory) => {
    const response = await api.delete(`/settings/system/manage/task-default-apis/${encodeURIComponent(taskCategory)}`);
    return response.data;
}

export const listSystemApiBillingRulesManage = async (systemApiId) => {
    const response = await api.get(`/settings/system/manage/${systemApiId}/billing-rules`, {
        params: { _ts: Date.now() },
        headers: {
            'Cache-Control': 'no-cache',
            Pragma: 'no-cache',
        },
    });
    return response.data;
}

export const listSystemApiBillingRulesBatchManage = async (systemApiIds = []) => {
    const ids = (Array.isArray(systemApiIds) ? systemApiIds : [])
        .map((id) => Number(id || 0))
        .filter((id) => Number.isFinite(id) && id > 0);
    const key = buildSingleFlightKey('GET:/settings/system/manage/billing-rules', {
        system_api_ids: ids.join(',') || '',
    });
    return runSingleFlight(key, async () => {
        const response = await api.get('/settings/system/manage/billing-rules', {
            params: {
                ...(ids.length ? { system_api_ids: ids.join(',') } : {}),
                _ts: Date.now(),
            },
            headers: {
                'Cache-Control': 'no-cache',
                Pragma: 'no-cache',
            },
        });
        return response.data;
    });
}

export const createSystemApiBillingRuleManage = async (systemApiId, payload) => {
    const response = await api.post(`/settings/system/manage/${systemApiId}/billing-rules`, payload);
    return response.data;
}

export const updateSystemApiBillingRuleManage = async (ruleId, payload) => {
    const response = await api.post(`/settings/system/manage/billing-rules/${ruleId}`, payload);
    return response.data;
}

export const deleteSystemApiBillingRuleManage = async (ruleId) => {
    const response = await api.delete(`/settings/system/manage/billing-rules/${ruleId}`);
    return response.data;
}

export const deleteSystemApiBillingRulesBatchManage = async (ruleIds = []) => {
    const ids = (Array.isArray(ruleIds) ? ruleIds : [])
        .map((id) => Number(id || 0))
        .filter((id) => Number.isFinite(id) && id > 0);
    if (!ids.length) {
        return { ok: true, deleted_count: 0, deleted_ids: [], missing_ids: [] };
    }
    const response = await api.delete('/settings/system/manage/billing-rules', {
        params: {
            rule_ids: ids.join(','),
        },
    });
    return response.data;
}

export const resetSystemApiBillingRuleChargeMultipliersManage = async (payload = {}) => {
    const response = await api.post('/settings/system/manage/billing-rules/reset-charge-multiplier', payload || {});
    return response.data;
}

export const recomputeSystemApiPriceCacheManage = async (systemApiIds = []) => {
    const ids = (Array.isArray(systemApiIds) ? systemApiIds : [])
        .map((id) => Number(id || 0))
        .filter((id) => Number.isFinite(id) && id > 0);
    const response = await api.post('/settings/system/manage/price-cache/recompute', null, {
        params: {
            ...(ids.length ? { system_api_ids: ids.join(',') } : {}),
        },
    });
    return response.data;
}

// provider_key_pool CRUD
export const listProviderKeyPools = async () => {
    const response = await api.get('/settings/system/manage/provider-key-pools');
    return response.data;
}

export const createProviderKeyPool = async (payload) => {
    const response = await api.post('/settings/system/manage/provider-key-pools', payload);
    return response.data;
}

export const updateProviderKeyPool = async (poolId, payload) => {
    const response = await api.post(`/settings/system/manage/provider-key-pools/${poolId}`, payload);
    return response.data;
}

export const deleteProviderKeyPool = async (poolId) => {
    const response = await api.delete(`/settings/system/manage/provider-key-pools/${poolId}`);
    return response.data;
}

export const listOssProviderPools = async () => {
    const response = await api.get('/settings/system/manage/oss-provider-pools');
    return response.data;
}

export const createOssProviderPool = async (payload) => {
    const response = await api.post('/settings/system/manage/oss-provider-pools', payload);
    return response.data;
}

export const updateOssProviderPool = async (poolId, payload) => {
    const response = await api.post(`/settings/system/manage/oss-provider-pools/${poolId}`, payload);
    return response.data;
}

export const deleteOssProviderPool = async (poolId) => {
    const response = await api.delete(`/settings/system/manage/oss-provider-pools/${poolId}`);
    return response.data;
}

export const listKieStandardValuesManage = async (params = {}) => {
    const response = await api.get('/settings/system/manage/kie-standard-values', {
        params: {
            ...params,
            _ts: Date.now(),
        },
        headers: {
            'Cache-Control': 'no-cache',
            Pragma: 'no-cache',
        },
    });
    return response.data;
}

let _cachedKieStandardValueOptions = null;
let _cachedKieStandardValueOptionsTime = 0;
export const getKieStandardValueOptions = async (params = {}) => {
    if (_cachedKieStandardValueOptions && Date.now() - _cachedKieStandardValueOptionsTime < 10 * 60 * 1000) {
        return _cachedKieStandardValueOptions;
    }
    const response = await api.get('/settings/system/kie-standard-values/options', {
        params: {
            ...params,
            _ts: Date.now(),
        },
        headers: {
            'Cache-Control': 'no-cache',
            Pragma: 'no-cache',
        },
    });
    _cachedKieStandardValueOptions = response.data;
    _cachedKieStandardValueOptionsTime = Date.now();
    return response.data;
}

export const getProjectCreateOptionsCatalog = async () => {
    const response = await api.get('/settings/system/project-create-options', {
        params: { _ts: Date.now() },
        headers: {
            'Cache-Control': 'no-cache',
            Pragma: 'no-cache',
        },
    });
    return response.data;
}

export const listKieStandardMappingsManage = async (params = {}) => {
    const response = await api.get('/settings/system/manage/kie-standard-mappings', {
        params: {
            ...params,
            _ts: Date.now(),
        },
        headers: {
            'Cache-Control': 'no-cache',
            Pragma: 'no-cache',
        },
    });
    return response.data;
}

export const createKieStandardMappingManage = async (payload) => {
    const response = await api.post('/settings/system/manage/kie-standard-mappings', payload || {});
    return response.data;
}

export const updateKieStandardMappingManage = async (mappingId, payload) => {
    const response = await api.post(`/settings/system/manage/kie-standard-mappings/${mappingId}`, payload || {});
    return response.data;
}

export const deleteKieStandardMappingManage = async (mappingId) => {
    const response = await api.delete(`/settings/system/manage/kie-standard-mappings/${mappingId}`);
    return response.data;
}

export const inferKieStandardMappingBillingRelatedManage = async (provider = 'kie') => {
    const response = await api.post('/settings/system/manage/kie-standard-mappings/infer-billing-related', null, {
        params: { provider },
    });
    return response.data;
}

export const exportKieDataDictionaryMappings = async (params = {}) => {
    const response = await api.get('/kie/data-dictionary/mappings/export', {
        params: {
            provider: 'kie',
            include_csv: true,
            ...params,
            _ts: Date.now(),
        },
        headers: {
            'Cache-Control': 'no-cache',
            Pragma: 'no-cache',
        },
    });
    return response.data;
}

export const importKieDataDictionaryMappings = async (payload) => {
    const response = await api.post('/kie/data-dictionary/mappings/import', payload || {});
    return response.data;
}

export const exportKieDataDictionaryValues = async (params = {}) => {
    const response = await api.get('/kie/data-dictionary/values/export', {
        params: {
            include_csv: true,
            ...params,
            _ts: Date.now(),
        },
        headers: {
            'Cache-Control': 'no-cache',
            Pragma: 'no-cache',
        },
    });
    return response.data;
}

export const importKieDataDictionaryValues = async (payload) => {
    const response = await api.post('/kie/data-dictionary/values/import', payload || {});
    return response.data;
}

export const exportKieDataDictionaryBundle = async (params = {}) => {
    const response = await api.get('/kie/data-dictionary/bundle/export', {
        params: {
            include_csv: true,
            ...params,
            _ts: Date.now(),
        },
        headers: {
            'Cache-Control': 'no-cache',
            Pragma: 'no-cache',
        },
    });
    return response.data;
}

export const importKieDataDictionaryBundle = async (payload) => {
    const response = await api.post('/kie/data-dictionary/bundle/import', payload || {});
    return response.data;
}

export const exportSystemSettingsManage = async () => {
    const response = await api.get('/settings/system/manage/export');
    return response.data;
}

export const exportSystemSettingsToSeed = async () => {
    const response = await api.post('/settings/system/manage/export-seed');
    return response.data;
}

export const importSystemSettingsManage = async (payload) => {
    const response = await api.post('/settings/system/manage/import', payload);
    return response.data;
}

export const exportSystemProviderBundleManage = async () => {
    const response = await api.get('/settings/system/manage/provider-bundle/export');
    return response.data;
}

export const importSystemProviderBundleManage = async (payload) => {
    const response = await api.post('/settings/system/manage/provider-bundle/import', payload);
    return response.data;
}

export const validateSystemProviderBundleManage = async (payload) => {
    const response = await api.post('/settings/system/manage/provider-bundle/validate', payload);
    return response.data;
};

export const exportSystemConfigSyncBundleManage = async () => {
    const response = await api.get('/settings/system/manage/sync/export');
    return response.data;
}

export const importSystemConfigSyncBundleManage = async (payload) => {
    const response = await api.post('/settings/system/manage/sync/import', payload);
    return response.data;
}

export const getAdminRuntimeLogFiles = async () => {
    const response = await api.get('/admin/runtime-logs/files');
    return response.data;
}

export const getLlmCallLogs = async (params = {}) => {
    const { limit = 100, offset = 0, provider, tag } = params;
    let url = `/admin/llm_logs?limit=${limit}&offset=${offset}`;
    if (provider) url += `&provider=${encodeURIComponent(provider)}`;
    if (tag) url += `&tag=${encodeURIComponent(tag)}`;
    const response = await api.get(url);
    return response.data;
}

export const getLlmCallLog = async (logId) => {
    const response = await api.get(`/admin/llm_logs/${logId}`);
    return response.data;
}

export const cleanLlmLogs = async (days = 3) => {
    const response = await api.delete(`/admin/llm_logs/clean?days=${days}`);
    return response.data;
}

export const getAdminRuntimeLogView = async (params = {}) => {
    const response = await api.get('/admin/runtime-logs/view', { params });
    return response.data;
}

export const getAdminStorageUsage = async () => {
    const response = await api.get('/admin/storage-usage');
    return response.data;
};

export const getAdminExpiredFiles = async () => {
    const response = await api.get('/admin/storage-usage/expired');
    return response.data;
};

export const remindAdminExpiredFiles = async (userIds = null) => {
    const response = await api.post('/admin/storage-usage/expired/remind', { user_ids: userIds });
    return response.data;
};

export const deleteAdminExpiredFiles = async (userIds = null) => {
    const response = await api.post('/admin/storage-usage/expired/delete', { user_ids: userIds });
    return response.data;
};

export const getAdminOrphanFiles = async () => {
    const response = await api.get('/admin/storage-usage/orphan');
    return response.data;
};

export const deleteAdminOrphanFiles = async (userIds = null) => {
    const response = await api.post('/admin/storage-usage/orphan/delete', { user_ids: userIds });
    return response.data;
};

export const getAdminProjectRetentionCandidates = async (params = {}) => {
    const response = await api.get('/admin/project-retention/candidates', { params });
    return response.data;
};

export const purgeAdminProjectRetention = async (payload = {}) => {
    const response = await api.post('/admin/project-retention/purge', payload || {});
    return response.data;
};

export const getAdminBillingReconcileCandidates = async (params = {}) => {
    const response = await api.get('/admin/billing-reconcile/candidates', { params });
    return response.data;
};

export const runAdminBillingReconcile = async (payload = {}) => {
    const response = await api.post('/admin/billing-reconcile/run', payload || {});
    return response.data;
};

export const getAdminMaintenanceConfig = async () => {
    const response = await api.get('/admin/maintenance-config');
    return response.data;
};

export const updateAdminMaintenanceConfig = async (payload = {}) => {
    const response = await api.post('/admin/maintenance-config', payload || {});
    return response.data;
};

let _cachedMaintenanceStatus = null;
let _cachedMaintenanceStatusTime = 0;
export const getMaintenanceStatus = async () => {
    if (_cachedMaintenanceStatus && Date.now() - _cachedMaintenanceStatusTime < 30 * 1000) {
        return _cachedMaintenanceStatus;
    }
    const response = await api.get('/admin/maintenance-status', {
        skipAuthRedirect: true,
        headers: {
            'Cache-Control': 'no-cache',
            Pragma: 'no-cache',
        },
    });
    _cachedMaintenanceStatus = response.data;
    _cachedMaintenanceStatusTime = Date.now();
    return response.data;
};

export const fetchUnreferencedAssetIds = async (params = {}) => {
    const response = await api.get('/assets/unreferenced-ids', { params });
    return response.data;
}

export const getEffectiveSettingSnapshot = async (params = {}) => {
    const response = await api.get('/settings/effective', { params });
    return response.data;
}

export const updateSetting = async (data) => {
    const response = await api.post('/settings', data);
    return response.data;
}

export const deleteSetting = async (id) => {
    const response = await api.delete(`/settings/${id}`);
    return response.data;
}

export const resolveScriptAnalysisSystemApiId = (functionName = 'script_analysis', systemApiId = null) => {
    const explicit = Number(systemApiId || 0);
    if (explicit > 0) return explicit;
    const fn = String(functionName || '').trim();
    if (fn.startsWith('script_analysis')) {
        return Number(localStorage.getItem('func_api_script_analysis') || 0) || null;
    }
    if (fn) {
        return Number(localStorage.getItem(`func_api_${fn}`) || 0) || null;
    }
    return Number(localStorage.getItem('func_api_script_analysis') || 0) || null;
};

export const checkEnvironmentImageConsistency = async (entityId, { prompt, note, imageUrl, whiteModelUrl, whiteModelScope, whiteModelPosition, systemApiId } = {}) => {
    const finalApiId = systemApiId || resolveScriptAnalysisSystemApiId('script_analysis', null);
    const params = new URLSearchParams();
    if (finalApiId) params.append('system_api_id', String(finalApiId));
    let url = `/entities/${entityId}/environment-consistency`;
    const qs = params.toString();
    if (qs) url += `?${qs}`;
    const image = String(imageUrl || '').trim();
    const whiteModel = String(whiteModelUrl || '').trim();
    const response = await api.post(url, {
        prompt: String(prompt || ''),
        note: String(note || '').trim(),
        ...(image ? { image_url: image } : {}),
        ...(whiteModel ? {
            white_model_url: whiteModel,
            white_model_scope: String(whiteModelScope || '').trim(),
            white_model_position: String(whiteModelPosition || '').trim(),
        } : {}),
    });
    return response.data;
};

export const analyzeEntityImage = async (entityId, functionName = null, systemApiId = null, options = {}) => {
    try {
        const resolvedFunctionName = String(functionName || 'script_analysis').trim() || 'script_analysis';
        const normalizedFunctionName = resolvedFunctionName.startsWith('script_analysis')
            ? 'script_analysis'
            : resolvedFunctionName;
        let finalApiId = systemApiId;
        if (!finalApiId) {
            finalApiId = resolveScriptAnalysisSystemApiId(normalizedFunctionName, null);
        }
        let url = `/entities/${entityId}/analyze`;
        const params = new URLSearchParams();
        if (finalApiId) {
            params.append('system_api_id', finalApiId);
        }
        params.append('feature_name', normalizedFunctionName);
        if (options.background) {
            params.append('bg', 'true');
        }
        const qs = params.toString();
        if (qs) {
            url += `?${qs}`;
        }
        const response = await api.post(url);
        return response.data;
    } catch (e) {
        console.error(`[API FAIL] analyzeEntityImage failed:`, e);
        throw e;
    }
}

export default api;


// --- Assets ---
export const fetchAssets = async (params = {}) => {
    const config = {};
    if (typeof params === 'string') {
        config.params = { type: params };
    } else {
        config.params = params;
    }
    const response = await api.get('/assets/', config);
    return response.data;
};

export const createAsset = async (data) => {
    const response = await api.post('/assets/', data);
    return response.data;
};

export const uploadAsset = async (data, optionalData = {}) => {
    let payload = data;
    // Auto-wrap File object in FormData
    if (data instanceof File) {
        payload = new FormData();
        payload.append('file', data);
        // Append optional metadata
        Object.keys(optionalData).forEach(key => {
            if (optionalData[key]) payload.append(key, optionalData[key]);
        });
    }
    const response = await api.post('/assets/upload', payload);
    return response.data;
};

export const deleteAsset = async (id) => {
    const response = await api.delete(`/assets/${id}`);
    return response.data;
};

export const deleteAssetsBatch = async (ids) => {
    const response = await api.post('/assets/batch-delete', ids);
    return response.data;
};

export const updateAsset = async (id, data) => {
    const response = await api.put(`/assets/${id}`, data);
    return response.data;
};

export const probeAssetMetadata = async (id, { overwrite = false } = {}) => {
    const response = await api.post(`/assets/${id}/probe-metadata`, null, {
        params: { overwrite: overwrite ? 'true' : 'false' },
    });
    return response.data;
};

export const backfillAssetsMetadata = async (payload = {}) => {
    const response = await api.post('/assets/backfill-metadata', payload);
    return response.data;
};

export const markAssetAsCurrentProjectAsset = async (id) => {
    const response = await api.post(`/assets/${id}/mark-current`);
    return response.data;
};

export const analyzeAssetImage = async (input) => {
    const payload = (input && typeof input === 'object' && !Array.isArray(input))
        ? { ...input }
        : { asset_id: input };
    const functionName = String(payload.function_name || 'script_analysis').trim() || 'script_analysis';
    payload.function_name = functionName.startsWith('script_analysis') ? 'script_analysis' : functionName;
    if (!Number(payload.system_api_id || 0)) {
        payload.system_api_id = resolveScriptAnalysisSystemApiId(payload.function_name, null);
    }
    const response = await api.post('/assets/analyze', payload);
    return response.data;
};

export const rebindShotMediaAssets = async (payload = {}) => {
    const response = await api.post('/assets/rebind-shot-media', payload);
    return response.data;
};

export const persistShotMedia = async (shotId, payload = {}) => {
    const response = await api.post(`/shots/${Number(shotId)}/persist-media`, {
        slot: payload.slot || 'video',
        ...(payload.source_url ? { source_url: payload.source_url } : {}),
        ...(payload.provider ? { provider: payload.provider } : {}),
    });
    return response.data;
};

export const cleanupShotVideo = async (shotId, payload = {}) => {
    const response = await api.post(`/shots/${Number(shotId)}/video-cleanup`, {
        action: payload.action || 'remove_bgm',
        ...(payload.source_url ? { source_url: payload.source_url } : {}),
    }, {
        timeout: Number(payload.timeout_ms || 10 * 60 * 1000),
    });
    return response.data;
};

export const fetchFlowerBurnDraft = async (shotId) => {
    const response = await api.get(`/shots/${Number(shotId)}/flower-burn-draft`);
    return response.data;
};

export const burnShotFlowerText = async (shotId, payload = {}) => {
    const response = await api.post(`/shots/${Number(shotId)}/flower-burn`, {
        lines: Array.isArray(payload.lines) ? payload.lines : [],
    }, {
        timeout: Number(payload.timeout_ms || 10 * 60 * 1000),
    });
    return response.data;
};

export const recognizeEditSubtitles = async (episodeId, payload = {}) => {
    const response = await api.post(`/episodes/${episodeId}/edit/subtitles`, payload, {
        timeout: 600000,
    });
    return response.data;
};

export const mergeEditCut = async (episodeId, payload = {}) => {
    const response = await api.post(`/episodes/${episodeId}/edit/merge`, payload, {
        timeout: 30 * 60 * 1000,
    });
    return response.data;
};

export const persistEntityMedia = async (entityId, payload = {}) => {
    const response = await api.post(`/entities/${Number(entityId)}/persist-media`, {
        ...(payload.source_url ? { source_url: payload.source_url } : {}),
    });
    return response.data;
};

export const fetchOssActiveUrlSignatures = async () => {
    const response = await api.get('/storage/oss-active-url-signatures');
    return response.data;
};

export const inspectStorageMediaUrl = async (url) => {
    const response = await api.get('/storage/media-url-inspect', {
        params: { url: String(url || '').trim() },
    });
    return response.data;
};

export const translateText = async (q, from_lang = 'en', to_lang = 'zh') => {
    return await asyncLLMPost('/tools/translate', { q, from_lang, to_lang });
};

export const refinePrompt = async (original_prompt, instruction, type = 'image') => {
    return await asyncLLMPost('/tools/refine_prompt', { original_prompt, instruction, type });
};

export const tuneShotPrompt = async ({ original_prompt, instruction, prompt_lang = 'cn', function_name = 'script_analysis', system_api_id = null } = {}) => {
    let resolvedApiId = system_api_id;
    if (!resolvedApiId) {
        resolvedApiId = Number(localStorage.getItem('func_api_script_analysis')) || null;
    }
    const apiContextStr = localStorage.getItem('__function_api_context');
    if (apiContextStr) {
        try {
            const ctx = JSON.parse(apiContextStr);
            if (ctx?.script_analysis?.system_api_id) {
                resolvedApiId = ctx.script_analysis.system_api_id;
            }
        } catch (e) {
            console.warn('[API] tuneShotPrompt: Failed to parse function API context', e);
        }
    }
    return await asyncLLMPost('/tools/tune_shot_prompt', {
        original_prompt,
        instruction,
        prompt_lang,
        function_name,
        system_api_id: resolvedApiId,
    });
};

export const analyzeScene = async (scriptText, systemPrompt = null, projectMetadata = null, episodeId = null, analysisAttentionNotes = null, reuseSubjectAssets = null, runtimeHooks = null, projectId = null, functionName = 'script_analysis', systemApiId = null, sceneAnalysisMode = null) => {
    const defaultApiId = resolveScriptAnalysisSystemApiId(functionName, systemApiId);
    try {
        console.info('[analyzeScene][routing] submit', {
            function_name: functionName,
            system_api_id: defaultApiId,
            project_id: projectId || null,
            episode_id: episodeId || null,
            scene_analysis_mode: sceneAnalysisMode || null,
        });
    } catch {}
    const payload = {
        text: scriptText,
        system_prompt: systemPrompt,
        include_negative_prompt: true,
        function_name: functionName,
        system_api_id: defaultApiId,
    };
    if (sceneAnalysisMode) {
        payload.scene_analysis_mode = sceneAnalysisMode;
    }
    if (projectId) {
        payload.project_id = projectId;
    }
    if (episodeId) {
        payload.episode_id = episodeId;
    }
    if (projectMetadata) {
        payload.project_metadata = projectMetadata;
    }
    if (analysisAttentionNotes && String(analysisAttentionNotes).trim()) {
        payload.analysis_attention_notes = String(analysisAttentionNotes).trim();
    }
    if (Array.isArray(reuseSubjectAssets) && reuseSubjectAssets.length > 0) {
        payload.reuse_subject_assets = reuseSubjectAssets;
    }
    const analysisTraceId = String(runtimeHooks?.analysisTraceId || runtimeHooks?.requestId || '').trim();
    if (analysisTraceId) {
        payload.analysis_trace_id = analysisTraceId;
    }
    if (runtimeHooks?.analysisFeatures && typeof runtimeHooks.analysisFeatures === 'object') {
        payload.scene_analysis_features = runtimeHooks.analysisFeatures;
    }
    const submitTimeoutRaw = Number(import.meta?.env?.VITE_ANALYZE_SCENE_SUBMIT_TIMEOUT_MS || 600000);
    const submitTimeout = Number.isFinite(submitTimeoutRaw)
        ? Math.max(30000, Math.min(600000, Math.floor(submitTimeoutRaw)))
        : 600000;

    let data = {};
    try {
        data = (await asyncLLMPost('/analyze_scene', payload, {
            timeout: submitTimeout,
            onTaskCreated: runtimeHooks?.onTaskCreated,
            pollOptions: {
                interval: 1200,
                timeout: LLM_POLL_TIMEOUT,
            },
        })) ?? {};
    } catch (error) {
        const noResponse = !error?.response;
        const timeout = String(error?.code || '') === 'ECONNABORTED';
        const detail = buildApiErrorMessage(error);

        if (timeout || noResponse) {
            throw new Error(`AI Scene Analysis submit/poll no response (${submitTimeout}ms): ${detail}`);
        }
        throw new Error(detail || 'Scene analysis failed');
    }

    if (!data || typeof data !== 'object') {
        throw new Error('Scene analysis API returned an invalid response format (not an object). The payload may be too large or the request failed.');
    }

    const explicitSuccess = typeof data?.success === 'boolean' ? data.success : null;
    const statusText = String(data?.status || '').trim().toLowerCase();
    const statusIndicatesError = statusText === 'error' || statusText === 'failed' || statusText === 'fail';

    if (explicitSuccess === false || statusIndicatesError) {
        const detail =
            data?.detail
            || data?.message
            || data?.error
            || data?.reason
            || 'Scene analysis failed';
        throw new Error(String(detail));
    }

    try { window.dispatchEvent(new CustomEvent('aistory:generation-complete', { detail: { type: 'analysis' } })); } catch {}

    return data;
};

export const runScriptAnalysisFlowAnalyzeNode = async (nodeKey, scriptText, systemPrompt = null, projectMetadata = null, episodeId = null, analysisAttentionNotes = null, reuseSubjectAssets = null, runtimeHooks = null, projectId = null, functionName = 'script_analysis', systemApiId = null, sceneAnalysisMode = null) => {
    const resolvedFunctionName = String(functionName || 'script_analysis').startsWith('script_analysis')
        ? 'script_analysis'
        : (functionName || 'script_analysis');
    const defaultApiId = resolveScriptAnalysisSystemApiId(resolvedFunctionName, systemApiId);
    const analyze_payload = {
        text: scriptText,
        system_prompt: systemPrompt,
        include_negative_prompt: true,
        function_name: resolvedFunctionName,
        system_api_id: defaultApiId,
    };
    if (sceneAnalysisMode) analyze_payload.scene_analysis_mode = sceneAnalysisMode;
    if (projectId) analyze_payload.project_id = projectId;
    if (episodeId) analyze_payload.episode_id = episodeId;
    if (projectMetadata) analyze_payload.project_metadata = projectMetadata;
    if (analysisAttentionNotes && String(analysisAttentionNotes).trim()) {
        analyze_payload.analysis_attention_notes = String(analysisAttentionNotes).trim();
    }
    if (Array.isArray(reuseSubjectAssets) && reuseSubjectAssets.length > 0) {
        analyze_payload.reuse_subject_assets = reuseSubjectAssets;
    }
    const subjectIndexText = String(runtimeHooks?.subjectIndexText || runtimeHooks?.subject_index_text || '').trim();
    if (subjectIndexText) {
        analyze_payload.subject_index_text = subjectIndexText;
    }
    const targetSceneIds = Array.isArray(runtimeHooks?.targetSceneIds)
        ? runtimeHooks.targetSceneIds
        : (Array.isArray(runtimeHooks?.target_scene_ids) ? runtimeHooks.target_scene_ids : []);
    const targetSceneId = String(runtimeHooks?.targetSceneId || runtimeHooks?.target_scene_id || '').trim();
    const normalizedTargetSceneIds = [
        ...targetSceneIds.map((sceneId) => String(sceneId || '').trim()).filter(Boolean),
        ...(targetSceneId ? [targetSceneId] : []),
    ].filter((sceneId, index, all) => all.findIndex((item) => item.toLowerCase() === sceneId.toLowerCase()) === index);
    if (normalizedTargetSceneIds.length > 0) {
        analyze_payload.target_scene_ids = normalizedTargetSceneIds;
        analyze_payload.target_scene_id = normalizedTargetSceneIds[0];
    }
    const startFromStep = String(runtimeHooks?.startFromStep || runtimeHooks?.start_from_step || '').trim();
    if (startFromStep) {
        analyze_payload.start_from_step = startFromStep;
    }
    const environmentPlannedText = String(
        runtimeHooks?.environmentPlannedText || runtimeHooks?.environment_planned_text || ''
    ).trim();
    if (environmentPlannedText) {
        analyze_payload.environment_planned_text = environmentPlannedText;
    }
    if (runtimeHooks?.preservePerScene === true || runtimeHooks?.preserve_per_scene === true) {
        analyze_payload.preserve_per_scene = true;
    }
    if (runtimeHooks?.skipEpisodePersist === true || runtimeHooks?.skip_episode_persist === true) {
        // Concurrent Stage 3 category calls share one episode field; frontend merges then persists.
        analyze_payload.skip_episode_persist = true;
    }
    const reextractTarget = String(runtimeHooks?.reextractTarget || runtimeHooks?.reextract_target || '').trim().toLowerCase();
    if (reextractTarget === 'character' || reextractTarget === 'prop') {
        analyze_payload.reextract_target = reextractTarget;
        const originalScript = String(runtimeHooks?.originalScript || runtimeHooks?.original_script || '').trim();
        if (originalScript) analyze_payload.original_script = originalScript;
    }
    const analysisTraceId = String(runtimeHooks?.analysisTraceId || runtimeHooks?.requestId || '').trim();
    if (analysisTraceId) analyze_payload.analysis_trace_id = analysisTraceId;
    if (runtimeHooks?.analysisFeatures && typeof runtimeHooks.analysisFeatures === 'object') {
        analyze_payload.scene_analysis_features = runtimeHooks.analysisFeatures;
    }

    const submitTimeoutRaw = Number(import.meta?.env?.VITE_ANALYZE_SCENE_SUBMIT_TIMEOUT_MS || 600000);
    const submitTimeout = Number.isFinite(submitTimeoutRaw)
        ? Math.max(30000, Math.min(600000, Math.floor(submitTimeoutRaw)))
        : 600000;

    let data = {};
    try {
        data = (await asyncLLMPost('/prompts/scene-analysis/flow/run-node', {
            node_key: nodeKey,
            project_id: projectId || null,
            episode_id: episodeId || null,
            function_name: resolvedFunctionName,
            system_api_id: defaultApiId,
            analyze_payload,
        }, {
            timeout: submitTimeout,
            onTaskCreated: runtimeHooks?.onTaskCreated,
            pollOptions: {
                interval: 1200,
                timeout: LLM_POLL_TIMEOUT,
            },
        })) ?? {};
    } catch (error) {
        const noResponse = !error?.response;
        const timeout = String(error?.code || '') === 'ECONNABORTED';
        const detail = buildApiErrorMessage(error);
        if (timeout || noResponse) {
            throw new Error(`Script analysis workflow submit/poll no response (${submitTimeout}ms): ${detail}`);
        }
        throw new Error(detail || 'Script analysis workflow failed');
    }

    // Flow envelope: { status, node_key, result: analyzePayload }. Prefer analyze payload.
    // Do NOT reject on top-level __truncated__ before unwrap — task_manager keeps subjects_json
    // when compacting large asset-design payloads so category import can still proceed.
    let result = data;
    if (data?.result && typeof data.result === 'object') {
        const nested = data.result;
        const looksLikeFlowEnvelope = Boolean(data.node_key || data.executor || data.injection_chain);
        const nestedHasSubjects = Boolean(nested?.subjects_json && typeof nested.subjects_json === 'object');
        const nestedIsAnalyze = nestedHasSubjects
            || typeof nested?.success === 'boolean'
            || typeof nested?.result === 'string'
            || typeof nested?.result_content === 'string';
        if (looksLikeFlowEnvelope || nestedIsAnalyze) {
            result = nested;
        }
    }

    const resolvedSubjectsJson = (
        (result?.subjects_json && typeof result.subjects_json === 'object')
            ? result.subjects_json
            : (
                (result?.result && typeof result.result === 'object' && result.result.subjects_json
                    && typeof result.result.subjects_json === 'object')
                    ? result.result.subjects_json
                    : (
                        (data?.subjects_json && typeof data.subjects_json === 'object')
                            ? data.subjects_json
                            : null
                    )
            )
    );
    const isTruncatedPayload = Boolean(result?.__truncated__ || data?.__truncated__);
    // Hoist preserved subjects_json onto the analyze payload when compact truncation stripped nesting.
    if (resolvedSubjectsJson && !(result?.subjects_json && typeof result.subjects_json === 'object')) {
        result = { ...(result && typeof result === 'object' ? result : {}), subjects_json: resolvedSubjectsJson };
    }
    // Do not hard-throw on truncation: category import can still recover from subjects_json
    // or from remaining result text. Soft-flag so callers can report a precise reason.
    if (isTruncatedPayload) {
        const hasSubjects = Boolean(
            resolvedSubjectsJson
            && typeof resolvedSubjectsJson === 'object'
            && ['characters', 'props', 'environments', 'posters', 'covers'].some(
                (key) => Array.isArray(resolvedSubjectsJson[key]) && resolvedSubjectsJson[key].length > 0
            )
        );
        result = {
            ...(result && typeof result === 'object' ? result : {}),
            __truncated__: true,
            __original_bytes__: result?.__original_bytes__ || data?.__original_bytes__ || undefined,
            __truncated_without_subjects__: !hasSubjects,
        };
    }

    if (!result || typeof result !== 'object') {
        throw new Error('Script analysis workflow returned an invalid response format.');
    }
    const explicitSuccess = typeof result?.success === 'boolean' ? result.success : null;
    const statusText = String(result?.status || '').trim().toLowerCase();
    // Flow envelope uses status=completed; only treat explicit analyze failures as errors.
    if (explicitSuccess === false || statusText === 'error' || statusText === 'failed' || statusText === 'fail') {
        const detail = result?.detail || result?.message || result?.error || result?.reason || 'Script analysis workflow failed';
        throw new Error(String(detail));
    }
    // If still sitting on a flow envelope, hoist nested subjects_json for importers.
    if (!result.subjects_json && result?.result && typeof result.result === 'object' && result.result.subjects_json) {
        result = {
            ...result.result,
            meta: {
                ...(result.result.meta || {}),
                flow_node_key: result.node_key || data?.node_key || null,
            },
        };
    }
    try { window.dispatchEvent(new CustomEvent('aistory:generation-complete', { detail: { type: 'analysis' } })); } catch {}
    return result;
};

export const fetchProjectSubjectInventoryPrompt = async (projectId, episodeId = null) => {
    try {
        const params = {};
        const scopedEpisodeId = Number(episodeId || 0);
        if (Number.isFinite(scopedEpisodeId) && scopedEpisodeId > 0) {
            params.episode_id = scopedEpisodeId;
        }
        const response = await api.get(`/projects/${projectId}/subject_inventory_prompt`, { params });
        return response.data;
    } catch (error) {
        console.error("Failed to load subject inventory prompt:", error);
        return null;
    }
};

export const fetchPrompt = async (filename) => {
    try {
        const response = await api.get(`/prompts/${filename}`);
        return response.data;
    } catch (error) {
        const status = Number(error?.response?.status || 0);
        const detail = buildApiErrorMessage(error) || `Failed to load prompt '${filename}'`;
        const debugPayload = error?.response?.data?.detail?.debug || error?.response?.data?.debug || null;
        const debugSummary = summarizePromptDebug(debugPayload);
        const message = [
            `Prompt '${filename}' load failed`,
            status ? `(HTTP ${status})` : '',
            `: ${detail}`,
            debugSummary ? ` | ${debugSummary}` : '',
        ].join('');
        const wrapped = new Error(message);
        wrapped.status = status;
        wrapped.filename = filename;
        wrapped.detail = detail;
        wrapped.debug = debugPayload;
        throw wrapped;
    }
};

export const savePrompt = async (filename, content) => {
    const response = await api.put(`/prompts/${filename}`, {
        content: String(content ?? ''),
    });
    return response.data;
};

export const fetchPromptSkills = async () => {
    const response = await api.get('/prompts/skills');
    return response.data;
};

export const fetchPromptSkillDetail = async (skillId) => {
    const response = await api.get(`/prompts/skills/${encodeURIComponent(skillId)}`);
    return response.data;
};

export const fetchMe = async () => {
    return runSingleFlight('GET:/users/me', async () => {
        const response = await api.get('/users/me');
        return response.data;
    });
};

export const fetchProjectBillingStats = async (projectId) => {
    const response = await api.get(`/billing/project/${projectId}/stats`);
    return response.data;
};

export const updateMyProfile = async (payload) => {
    const response = await api.put('/users/me/profile', payload || {});
    return response.data;
};

export const updateMyPassword = async (payload) => {
    const response = await api.put('/users/me/password', payload || {});
    return response.data;
};

export const uploadMyAvatar = async (file) => {
    const form = new FormData();
    form.append('file', file);
    const response = await api.post('/users/me/avatar', form, {
        headers: { 'Content-Type': 'multipart/form-data' }
    });
    return response.data;
};

// Prompt Helper Export
export const injectEntityFeatures = (prompt, entities = []) => {
    let text = prompt || '';
    const safeEntities = Array.isArray(entities) ? entities : [];
    const injectedEntities = new Set();
    const subjectRefIndexMap = new Map();
    const refs = [];

    const isSubjectEntity = (entity) => {
        const typeValue = String(entity?.type || '').trim().toLowerCase();
        return typeValue === 'subject' || typeValue === 'character' || typeValue === 'char';
    };

    const promptTokens = String(text || '').match(/[\[【\{｛]([\s\S]*?)[\]】\}｝]/g) || [];
    for (const token of promptTokens) {
        const cleanKey = normalizeEntityToken(token);
        const entity = safeEntities.find((candidate) => entityTokenMatchesName(candidate, cleanKey));
        if (!entity || !isSubjectEntity(entity)) continue;
        const imageUrl = String(entity?.image_url || '').trim();
        if (!imageUrl) continue;
        if (!refs.includes(imageUrl)) refs.push(imageUrl);
        subjectRefIndexMap.set(String(entity?.id || ''), refs.indexOf(imageUrl) + 1);
    }

    const regex = /[\[【\{｛]([\s\S]*?)[\]】\}｝]/g;

    text = text.replace(regex, (match, name, offset, source) => {
        const cleanKey = normalizeEntityToken(name);
        if (!cleanKey) return match;

        const tail = source.slice(offset + match.length);
        if (/^['’]s\b/i.test(tail)) return match;
        if (/^\s*[\(（]/.test(tail)) return match;

        const entity = safeEntities.find((candidate) => entityTokenMatchesName(candidate, cleanKey));

        if (!entity) return match;

        const entityId = String(entity?.id || '');
        const refNo = isSubjectEntity(entity) ? subjectRefIndexMap.get(entityId) : null;
        if (injectedEntities.has(cleanKey)) {
            return refNo ? `${match}(ref_image_url: #${refNo})` : match;
        }

        injectedEntities.add(cleanKey);

        const rawDesc = entity.anchor_description || entity.description || '';
        const cleanDesc = String(rawDesc).replace(/[\r\n]+/g, ' ').trim().substring(0, 300);
        const anchorWithRef = [cleanDesc, refNo ? `ref_image_url: #${refNo}` : ''].filter(Boolean).join(' | ');
        return anchorWithRef ? `${match}(${anchorWithRef})` : match;
    });

    return text;
};

// Billing API
export const estimateVideoCredits = async (payload = {}) => (
    await api.post('/billing/estimate/video', payload || {})
).data;

export const getBillingOptions = async () => (await api.get('/billing/options')).data;
export const getBillingFeaturePricing = async () => (await api.get('/billing/feature-pricing')).data;
export const updateBillingFeaturePricing = async (featurePricing) => (await api.put('/billing/feature-pricing', { feature_pricing: featurePricing || {} })).data;
export const getBillingDefaultApiPricing = async () => (await api.get('/billing/default-api-pricing')).data;
export const updateBillingDefaultApiPricing = async (defaultApiPricing, contentFallbackPricing) => {
    const payload = { default_api_pricing: defaultApiPricing || {} };
    if (contentFallbackPricing !== undefined) {
        payload.content_fallback_pricing = contentFallbackPricing;
    }
    return (await api.put('/billing/default-api-pricing', payload)).data;
};
export const getAdminUsersPage = async (page = 1, pageSize = 20, q = '') => {
    const params = new URLSearchParams({
        page: String(page),
        page_size: String(pageSize),
    });
    const keyword = String(q || '').trim();
    if (keyword) params.set('q', keyword);
    return (await api.get(`/users/page?${params.toString()}`)).data;
};

export const getAdminGroupsPage = async (page = 1, pageSize = 20) => (
    await api.get(`/groups/page?page=${encodeURIComponent(page)}&page_size=${encodeURIComponent(pageSize)}&t=${Date.now()}`)
).data;

export const updateAdminGroup = async (groupId, data) => (
    await api.put(`/groups/${groupId}`, data)
).data;

export const updateAdminGroupCredits = async (groupId, credits, mode = 'set') => (
    await api.post(`/groups/${groupId}/credits`, { amount: credits, mode })
).data;

export const allocateGroupCredits = async (groupId, payload) => (
    await api.post(`/groups/${groupId}/credits/allocate`, payload || {})
).data;

export const deleteAdminGroup = async (groupId) => (
    await api.delete(`/groups/${groupId}`)
).data;

export const updateGroupMember = async (groupId, userId, data) => (
    await api.put(`/groups/${groupId}/members/${userId}`, data)
).data;

export const removeGroupMember = async (groupId, userId) => (
    await api.delete(`/groups/${groupId}/members/${userId}`)
).data;
export const getAgentToolPolicy = async () => (await api.get('/settings/system/agent/tools-policy')).data;
export const updateAgentToolPolicy = async (payload = {}) => (await api.put('/settings/system/agent/tools-policy', payload || {})).data;
export const getBillingRuleResetConfigManage = async () => (await api.get('/settings/system/manage/billing-rules/reset-config')).data;
export const updateBillingRuleResetConfigManage = async (payload = {}) => (await api.put('/settings/system/manage/billing-rules/reset-config', payload || {})).data;
export const getAssetImageRatioConfigManage = async () => (await api.get('/settings/system/manage/asset-image-ratio-config')).data;
export const updateAssetImageRatioConfigManage = async (payload = {}) => (await api.put('/settings/system/manage/asset-image-ratio-config', payload || {})).data;
export const getSceneAnalysisConfigManage = async () => (await api.get('/settings/system/manage/scene-analysis-config')).data;
export const updateSceneAnalysisConfigManage = async (payload = {}) => (await api.put('/settings/system/manage/scene-analysis-config', payload || {})).data;
export const getScriptAnalysisFlowConfigManage = async () => (await api.get('/settings/system/manage/script-analysis-flow-config')).data;
export const updateScriptAnalysisFlowConfigManage = async (payload = {}) => (await api.put('/settings/system/manage/script-analysis-flow-config', payload || {})).data;
export const getSceneAnalysisFlowRegistry = async () => (await api.get('/prompts/scene-analysis/flow-registry')).data;
export const previewSceneAnalysisFlowPlan = async (payload = {}) => (await api.post('/prompts/scene-analysis/flow-plan', payload || {})).data;
export const runSceneAnalysisFlowNode = async (payload = {}) => {
    const enrichedPayload = { ...(payload || {}) };
    enrichedPayload.function_name = enrichedPayload.function_name || 'script_analysis';
    if (!enrichedPayload.system_api_id) {
        enrichedPayload.system_api_id = Number(localStorage.getItem('func_api_script_analysis')) || null;
    }
    const apiContextStr = localStorage.getItem('__function_api_context');
    if (apiContextStr) {
        try {
            const ctx = JSON.parse(apiContextStr);
            if (ctx['script_analysis'] && ctx['script_analysis'].system_api_id) {
                enrichedPayload.system_api_id = ctx['script_analysis'].system_api_id;
            }
        } catch (e) {
            console.warn('[API] runSceneAnalysisFlowNode: Failed to parse function API context', e);
        }
    }
    return (await api.post('/prompts/scene-analysis/flow/run-node', enrichedPayload)).data;
};
export const ingestDerivedEnvironmentsFromFraming = async (payload = {}) => (
    await api.post('/prompts/scene-analysis/flow/ingest-derived-environments', payload || {})
).data;
export const syncSceneUnitsProgress = async (payload = {}) => (await api.post('/prompts/scene-analysis/progress/sync-scene-units', payload || {})).data;
export const resetSceneOrchestrationProgress = async (payload = {}) => (await api.post('/prompts/scene-analysis/progress/reset-scene-orchestration', payload || {})).data;
export const resetEpisodeAnalysisProgress = async (payload = {}) => (await api.post('/prompts/scene-analysis/progress/reset-episode', payload || {})).data;
export const reportStoryboardGenerationFailed = async (payload = {}) => (await api.post('/prompts/scene-analysis/progress/storyboard-failed', payload || {})).data;
export const reportStoryboardGenerationStarted = async (payload = {}) => (await api.post('/prompts/scene-analysis/progress/storyboard-started', payload || {})).data;
export const reportStoryboardGenerationApplied = async (payload = {}) => (await api.post('/prompts/scene-analysis/progress/storyboard-applied', payload || {})).data;
export const resetStoryboardGenerationProgress = async (payload = {}) => (await api.post('/prompts/scene-analysis/progress/storyboard-reset', payload || {})).data;
export const getEpisodeProgressSnapshot = async (episodeId, options = {}) => {
    const params = {};
    if (options?.includeBodies) params.include_bodies = true;
    return (await api.get(`/prompts/scene-analysis/progress/episodes/${episodeId}`, {
        params: Object.keys(params).length ? params : undefined,
    })).data;
};
export const fetchEpisodeProgressNodeBody = async (episodeId, { sceneId = '', nodeName = 'scene_subskill_scene' } = {}) => (
    await api.get(`/prompts/scene-analysis/progress/episodes/${episodeId}/node-body`, {
        params: {
            scene_id: String(sceneId || ''),
            node_name: String(nodeName || 'scene_subskill_scene'),
        },
    })
).data;
export const fetchEpisodeStageSlots = async (episodeId, keys, sceneId = '') => {
    const keyText = Array.isArray(keys) ? keys.join(',') : String(keys || '');
    const params = { keys: keyText };
    const scene = String(sceneId || '').trim();
    if (scene) params.scene_id = scene;
    return (await api.get(`/episodes/${episodeId}/stage-slots`, { params })).data;
};
export const cancelRunningSceneAnalysis = async (payload = {}) => (
    await api.post('/prompts/scene-analysis/progress/cancel-running', payload || {})
).data;
export const getProjectProgressOverview = async (projectId) => (await api.get(`/prompts/scene-analysis/progress/projects/${projectId}/overview`)).data;
export const getProjectProgressIssues = async (projectId, params = {}) => (await api.get(`/prompts/scene-analysis/progress/projects/${projectId}/issues`, { params: params || {} })).data;
export const resolveProjectProgressIssue = async (issueId) => (await api.post('/prompts/scene-analysis/progress/issues/resolve', { issue_id: issueId })).data;
export const autoOrchestrateSceneProgress = async (payload = {}) => {
    const enrichedPayload = { ...(payload || {}) };
    enrichedPayload.function_name = enrichedPayload.function_name || 'script_analysis';
    if (!enrichedPayload.system_api_id) {
        enrichedPayload.system_api_id = Number(localStorage.getItem('func_api_script_analysis')) || null;
    }
    return (await api.post('/prompts/scene-analysis/progress/auto-orchestrate', enrichedPayload)).data;
};
export const reconcileSceneAnalysisProgress = async (payload = {}) => (await api.post('/prompts/scene-analysis/progress/reconcile', payload || {})).data;
export const getProjectCostEstimationConfigManage = async () => (await api.get('/settings/system/manage/project-cost-estimation-config')).data;
export const updateProjectCostEstimationConfigManage = async (payload = {}) => (await api.put('/settings/system/manage/project-cost-estimation-config', payload || {})).data;
export const updateProjectCreateOptionsConfigManage = async (payload = {}) => (await api.put('/settings/system/manage/project-create-options', payload || {})).data;
export const getProjectCostEstimation = async (projectId, options = {}) => {
    const response = await api.get(`/projects/${projectId}/cost_estimation`, {
        params: options?.refresh ? { refresh: true } : {},
        skipAuthRedirect: true,
    });
    return response.data;
};
export const recomputeProjectCostEstimation = async (projectId) => (await api.post(`/projects/${projectId}/cost_estimation/recompute`)).data;
export const recomputeEpisodeCostEstimation = async (projectId, episodeId) => (await api.post(`/projects/${projectId}/episodes/${episodeId}/cost_estimation/recompute`)).data;
export const recomputeSceneCostEstimation = async (projectId, sceneId) => (await api.post(`/projects/${projectId}/scenes/${sceneId}/cost_estimation/recompute`)).data;
export const getSystemAIAssistantAnalyze = async (payload = {}) => (await api.post('/settings/system/ai-assistant/analyze', payload || {})).data;
export const getSystemAIAssistantApply = async (payload = {}) => (await api.post('/settings/system/ai-assistant/apply', payload || {})).data;
export const aiAssistantExchangeRate = async (payload = {}) => (await api.post('/settings/system/ai-assistant/tools/exchange-rate', payload || {})).data;
export const aiAssistantFetchPricing = async (payload = {}) => (await api.post('/settings/system/ai-assistant/tools/fetch-pricing', payload || {})).data;
export const getTransactions = async (limit=100, userId=null, taskType=null, provider=null, model=null) => {
    let url = `/billing/transactions?limit=${limit}`;
    if (userId) url += `&user_id=${userId}`;
    if (taskType) url += `&task_type=${taskType}`;
    if (provider) url += `&provider=${provider}`;
    if (model) url += `&model=${model}`;
    const key = buildSingleFlightKey('GET:/billing/transactions', { limit, userId: userId || '', taskType: taskType || '', provider: provider || '', model: model || '' });
    return runSingleFlight(key, async () => (await api.get(url)).data);
};
export const updateUserCredits = async (userId, credits, mode='set') => (await api.post(`/billing/users/${userId}/credits`, { amount: credits, mode })).data;

// -- Routing Config --
export const getApiRoutingConfig = async () => {
    const response = await api.get('/settings/system/api-routing-config');
    return response.data;
};

export const updateApiRoutingConfig = async (payload) => {
    const response = await api.put('/settings/system/api-routing-config', payload);
    return response.data;
};

// -- Function API Configs --
export const getFunctionApiConfigs = async () => {
    const response = await api.get('/settings/system/function_api_configs');
    return response.data;
};

export const updateFunctionApiConfig = async (functionName, payload) => {
    const response = await api.post(`/settings/system/function_api_configs/${functionName}`, payload);
    return response.data;
};

export const syncFunctionApiPricingDescriptions = async () => {
    const response = await api.post('/settings/system/function_api_configs/sync-pricing-descriptions');
    return response.data;
};

export const getAdminQueueTasks = async () => (await api.get('/admin/queue/tasks')).data;
export const getAdminQueueConfig = async () => (await api.get('/admin/queue/config')).data;
export const getAdminQueueStats = async () => (await api.get('/admin/queue/stats')).data;
export const updateAdminQueueConfig = async (payload) => (await api.put('/admin/queue/config', payload)).data;
export const cancelAdminQueueTask = async (jobId) => (await api.post(`/admin/queue/tasks/${jobId}/cancel`)).data;
export const cancelAllQueuedAdminTasks = async () => (await api.post('/admin/queue/tasks/cancel-queued')).data;
export const purgeAdminQueueTasksOlderThan = async () => (await api.post('/admin/queue/tasks/purge-older-than')).data;

export const getAdminMemoryStats = async (params = {}) =>
    (await api.get('/admin/memory-stats', { params })).data;
export const postAdminMemoryReclaim = async (payload = {}) =>
    (await api.post('/admin/memory-reclaim', payload)).data;
export const postAdminMemoryTracemalloc = async (payload = {}) =>
    (await api.post('/admin/memory-tracemalloc', payload)).data;

export const getApiRoutingMode = async () => {
    const response = await api.get('/settings/system/api_routing_mode');
    return response.data;
};

export const updateApiRoutingMode = async (payload) => {
    const response = await api.post('/settings/system/api_routing_mode', payload);
    return response.data;
};

export const exportFunctionApiConfigs = async () => {
    const res = await api.get('/settings/system/function_api_configs/export');
    return res.data;
};

export const importFunctionApiConfigs = async (payload) => {
    const res = await api.post('/settings/system/function_api_configs/import', payload);
    return res.data;
};


export const fetchGroups = async () => {
    const response = await api.get('/groups/me?t=' + Date.now() + '');
    return response.data;
};

export const createGroup = async (data) => {
    const response = await api.post('/groups/', data);
    return response.data;
};

export const fetchGroupMembers = async (groupId) => {
    const response = await api.get('/groups/' + groupId + '/members?t=' + Date.now());
    return response.data;
};

export const addGroupMember = async (groupId, data) => {
    const response = await api.post('/groups/' + groupId + '/members', data);
    return response.data;
};

export const setProjectGroupAllocation = async (projectId, data) => {
    const response = await api.post('/groups/projects/' + projectId + '/allocations', data);
    return response.data;
};

// Invoices
export const apiGetInvoiceProfiles = async () => {
    return handleResponse(await fetchWithAuth(`${API_URL}/api/v1/invoices/profiles`));
};

export const apiCreateInvoiceProfile = async (profile) => {
    return handleResponse(await fetchWithAuth(`${API_URL}/api/v1/invoices/profiles`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(profile)
    }));
};

export const apiRequestInvoice = async (request) => {
    return handleResponse(await fetchWithAuth(`${API_URL}/api/v1/invoices/request`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(request)
    }));
};

export const splitEpisodeScript = async (projectId, episodeId, payload) => {
    const response = await api.post(`/projects/${projectId}/episodes/${episodeId}/split`, payload);
    return response.data;
};


export const generateEntityFromText = async (projectId, entityName, textDesc, model = null, episodeId = null) => {
    const formData = new FormData();
    formData.append('entity_name', entityName);
    formData.append('text_desc', textDesc);
    if (model) formData.append('model', model);
    if (episodeId != null && String(episodeId).trim() !== '') {
        formData.append('episode_id', String(episodeId));
    }
    const response = await api.post(`/projects/${projectId}/entities/llm-text`, formData);
    return response.data;
};

export const generateEntityFromImage = async (projectId, entityName, imageFile, model = null, episodeId = null) => {
    const formData = new FormData();
    formData.append('entity_name', entityName);
    formData.append('file', imageFile);
    if (model) formData.append('model', model);
    if (episodeId != null && String(episodeId).trim() !== '') {
        formData.append('episode_id', String(episodeId));
    }
    const response = await api.post(`/projects/${projectId}/entities/llm-image`, formData);
    return response.data;
};

export const generateEntityDerived = async (projectId, entityName, baseEntityId, deriveDesc, model = null, episodeId = null) => {
    const formData = new FormData();
    formData.append('entity_name', entityName);
    formData.append('base_entity_id', baseEntityId);
    formData.append('derive_desc', deriveDesc);
    if (model) formData.append('model', model);
    if (episodeId != null && String(episodeId).trim() !== '') {
        formData.append('episode_id', String(episodeId));
    }
    const response = await api.post(`/projects/${projectId}/entities/llm-derive`, formData);
    return response.data;
};



export const fetchKbWorks = async (params = {}) => {
    const response = await api.get('/kb/works', { params });
    return response.data;
};

export const createKbWork = async (data) => {
    const response = await api.post('/kb/works', data);
    return response.data;
};

export const fetchKbEntries = async (params = {}) => {
    const response = await api.get('/kb/entries', { params });
    return response.data;
};

export const searchKbEntries = async (payload = {}) => {
    const response = await api.post('/kb/search', payload);
    return response.data;
};

export const searchKbEntriesByImage = async (file, {
    query = '',
    category = null,
    plotSubtype = null,
    topK = 40,
    mode = 'hybrid',
} = {}) => {
    const payload = new FormData();
    payload.append('file', file);
    if (query) payload.append('query', query);
    if (category) payload.append('category', category);
    if (plotSubtype) payload.append('plot_subtype', plotSubtype);
    payload.append('top_k', String(topK));
    payload.append('mode', mode);
    const response = await api.post('/kb/search/image', payload);
    return response.data;
};

export const captionKbEntryMedia = async (entryId, mediaId, { force = true } = {}) => {
    const response = await api.post(`/kb/entries/${entryId}/media/${mediaId}/caption`, null, {
        params: { force: force ? 'true' : 'false' },
    });
    return response.data;
};

export const ingestKbFromWeb = async (payload = {}) => {
    return await asyncLLMPost('/kb/ingest/web', payload);
};

export const ingestKbFromText = async (payload = {}) => {
    return await asyncLLMPost('/kb/ingest/llm', payload);
};

export const updateKbEntryQuality = async (id, data) => {
    const response = await api.post(`/kb/entries/${id}/quality`, data);
    return response.data;
};

export const fetchKbEvalCases = async () => {
    const response = await api.get('/kb/eval/cases');
    return response.data;
};

export const createKbEvalCase = async (data) => {
    const response = await api.post('/kb/eval/cases', data);
    return response.data;
};

export const runKbEval = async (payload = {}) => {
    const response = await api.post('/kb/eval/run', payload);
    return response.data;
};

export const fetchProjectKbCollection = async (projectId) => {
    const response = await api.get(`/kb/projects/${projectId}/collection`);
    return response.data;
};

export const updateProjectKbCollection = async (projectId, data) => {
    const response = await api.put(`/kb/projects/${projectId}/collection`, data);
    return response.data;
};

export const downloadKbImportTemplateCsv = async () => {
    const response = await api.get('/kb/import/template.csv', { responseType: 'blob' });
    return response.data;
};

export const downloadKbImportTemplateJson = async () => {
    const response = await api.get('/kb/import/template.json');
    return response.data;
};

export const importKbFile = async (file, { dryRun = false, autoApprove = false, reindexApproved = true } = {}) => {
    const payload = new FormData();
    payload.append('file', file);
    payload.append('dry_run', dryRun ? 'true' : 'false');
    payload.append('auto_approve', autoApprove ? 'true' : 'false');
    payload.append('reindex_approved', reindexApproved ? 'true' : 'false');
    const response = await api.post('/kb/import', payload);
    return response.data;
};

export const reindexKbEntry = async (id, { sync = false } = {}) => {
    const response = await api.post(`/kb/entries/${id}/reindex`, null, {
        params: { sync: sync ? 'true' : 'false' },
    });
    return response.data;
};

export const fetchKbEntry = async (id) => {
    const response = await api.get(`/kb/entries/${id}`);
    return response.data;
};

export const createKbEntry = async (data) => {
    const response = await api.post('/kb/entries', data);
    return response.data;
};

export const updateKbEntry = async (id, data) => {
    const response = await api.put(`/kb/entries/${id}`, data);
    return response.data;
};

export const deleteKbEntry = async (id) => {
    const response = await api.delete(`/kb/entries/${id}`);
    return response.data;
};

export const reviewKbEntry = async (id, data) => {
    const response = await api.post(`/kb/entries/${id}/review`, data);
    return response.data;
};

export const uploadKbEntryMedia = async (entryId, file, optionalData = {}) => {
    const payload = new FormData();
    payload.append('file', file);
    Object.keys(optionalData || {}).forEach((key) => {
        if (optionalData[key] != null && optionalData[key] !== '') {
            payload.append(key, optionalData[key]);
        }
    });
    const response = await api.post(`/kb/entries/${entryId}/media/upload`, payload);
    return response.data;
};

export const deleteKbEntryMedia = async (entryId, mediaId) => {
    const response = await api.delete(`/kb/entries/${entryId}/media/${mediaId}`);
    return response.data;
};

export const runAdminBillingReconcileSingle = async (payload = {}) => {
    const response = await api.post('/admin/billing-reconcile/single', payload || {});
    return response.data;
};
