"""Versioned completion-notice overlay; stage112 assets remain byte-for-byte intact."""

from arspectwin.platform.m1_native_jobs_assets import JS as BASE_JS

_OLD_RENDER = "if(view)renderResult();}"
_NEW_RENDER = (
    'if(catalog)el("status").textContent=busy?text[lang].running:'
    '(view&&["completed","completed_with_failures","failed"].includes(view.state.status)?'
    '(lang==="zh"?"当前批次已结束；浏览与导出不会重新计算。":'
    '"Current batch finished; browsing and exports do not recompute."):'
    "text[lang].ready);if(view)renderResult();}"
)
_OLD_POLL = (
    'busy=["queued","running"].includes(data.state.status);'
    "render();if(busy){if(timer)clearTimeout(timer);"
)
_NEW_POLL = (
    'busy=["queued","running"].includes(data.state.status);'
    "if(timer)clearTimeout(timer);timer=null;render();if(busy){"
)
if BASE_JS.count(_OLD_RENDER) != 1 or BASE_JS.count(_OLD_POLL) != 1:
    raise ValueError("native completion-notice overlay requires the exact frozen base assets")
JS = BASE_JS.replace(_OLD_RENDER, _NEW_RENDER).replace(_OLD_POLL, _NEW_POLL)
