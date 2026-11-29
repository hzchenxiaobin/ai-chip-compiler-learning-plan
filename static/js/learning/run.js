/**
 * run.js —— 日课「在线运行」:提交沙箱作业并轮询增量输出。
 * 依赖 api.js 的 LearningAPI(fetch + CSRF)。仅在日课页面挂载。
 */
(function (global) {
    'use strict';

    var POLL_MS = 1200;

    function ready(fn) {
        if (document.readyState !== 'loading') { fn(); }
        else { document.addEventListener('DOMContentLoaded', fn); }
    }

    ready(function () {
        var root = document.querySelector('[data-learning="sandbox"]');
        if (!root) { return; }
        var api = global.LearningAPI;
        var btn = root.querySelector('[data-learning="run-btn"]');
        var outputBox = root.querySelector('[data-learning="run-output"]');
        var statusEl = root.querySelector('[data-learning="run-status"]');
        var metaEl = root.querySelector('[data-learning="run-meta"]');
        var logEl = root.querySelector('[data-learning="run-log"]');
        if (!api || !btn || !outputBox || !logEl) { return; }
        var runUrl = btn.getAttribute('data-run-url') || '';
        var timer = null;

        function setStatus(text, cls) {
            statusEl.textContent = text;
            statusEl.className = 'learning-run-status' + (cls ? ' ' + cls : '');
        }

        function appendOutput(text) {
            if (!text) { return; }
            logEl.textContent += text;
            logEl.scrollTop = logEl.scrollHeight;
        }

        function resetButton(label) {
            btn.disabled = false;
            btn.textContent = label || '↻ 再跑一次';
        }

        function stopWithError(message) {
            clearTimeout(timer);
            setStatus('出错了', 'is-failed');
            appendOutput('\n[错误] ' + message);
            resetButton();
        }

        function finish(data) {
            var duration = '';
            if (data.started_at && data.finished_at) {
                duration = ' · 用时 ' +
                    (data.finished_at - data.started_at).toFixed(1) + ' 秒';
            }
            if (data.status === 'done') {
                setStatus('运行完成(退出码 0)' + duration, 'is-done');
            } else if (data.status === 'timeout') {
                setStatus('运行超时,进程已终止' + duration, 'is-failed');
            } else if (data.status === 'failed') {
                setStatus('运行失败' +
                    (data.exit_code != null ? '(退出码 ' + data.exit_code + ')' : '') +
                    duration, 'is-failed');
            } else {
                setStatus(String(data.status) + duration, '');
            }
            if (data.error) { appendOutput('\n[错误] ' + data.error); }
            if (data.truncated) { appendOutput('\n[输出已截断(超过沙箱上限)]'); }
            resetButton();
        }

        function poll(jobId, since) {
            api.apiFetch('/api/v1/runs/' + encodeURIComponent(jobId) + '/?since=' + since)
                .then(function (res) {
                    if (!res.ok) {
                        var msg = (res.data && res.data.message) || ('HTTP ' + res.status);
                        if (res.status === 404) {
                            stopWithError('作业已过期,请重新运行');
                        } else {
                            stopWithError('查询失败:' + msg);
                        }
                        return;
                    }
                    var data = res.data || {};
                    appendOutput(data.output || '');
                    var nextSince = typeof data.output_len === 'number'
                        ? data.output_len
                        : since + (data.output ? data.output.length : 0);
                    if (data.status === 'pending') {
                        setStatus('排队中…', 'is-running');
                        timer = setTimeout(function () { poll(jobId, nextSince); }, POLL_MS);
                    } else if (data.status === 'running') {
                        setStatus('运行中…(输出实时回显)', 'is-running');
                        if (data.entry) { metaEl.textContent = '入口:' + data.entry; }
                        timer = setTimeout(function () { poll(jobId, nextSince); }, POLL_MS);
                    } else {
                        finish(data);
                    }
                })
                .catch(function () {
                    timer = setTimeout(function () { poll(jobId, since); }, POLL_MS * 3);
                });
        }

        function start() {
            if (timer) { clearTimeout(timer); }
            btn.disabled = true;
            btn.textContent = '运行中…';
            outputBox.hidden = false;
            logEl.textContent = '';
            metaEl.textContent = '';
            setStatus('提交中…', 'is-running');
            api.apiFetch(runUrl, { method: 'POST', body: {} })
                .then(function (res) {
                    if (!res.ok) {
                        var msg = (res.data && res.data.message) || ('HTTP ' + res.status);
                        setStatus('无法启动', 'is-failed');
                        appendOutput('[错误] ' + msg);
                        resetButton('▶ 在线运行本日代码');
                        return;
                    }
                    poll(res.data.job_id, 0);
                })
                .catch(function (err) {
                    stopWithError('网络错误:' + err);
                });
        }

        btn.addEventListener('click', start);
    });
})(window);
