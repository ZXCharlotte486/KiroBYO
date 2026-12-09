// Single-screen workspace. Host tokens are authoritative; no new palette or runtime.
// The legacy component stylesheet remains responsible for detailed field controls.
export const WORKSPACE_CSS=`
.ka-root{--ka-work-gap:12px;--ka-work-radius:12px;container-name:byo-workspace;container-type:size;position:relative;isolation:isolate}
.ka-root .ka-app{min-width:0;min-height:0}
.ka-root .ka-main{padding:20px 22px;min-width:0;min-height:0}
.ka-root .ka-shell{max-width:none;gap:0}
.ka-root .ka-page-head{margin-bottom:14px;align-items:center;gap:12px}
.ka-root .ka-page-copy{min-width:0}
.ka-root .ka-page-copy h1{font-size:23px;letter-spacing:-.025em;font-weight:680;line-height:1.25}
.ka-root .ka-page-copy p{font-size:12px;line-height:1.5}
.ka-root .ka-content>.ka-page{gap:var(--ka-work-gap)}
.ka-root :is(.ka-panel,.ka-card,.ka-side-config,.ka-model-provider-group,.ka-record-workspace,.ka-task-source-row){border-radius:var(--ka-work-radius)}
.ka-root .ka-panel{padding:15px 16px;min-width:0}
.ka-root .ka-panel-head{margin-bottom:12px;gap:10px;min-width:0}
.ka-root .ka-panel-head h2{font-size:15px;font-weight:650;line-height:1.35}
.ka-root .ka-panel-head p{font-size:12px;line-height:1.45}
.ka-root .ka-panel-actions{min-width:0}
.ka-root .ka-metrics{gap:var(--ka-work-gap);border:0;background:transparent;border-radius:0;overflow:visible}
.ka-root .ka-metric{border:1px solid var(--ka-border-soft);border-radius:var(--ka-work-radius);background:var(--ka-surface);padding:13px 15px;min-width:0}
.ka-root .ka-metric+.ka-metric{border-left:1px solid var(--ka-border-soft)}
.ka-root .ka-metric::before{display:none}
.ka-root .ka-metric .k,.ka-root .ka-metric .sub{font-size:11px;line-height:1.35;overflow-wrap:anywhere}
.ka-root .ka-metric .v{font-size:23px;line-height:1.25;font-weight:680;letter-spacing:-.02em;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
.ka-root .ka-side-navwrap .ka-navbtn .ka-ic{background:transparent;border-color:transparent;box-shadow:none;border-radius:0;width:22px;height:22px;flex-basis:22px}
.ka-root .ka-side-navwrap .ka-navbtn .ka-ic svg{width:17px;height:17px}
.ka-root .ka-side-navwrap .ka-navbtn.on{box-shadow:none}
.ka-root .ka-side-navwrap .ka-navbtn.on .ka-ic{background:transparent;border-color:transparent;box-shadow:none}
.ka-root[data-ka-scheme] .ka-side-navwrap .ka-navbtn .ka-ic{border-color:transparent;background:transparent;box-shadow:none}
.ka-root .ka-side-config-desc{display:block;height:auto;max-height:none;overflow:visible;white-space:normal;overflow-wrap:anywhere;-webkit-line-clamp:unset}
.ka-root .ka-overview-trend-layout{gap:var(--ka-work-gap)}
.ka-root .ka-overview-trend-metrics .value{font-variant-numeric:tabular-nums;font-weight:650}
.ka-root .ka-provider-layout,.ka-root .ka-provider-left,.ka-root .ka-settings,.ka-root .ka-mode-body{gap:var(--ka-work-gap)}
.ka-root .ka-models-quiet .ka-model-workspace{grid-template-columns:var(--ka-model-columns);gap:var(--ka-model-pane-gap);grid-template-rows:minmax(0,1fr);flex:1 1 0;min-height:0;overflow:hidden;margin-top:0}
.ka-root .ka-models-quiet .ka-model-directory{min-height:0;min-width:0}
.ka-root .ka-models-quiet .ka-model-v4-catalog{max-height:none;min-height:0;overflow:auto;overscroll-behavior:contain}
.ka-root .ka-models-quiet .ka-model-v4-row{min-height:55px}
.ka-root .ka-account-provider{max-width:none;align-self:start}
.ka-root .ka-task-dashboard .ka-task-console-scroll,.ka-root .ka-task-dashboard-grid{gap:var(--ka-work-gap)}
.ka-root .ka-task-source-list{gap:8px}
.ka-root .ka-task-source-row{padding:9px;justify-content:center}
.ka-root .ka-task-source-row span{font-size:11px;line-height:1.4}
.ka-root .ka-record-page{gap:var(--ka-work-gap)}
.ka-root .ka-record-stat-row{padding:9px 14px}
.ka-root .ka-record-stat{grid-template-rows:auto auto;gap:2px}
.ka-root .ka-record-stats-heading>strong{padding:9px 14px}
.ka-root .ka-record-reasoning{padding:7px 10px}
.ka-root .ka-record-stats-controls{padding-bottom:7px}
.ka-root .ka-record-page .ka-request-table{min-width:750px}
.ka-root .ka-record-page .ka-request-table :is(th,td){padding:7px 6px;overflow-wrap:anywhere}
.ka-root .ka-setting-nav button{min-height:35px}
/* All overlays stay inside the app viewport; do not cover the Crew sidebar. */
.ka-root :is(.ka-modal-backdrop,.ka-cap-overlay,.ka-record-drawer-backdrop){position:absolute;inset:0}
.ka-root .ka-modal-backdrop{padding:16px;background:color-mix(in srgb,var(--ka-text) 24%,transparent)}
.ka-root .ka-modal{max-width:100%;max-height:100%;border-radius:14px}
.ka-root .ka-modal.large{height:100%;max-height:100%}
.ka-root .ka-modal-head,.ka-root .ka-modal-foot{flex:none;padding:14px 18px}
.ka-root .ka-modal-head h2{font-size:16px;overflow-wrap:anywhere}
.ka-root .ka-modal-body{min-height:0;overflow:auto;overscroll-behavior:contain}
.ka-root .ka-cap-overlay:not(.ka-model-import-overlay){padding:10px;align-items:stretch}
.ka-root .ka-cap-overlay>.ka-cap-drawer{width:min(620px,100%);max-width:100%;border-radius:14px;height:100%;min-height:0;overflow:hidden;box-shadow:0 6px 30px color-mix(in srgb,var(--ka-text) 12%,transparent)}
.ka-root .ka-model-import-overlay{padding:16px;align-items:center;justify-content:center}
.ka-root .ka-model-import-dialog{max-height:100%;min-height:0}
.ka-root .ka-record-drawer{max-width:100%;min-height:0;overscroll-behavior:contain;border-radius:12px}
.ka-root :is(.ka-btn,.ka-navbtn,.ka-type-card,.ka-select-trigger){transition:background-color .12s,border-color .12s,color .12s}
@container byo-workspace (min-width:920px){
  .ka-root .ka-app{flex-direction:row}
  .ka-root .ka-side{flex:0 0 clamp(172px,17cqw,226px);padding:16px 10px 20px;border-right:1px solid var(--ka-border-soft);border-bottom:0}
  .ka-root .ka-brand{display:grid;grid-template-columns:46px minmax(0,1fr);align-items:center;padding:4px 8px 12px;gap:3px 8px}
  .ka-root .ka-brand-copy{display:contents}
  .ka-root .ka-side .ka-brand-copy b{white-space:nowrap;overflow:visible;text-overflow:clip}
  .ka-root .ka-side .ka-brand-copy small{grid-column:1/-1;white-space:normal;overflow:visible;text-overflow:clip;letter-spacing:0;font-size:11px;line-height:1.4;padding-left:0}
  .ka-root .ka-logo{width:46px;height:30px}
  .ka-root .ka-side-navwrap{padding-bottom:7px}
  .ka-root .ka-side-navwrap .ka-navbtn{min-height:37px;padding:7px 10px;gap:9px}
  .ka-root .ka-side-config{margin:0;padding:14px 12px;flex:0 0 auto}
  .ka-root .ka-side-config-title{flex-wrap:wrap;gap:4px}
  .ka-root .ka-side-config-heading,.ka-root .ka-side-config-title .ka-chip{white-space:normal;overflow:visible;text-overflow:clip;max-width:100%}
  .ka-root .ka-side-config-desc{font-size:11px;line-height:1.55}
  .ka-root .ka-content{overflow:hidden}
  .ka-root .ka-content>.ka-page{height:100%;min-height:0;overflow:hidden}
  .ka-root .ka-provider-layout,.ka-root .ka-settings,.ka-root .ka-mode-body{flex:1 1 0;min-height:0;grid-template-rows:minmax(0,1fr);overflow:hidden}
  .ka-root .ka-provider-layout{grid-template-columns:minmax(218px,.8fr) minmax(0,1.7fr)}
  .ka-root .ka-provider-left{grid-template-rows:minmax(0,auto) minmax(100px,1fr);overflow:hidden}
  .ka-root .ka-provider-layout>.ka-panel.fill>.ka-panel-body{min-height:0;overflow:auto;overscroll-behavior:contain}
  .ka-root .ka-provider-add{max-height:100%;min-height:0;display:flex;flex-direction:column}
  .ka-root .ka-provider-add>.ka-panel-body{min-height:0;overflow:auto}
  .ka-root .ka-settings{grid-template-columns:minmax(145px,.34fr) minmax(0,1.66fr)}
  .ka-root .ka-settings>.ka-panel:first-child>.ka-panel-body{overflow:auto;flex:1 1 0;min-height:0}
  .ka-root .ka-settings .ka-setting-nav{flex-direction:column;flex-wrap:nowrap}
  .ka-root .ka-settings .ka-setting-nav-divider{width:auto;height:1px;margin:6px 0}
  .ka-root .ka-overview-trend-layout{flex:1 1 0;min-height:0;grid-template-columns:minmax(0,2.1fr) minmax(180px,1fr)}
  .ka-root .ka-task-dashboard .ka-task-console-scroll{flex:1 1 0;min-height:0;overflow:hidden}
  .ka-root .ka-task-dashboard-grid{flex:1 1 0;min-height:0}
  .ka-root .ka-record-workspace{flex:1 1 0;min-height:0}
}
/* A small actual content pane, not the outer monitor width, controls fallback. */
@container byo-workspace (min-width:920px) and (max-height:720px){
  .ka-root .ka-main{padding:12px 16px}
  .ka-root .ka-side{padding:10px 8px 12px}
  .ka-root .ka-side-config{padding:10px}
  .ka-root .ka-side-config-desc{font-size:10px;line-height:1.4}
  .ka-root .ka-side-navwrap .ka-navbtn{min-height:29px;padding:3px 8px}
  .ka-root .ka-side-navwrap .ka-nav{gap:2px}
  .ka-root .ka-side-navwrap{padding-bottom:2px}
  .ka-root .ka-nav-title{padding-top:4px;padding-bottom:3px}
  .ka-root .ka-panel{padding:11px 12px}
  .ka-root .ka-panel-head{margin-bottom:8px}
  .ka-root .ka-metric{padding:9px 11px}
  .ka-root .ka-type-grid-all .ka-type-card{min-height:76px;padding:8px}
  .ka-root .ka-task-source-row{padding:5px 7px;gap:2px}
  .ka-root .ka-task-source-row strong{font-size:12px}
  .ka-root .ka-task-source-row span{font-size:11px;-webkit-line-clamp:2}
}
/* Keep content reachable in genuinely small panes instead of clipping controls. */
@container byo-workspace (max-width:919px){
  .ka-root .ka-app{flex-direction:column}
  .ka-root .ka-side{flex:0 0 auto;padding:6px 10px;border-right:0;border-bottom:1px solid var(--ka-border-soft)}
  .ka-root :is(.ka-brand,.ka-side-status,.ka-nav-title,.ka-side-config){display:none}
  .ka-root .ka-side-navwrap{padding:0;overflow-x:auto;overflow-y:hidden}
  .ka-root .ka-side-navwrap .ka-nav{flex-direction:row;min-height:0;min-width:max-content}
  .ka-root .ka-side-navwrap .ka-navbtn{flex:none;white-space:nowrap;min-height:34px;padding:5px 8px}
  .ka-root .ka-main{padding:12px}
  .ka-root .ka-content{overflow:auto}
  .ka-root .ka-content>.ka-page{height:auto;min-height:100%;overflow:visible}
  .ka-root .ka-models-quiet .ka-model-workspace{min-height:300px;flex:1 0 300px}
  .ka-root .ka-record-workspace{min-height:340px}
}
@container byo-workspace (max-height:580px){
  .ka-root .ka-content{overflow:auto}
  .ka-root .ka-content>.ka-page{height:auto;min-height:100%;overflow:visible}
  .ka-root .ka-provider-layout,.ka-root .ka-settings,.ka-root .ka-mode-body,.ka-root .ka-models-quiet .ka-model-workspace{flex:1 0 340px}
  .ka-root .ka-overview-trend-layout,.ka-root .ka-record-workspace{flex:1 0 340px}
  .ka-root .ka-task-dashboard .ka-task-console-scroll{flex:1 0 auto;overflow:visible}
  .ka-root .ka-task-dashboard-grid{flex:1 0 500px}
}
@media(prefers-reduced-motion:reduce){.ka-root :is(.ka-btn,.ka-navbtn,.ka-type-card,.ka-select-trigger){transition:none}}
@media(forced-colors:active){.ka-root .ka-side-navwrap .ka-navbtn[aria-current=page]{outline:1px solid Highlight;outline-offset:-1px}.ka-root .ka-metric{border-color:CanvasText}}

/* Intelligent UI: one visual hierarchy, existing host colors and controls. */
.ka-root{--ka-work-gap:14px;--ka-work-radius:13px}
.ka-root .ka-page-copy h1{font-size:24px;font-weight:680;letter-spacing:-.015em}
.ka-root .ka-page-copy h1::before{display:none}
.ka-root .ka-panel-head h2{font-size:16px;letter-spacing:-.01em}
.ka-root .ka-panel-head p,.ka-root .ka-page-copy p{color:var(--ka-muted)}
.ka-root .ka-side-navwrap .ka-navbtn .ka-ic{border-color:transparent;background:transparent;box-shadow:none}
.ka-root .ka-side-navwrap .ka-navbtn.on{border-color:transparent;background:color-mix(in srgb,var(--ka-accent) 10%,var(--ka-surface))}
.ka-root .ka-side-navwrap .ka-navbtn.on:before{width:2px;height:18px}
.ka-root .ka-metrics .ka-metric{padding:14px 16px;box-shadow:none}
.ka-root .ka-overview-side{display:flex;flex-direction:column;gap:var(--ka-work-gap);min-width:0;min-height:0}
.ka-root .ka-overview-side>.ka-panel{display:flex;flex-direction:column;min-height:0}
.ka-root .ka-overview-side>.ka-overview-providers{flex:1 1 0;overflow:hidden}
.ka-root .ka-overview-providers>.ka-panel-body{overflow:auto;flex:1;min-height:0}
.ka-root .ka-overview-side>.ka-overview-measures{flex:0 0 auto}
.ka-root .ka-overview-mini{display:grid;gap:0}
.ka-root .ka-overview-mini-stat{display:grid;gap:5px;padding:10px 0;border-bottom:1px solid var(--ka-border-soft);min-width:0}
.ka-root .ka-overview-mini-stat:first-child{padding-top:0}
.ka-root .ka-overview-mini-stat:last-child{padding-bottom:0;border:0}
.ka-root .ka-overview-mini-stat span{color:var(--ka-muted);font-size:11px;overflow-wrap:anywhere}
.ka-root .ka-overview-mini-stat b{font-size:20px;line-height:1.2;font-variant-numeric:tabular-nums}
.ka-root .ka-overview-mini-stat .ka-bar{height:5px}
.ka-root .ka-overview-trend-metrics{border-bottom:1px solid var(--ka-border-soft);padding-bottom:12px}
.ka-root .ka-overview-trend-metrics .value{font-size:19px}
.ka-root .ka-overview-providers .ka-provider-health-row{padding:12px 2px}
.ka-root .ka-provider-layout .ka-provider-list-row{padding:12px;border-radius:10px;margin:0 0 6px;border:1px solid transparent}
.ka-root .ka-provider-layout .ka-provider-list-row.on{border-color:color-mix(in srgb,var(--ka-accent) 32%,var(--ka-border-soft))}
.ka-root .ka-provider-list-copy .title{font-size:13px;line-height:1.4}
.ka-root .ka-provider-list-copy .sub{font-size:11px}
.ka-root .ka-models-quiet .ka-model-provider-head{background:color-mix(in srgb,var(--ka-surface-2) 48%,var(--ka-surface));padding-top:11px;padding-bottom:11px}
.ka-root .ka-models-quiet .ka-model-v4-link{display:inline-flex;align-items:center;gap:6px;max-width:100%;text-align:left}
.ka-root .ka-model-open-indicator{flex:none;color:var(--ka-muted);opacity:.8}
.ka-root .ka-model-v4-link:hover .ka-model-open-indicator{color:var(--ka-accent);opacity:1}
.ka-root .ka-mode-segment{display:flex;gap:3px;padding:3px;border:1px solid var(--ka-border-soft);border-radius:10px;background:var(--ka-surface-2)}
.ka-root .ka-mode-segment button{border:1px solid transparent;border-radius:7px;background:transparent;padding:6px 17px;font-size:13px;font-weight:600;cursor:pointer}
.ka-root .ka-mode-segment button[aria-pressed=true]{background:var(--ka-surface);border-color:var(--ka-border-soft);color:var(--ka-text)}
.ka-root .ka-mode-segment button:disabled{opacity:.55;cursor:default}
.ka-root .ka-type-grid.ka-type-grid-all{gap:var(--ka-work-gap);scrollbar-gutter:auto}
.ka-root .ka-type-grid-all .ka-type-card{padding:12px;gap:5px;min-height:100px}
.ka-root .ka-type-grid-all .ka-type-card.on{box-shadow:none;border-color:var(--ka-accent)}
.ka-root .ka-type-grid-all .ka-type-meta{margin-top:auto}
.ka-root .ka-mode-usage-stat b{font-size:19px;font-variant-numeric:tabular-nums}
.ka-root .ka-mode-usage-stat span{font-size:11px;overflow-wrap:anywhere}
.ka-root .ka-mode-kv{grid-template-columns:minmax(70px,.85fr) minmax(0,1.15fr);gap:10px 12px}
.ka-root .ka-mode-kv :is(dt,dd){overflow-wrap:anywhere}
.ka-root .ka-usage-visual{display:flex;align-items:center;gap:12px;min-width:0}
.ka-root .ka-usage-ring{width:92px;height:92px;flex:0 0 92px}
.ka-root .ka-usage-visual .ka-usage-list{flex:1;min-width:0}
.ka-root .ka-usage-row{grid-template-columns:minmax(0,1.2fr) minmax(36px,1fr) 34px auto;gap:6px}
.ka-root .ka-usage-name{white-space:normal;overflow-wrap:anywhere}
.ka-root .ka-mode-empty{border:0;background:var(--ka-surface-2);padding:15px 9px;font-size:11px}
.ka-root .ka-account-balance{border:0;padding:14px 0 0;background:transparent}
.ka-root .ka-account-balance-total{font-size:28px;letter-spacing:-.025em;font-variant-numeric:tabular-nums}
.ka-root .ka-account-balance-cell{background:var(--ka-surface-2);border-color:transparent}
.ka-root .ka-task-source-row{border-color:var(--ka-border-soft);background:var(--ka-surface-2)}
.ka-root .ka-record-page .ka-request-table .req-time{width:10%}
.ka-root .ka-record-page .ka-request-table .req-model{width:20%}
.ka-root .ka-record-page .ka-request-table .req-form{width:10%}
.ka-root .ka-record-page .ka-request-table .req-source{width:19%}
.ka-root .ka-record-page .ka-request-table .req-outcome{width:7%}
.ka-root .ka-record-page .ka-request-table .req-latency{width:17%}
.ka-root .ka-record-page .ka-request-table .req-usage{width:17%}
.ka-root .ka-record-page .ka-request-table :is(th,td):nth-child(4){text-align:left;overflow-wrap:normal;word-break:normal}
.ka-root .ka-record-page .ka-request-table td.ka-request-metric-cell{font-variant-numeric:tabular-nums}
.ka-root .ka-record-source-purpose{font-size:11px;line-height:1.45;color:var(--ka-muted);overflow-wrap:anywhere}
.ka-root .ka-settings .ka-setting-row{padding:16px 2px;grid-template-columns:minmax(0,1.2fr) minmax(0,1fr)}
.ka-root .ka-settings .ka-setting-row .name{font-size:14px;font-weight:650}
.ka-root .ka-settings .ka-setting-nav button.on{box-shadow:inset 2px 0 var(--ka-accent);border-radius:8px}
.ka-root :is(.ka-mode-segment button,.ka-model-v4-link,.ka-type-card):focus-visible{outline:2px solid var(--ka-accent);outline-offset:-2px}
@container byo-workspace (min-width:920px){
 .ka-root .ka-type-grid.ka-type-grid-all{grid-template-columns:repeat(var(--ka-type-count,4),minmax(0,1fr))}
 .ka-root .ka-overview-trend-layout>.ka-overview-side{height:100%}
 .ka-root .ka-account-list:has(>.ka-account-provider:only-child){grid-template-columns:minmax(0,1fr);max-width:640px}
}
@container byo-workspace (min-width:920px) and (max-height:720px){
 .ka-root{--ka-work-gap:10px}
 .ka-root .ka-metrics .ka-metric{padding:9px 12px}
 .ka-root .ka-overview-mini-stat{padding:6px 0;gap:3px}
 .ka-root .ka-overview-mini-stat b{font-size:16px}
 .ka-root .ka-type-grid-all .ka-type-card{min-height:76px;padding:8px}
 .ka-root .ka-settings .ka-setting-row{padding:11px 2px}
}
@container byo-workspace (min-width:920px) and (max-width:1110px){
 .ka-root .ka-type-grid.ka-type-grid-all{grid-template-columns:repeat(auto-fit,minmax(138px,1fr))}
 .ka-root .ka-usage-ring{width:68px;height:68px;flex-basis:68px}
}
@container byo-workspace (max-width:919px){
 .ka-root .ka-overview-side>.ka-overview-providers{flex:0 0 auto}
 .ka-root .ka-overview-mini{grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}
 .ka-root .ka-overview-mini-stat{border:0;padding:0}
}
@media(forced-colors:active){.ka-root .ka-side-navwrap .ka-navbtn[aria-current=page],.ka-root .ka-mode-segment button[aria-pressed=true]{outline:1px solid Highlight;outline-offset:-1px}.ka-root .ka-usage-ring{forced-color-adjust:auto}}

/* BYO-root overlay: outside card scrollers, independent of native Popover support. */
.ka-root>.ka-select-overlay{
  position:absolute;inset:auto;margin:0;min-width:0;max-width:none;min-height:0;
  box-sizing:border-box;height:max-content;max-height:360px;overflow-x:hidden;overflow-y:auto;
  overscroll-behavior:contain;scrollbar-width:thin;scrollbar-gutter:stable;
  background:var(--ka-surface);color:var(--ka-text);
  box-shadow:0 5px 20px color-mix(in srgb,var(--ka-text) 13%,transparent);z-index:1200;
}
.ka-root .ka-provider-add-form,.ka-root .ka-provider-add-form>.ka-select-wrap{width:100%;min-width:0;max-width:100%}
.ka-root .ka-provider-add-form>.ka-select-wrap{flex:0 0 auto}
.ka-root .ka-provider-add-form>.ka-select-wrap>.ka-select-trigger{box-sizing:border-box;width:100%;min-width:0;max-width:100%}
.ka-root .ka-provider-add>.ka-panel-body{overflow-x:hidden;overflow-y:auto;scrollbar-gutter:stable}
.ka-root .ka-select-wrap.ka-select-floating .ka-select-trigger .ka-select-arrow svg{transform:rotate(0deg)}
.ka-root .ka-select-wrap.ka-select-floating[data-placement=bottom] .ka-select-trigger[aria-expanded=true] .ka-select-arrow svg{transform:rotate(90deg)}
.ka-root .ka-select-wrap.ka-select-floating[data-placement=top] .ka-select-trigger[aria-expanded=true] .ka-select-arrow svg{transform:rotate(-90deg)}
.ka-root .ka-select-trigger>span:first-child{min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ka-root .ka-select-arrow{flex-shrink:0}
.ka-root .ka-usage-name{display:flex;align-items:center;gap:5px}
.ka-root .ka-usage-swatch{width:7px;height:7px;border-radius:50%;flex:0 0 7px;border:1px solid var(--ka-border-soft)}
.ka-root .ka-modal-head h2{min-width:0}
.ka-root .ka-modal-foot{flex-wrap:wrap;gap:8px}
.ka-root .ka-side .ka-health-line{flex-wrap:wrap;gap:4px 8px}
.ka-root .ka-side .ka-health-line>*{min-width:0;overflow-wrap:anywhere}
@container byo-workspace (min-width:920px){
 .ka-root .ka-side-config{align-self:stretch}
 .ka-root .ka-side .ka-brand-copy small{overflow-wrap:anywhere}
}
/* Container queries cannot style their own query container. Set the compact
   spacing on its child so every page inherits the same actual gutter. */
@container byo-workspace (max-height:720px){
 .ka-root .ka-app{--ka-work-gap:10px}
 .ka-root .ka-side-config-title{margin-bottom:6px}
}
@media(prefers-reduced-motion:reduce){.ka-root .ka-select-arrow svg{transition:none}}

/* Page feedback occupies the existing right-hand header slot, never a row
   inside the mode grid. Full details are available without resizing it. */
.ka-root .ka-page-actions{position:relative;flex:0 0 auto;min-width:0;z-index:5}
.ka-root .ka-header-notice{position:relative;min-width:0}
.ka-root .ka-header-notice-trigger{cursor:pointer;font:inherit;font-size:11px;max-width:150px;white-space:nowrap}
.ka-root .ka-header-notice-trigger:focus-visible{outline:2px solid var(--ka-accent);outline-offset:2px}
.ka-root .ka-header-live{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap}
.ka-root .ka-header-notice-pop{position:absolute;right:0;top:calc(100% + 8px);width:min(320px,60cqw);max-height:40cqh;overflow:auto;box-sizing:border-box;padding:12px;border:1px solid var(--ka-border-soft);border-radius:10px;background:var(--ka-surface);color:var(--ka-text);box-shadow:0 5px 18px color-mix(in srgb,var(--ka-text) 12%,transparent);font-size:12px;line-height:1.5;overflow-wrap:anywhere;white-space:pre-wrap;z-index:6}
.ka-root .ka-header-notice-pop .ka-btn{margin-top:8px}

/* Mode totals are outside the scrolling content. Notices stay in the central
   toolbar slot, never insert a row or move the lower cards. */
.ka-root .ka-mode-toolbar{display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:12px;align-items:center;flex:0 0 auto}
.ka-root .ka-mode-feedback{min-width:0;display:flex;justify-content:center;position:relative;z-index:5}
.ka-root .ka-mode-feedback .ka-header-notice-pop{right:auto;left:50%;transform:translateX(-50%)}
.ka-root .ka-mode-usage>.ka-panel-body{display:flex;flex-direction:column;overflow:hidden;min-height:0}
.ka-root .ka-mode-usage-summary{flex:0 0 auto}
.ka-root .ka-mode-usage>.ka-panel-body>.ka-mode-usage-scroll{flex:1 1 0;min-height:0;overflow-y:auto;overflow-x:hidden;overscroll-behavior:contain;scrollbar-width:thin;scrollbar-gutter:stable;margin-top:8px}
/* Keep every request column centered, with a consistent horizontal gutter. */
.ka-root .ka-record-page .ka-request-table{min-width:840px;table-layout:fixed}
.ka-root .ka-record-page .ka-request-table .req-time{width:11%}
.ka-root .ka-record-page .ka-request-table .req-model{width:21%}
.ka-root .ka-record-page .ka-request-table .req-form{width:13%}
.ka-root .ka-record-page .ka-request-table .req-source{width:15%}
.ka-root .ka-record-page .ka-request-table .req-outcome{width:9%}
.ka-root .ka-record-page .ka-request-table .req-latency{width:16%}
.ka-root .ka-record-page .ka-request-table .req-usage{width:15%}
.ka-root .ka-record-page .ka-request-table :is(th,td),.ka-root .ka-record-page .ka-request-table :is(th,td):nth-child(n){padding:8px 10px;text-align:center;overflow-wrap:anywhere}
/* Raw data is a bounded, keyboard-accessible independent scroll region. */
.ka-root .ka-record-page .ka-raw-event{min-width:0;max-width:100%;flex:0 0 auto}
.ka-root .ka-record-page .ka-raw-event>pre{box-sizing:border-box;max-height:min(200px,25cqh);min-height:0;max-width:100%;overflow:auto;overscroll-behavior:contain;scrollbar-width:thin;scrollbar-gutter:stable;white-space:pre-wrap;overflow-wrap:anywhere;margin:6px 0 0}
.ka-root .ka-record-page .ka-raw-event>pre:focus-visible{outline:1px solid var(--ka-accent);outline-offset:-1px}
@container byo-workspace (max-height:580px){.ka-root .ka-mode-usage>.ka-panel-body>.ka-mode-usage-scroll{flex:1 1 auto;min-height:90px}}

/* Draw the selected circle inside the same SVG as the glyph. */
.ka-root .ka-side-navwrap .ka-navbtn .ka-ic{box-sizing:border-box;width:22px;height:22px;flex:0 0 22px;border:0;border-radius:50%}
.ka-root .ka-side-navwrap .ka-navbtn.on .ka-ic{color:var(--ka-accent)}
@container byo-workspace (max-width:919px){.ka-root .ka-mode-toolbar{grid-template-columns:auto minmax(0,1fr) auto;gap:6px}}

/* One task workspace: schedule + model configuration, then full-width sources. */
.ka-root .ka-task-dashboard .ka-task-dashboard-grid{grid-template-areas:"schedules models" "activity activity";grid-template-columns:minmax(0,1.5fr) minmax(0,1fr);grid-template-rows:minmax(0,1fr) auto;align-items:stretch;gap:var(--ka-work-gap)}
.ka-root .ka-task-dashboard .ka-task-dashboard-grid>.ka-panel{display:flex;flex-direction:column;justify-content:flex-start;align-self:stretch;min-width:0;min-height:0;height:auto}
.ka-root .ka-task-dashboard .ka-task-dashboard-grid>.ka-panel>.ka-panel-head{flex:none;margin:0 0 12px;align-items:flex-start}
.ka-root .ka-task-dashboard .ka-task-models>.ka-panel-body{display:flex;flex-direction:column;justify-content:flex-start;gap:14px;overflow-y:auto;overflow-x:hidden;min-height:0;overscroll-behavior:contain}
.ka-root .ka-task-model-section{display:flex;flex-direction:column;gap:8px;flex:none;min-width:0;min-height:auto;overflow:visible}
.ka-root .ka-task-model-section+.ka-task-model-section{border-top:1px solid var(--ka-border-soft);padding-top:14px}
.ka-root .ka-task-model-section-head h3{font-size:13px;line-height:1.35;margin:0;font-weight:650}
.ka-root .ka-task-model-section-head p{font-size:11px;line-height:1.45;color:var(--ka-muted);margin:3px 0 0;overflow-wrap:anywhere}
.ka-root .ka-task-dashboard .ka-task-activity.fill>.ka-panel-body{flex:none;overflow:visible}
.ka-root .ka-task-source-list{grid-template-columns:repeat(3,minmax(0,1fr));grid-template-rows:auto auto;align-items:stretch}
.ka-root .ka-task-source-row{justify-content:flex-start;overflow:visible}
.ka-root .ka-task-source-row span{display:block;overflow:visible;-webkit-line-clamp:unset}
@container task-dashboard (max-width:680px){
  .ka-root .ka-task-dashboard .ka-task-dashboard-grid{grid-template-areas:"schedules" "models" "activity";grid-template-columns:minmax(0,1fr);grid-template-rows:auto auto auto;flex:0 0 auto}
  .ka-root .ka-task-dashboard .ka-task-models>.ka-panel-body{overflow:visible}
  .ka-root .ka-task-source-list{grid-template-columns:repeat(2,minmax(0,1fr));grid-template-rows:auto}
}
@container task-dashboard (max-width:420px){.ka-root .ka-task-source-list{grid-template-columns:minmax(0,1fr)}}
/* Compact viewports can scroll the workspace, not clip the model selectors. */
@container byo-workspace (max-height:720px){
  .ka-root .ka-task-dashboard .ka-task-console-scroll{overflow-y:auto;overflow-x:hidden}
  .ka-root .ka-task-dashboard .ka-task-dashboard-grid{flex:1 0 auto;grid-template-rows:minmax(275px,1fr) auto}
  .ka-root .ka-task-dashboard .ka-task-models>.ka-panel-body{gap:10px}
  .ka-root .ka-task-model-section+.ka-task-model-section{padding-top:10px}
  @container task-dashboard (max-width:680px){.ka-root .ka-task-dashboard .ka-task-dashboard-grid{grid-template-rows:auto auto auto}}
}
/* Account overview: four cells in one continuous window, not four cards. */
.ka-root :is(.ka-account-page,.ka-overview-page)>.ka-metrics{gap:0;border:1px solid var(--ka-border);border-radius:var(--ka-work-radius);background:var(--ka-surface);overflow:hidden;grid-template-columns:repeat(4,minmax(0,1fr))}
.ka-root :is(.ka-account-page,.ka-overview-page)>.ka-metrics>.ka-metric{border:0;border-radius:0;background:transparent;min-width:0}
.ka-root :is(.ka-account-page,.ka-overview-page)>.ka-metrics>.ka-metric+.ka-metric{border-inline-start:1px solid var(--ka-border-soft);border-left:1px solid var(--ka-border-soft)}
@container (max-width:390px){.ka-root :is(.ka-account-page,.ka-overview-page)>.ka-metrics{grid-template-columns:repeat(2,minmax(0,1fr))}.ka-root :is(.ka-account-page,.ka-overview-page)>.ka-metrics>.ka-metric:nth-child(3){border-inline-start:0;border-left:0}.ka-root :is(.ka-account-page,.ka-overview-page)>.ka-metrics>.ka-metric:nth-child(n+3){border-top:1px solid var(--ka-border-soft)}}

/* Unified account facts and compact toolbar; shared for all account types. */
.ka-root .ka-account-page .ka-account-status{padding:0}
.ka-root .ka-account-sidebar-head{display:flex;align-items:center;justify-content:space-between;gap:8px;min-width:0;min-height:36px;padding-bottom:10px;border-bottom:1px solid var(--ka-border-soft);flex:none}
.ka-root .ka-account-sidebar-head h3{border:0;padding:0;min-width:0}
.ka-root .ka-account-sidebar-head .ka-btn{flex:0 1 auto;max-width:60%;white-space:normal;overflow-wrap:anywhere;padding:5px 10px;min-height:30px;font-size:11px;line-height:1.35}
.ka-root .ka-account-error{margin:0 0 8px;overflow-wrap:anywhere}
.ka-root .ka-account-detail-scroll{display:flex;flex-direction:column;padding:12px 1px;overflow:auto}
.ka-root .ka-account-detail-content{margin-block:auto;min-width:0;flex:none}
.ka-root .ka-account-fact{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);align-items:center;gap:16px;min-width:0;text-align:start;padding:0}
.ka-root .ka-account-facts>.ka-account-fact+.ka-account-fact{border-top:1px solid var(--ka-border-soft);padding-top:14px}
/* Multiple independent quota windows use the available detail width, not the viewport.
   One quota retains the shared left-chart/right-facts row. */
.ka-root .ka-account-quota-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,166px),1fr));gap:16px;min-width:0;align-items:start}
.ka-root .ka-account-facts>.ka-account-fact+.ka-account-quota-grid{border-top:1px solid var(--ka-border-soft);padding-top:14px}
.ka-root .ka-account-quota-grid>.ka-account-fact{grid-template-columns:minmax(0,1fr);align-items:start;gap:10px;padding:0;min-width:0}
.ka-root .ka-account-quota-grid .ka-account-ring{width:min(100%,150px)}
.ka-root .ka-account-quota-grid .ka-account-ring-center strong{font-size:24px}
.ka-root .ka-account-quota-grid .ka-account-fact-title{text-align:center;min-width:0}
.ka-root .ka-account-quota-grid .ka-account-component{flex-wrap:wrap;gap:4px 8px}
.ka-root .ka-account-quota-grid .ka-account-component b{margin-inline-start:auto;max-width:100%}
.ka-root .ka-account-report-money{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,140px),1fr));gap:8px;margin-bottom:8px}
.ka-root .ka-account-report-money>div{display:flex;flex-direction:column;align-items:center;gap:5px;background:var(--ka-surface-2);border-radius:8px;padding:12px;min-width:0;overflow-wrap:anywhere}
.ka-root .ka-account-report-money span{font-size:11px;color:var(--ka-muted)}
.ka-root .ka-account-report-money b{font-size:24px;font-variant-numeric:tabular-nums;max-width:100%}
.ka-root .ka-account-fact-title{display:flex;flex-direction:column;gap:3px;margin-bottom:6px;font-size:13px;overflow-wrap:anywhere}.ka-root .ka-account-fact-title small{font-size:11px;color:var(--ka-muted)}
.ka-root .ka-account-fact-rows{min-width:0}.ka-root .ka-account-fact-rows>small{display:block;margin-bottom:4px}
.ka-root .ka-account-component b{text-align:end;min-width:0;overflow-wrap:anywhere}
.ka-root .ka-account-empty{justify-content:center}
.ka-root .ka-account-empty .ka-record-empty{margin:0}
@container account-page (max-width:500px){.ka-root .ka-account-fact{grid-template-columns:minmax(0,1fr)}.ka-root .ka-account-detail-content{margin-block:0}}
/* Accounts: layout by actual detail width and scope, never provider brand. */
.ka-root .ka-account-detail{container:account-detail / inline-size}
.ka-root .ka-account-detail-content{margin-block:0;display:flex;flex-direction:column;justify-content:flex-start;min-height:100%}
.ka-root .ka-account-local-usage{margin-top:16px;padding-top:14px;border-top:1px solid var(--ka-border-soft)}
.ka-root .ka-account-local-usage p{margin:6px 0 0;overflow-wrap:anywhere}
.ka-root .ka-account-quota-groups{display:grid;gap:16px;min-width:0}
.ka-root .ka-account-quota-group{min-width:0}
.ka-root .ka-account-quota-group+.ka-account-quota-group{border-top:1px solid var(--ka-border-soft);padding-top:12px}
.ka-root .ka-account-quota-group h4{margin:0 0 8px;font-size:12px;color:var(--ka-muted)}
.ka-root .ka-account-quota-grid{grid-template-columns:minmax(0,1fr)}
@container account-detail (min-width:390px){.ka-root .ka-account-quota-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@container account-detail (min-width:630px){.ka-root .ka-account-quota-grid:not([data-count="2"]):not([data-count="4"]){grid-template-columns:repeat(3,minmax(0,1fr))}}
.ka-root .ka-account-facts>.ka-account-quota-groups:not(:first-child){border-top:1px solid var(--ka-border-soft);padding-top:14px}
.ka-root .ka-account-local-usage .ka-account-usage-grid{grid-template-columns:repeat(3,minmax(0,1fr))}
@container account-detail (min-width:690px){.ka-root .ka-account-local-usage .ka-account-usage-grid{grid-template-columns:repeat(6,minmax(0,1fr))}}
@container account-detail (max-width:400px){.ka-root .ka-account-fact{grid-template-columns:minmax(0,1fr)}.ka-root .ka-account-local-usage .ka-account-usage-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
/* One 22-unit pictogram: no separately positioned CSS circle or 15px SVG.
   Keep this scoped to the navigation, not other uses of NavIcon. */
.ka-root .ka-side-navwrap .ka-navbtn .ka-ic{display:grid;place-items:center;position:relative;padding:0;margin:0;line-height:0}
/* Identical mode frames; text length never changes the sidebar card outline. */
@container byo-workspace (min-width:920px){.ka-root .ka-side-config{display:flex;flex-direction:column;min-width:0;block-size:clamp(142px,23cqh,196px);max-block-size:42cqh;overflow:hidden;align-self:stretch}}
.ka-root .ka-side-config-title{min-block-size:2.7em;align-items:center;flex:none;overflow-wrap:anywhere}
.ka-root .ka-side-config-mode{flex:none}
.ka-root .ka-side-config-desc{flex:0 0 auto;min-height:0;height:auto;max-height:none;line-height:1.5;overflow:visible;scrollbar-gutter:auto;white-space:normal;overflow-wrap:anywhere}
.ka-root .ka-side-config>.ka-side-config-desc{overflow:visible;overflow-y:visible;max-block-size:none;scrollbar-width:none;scrollbar-gutter:auto;display:block;-webkit-line-clamp:unset}
.ka-root .ka-side-config>.ka-side-config-desc::-webkit-scrollbar{display:none}
.ka-root .ka-mode-body{align-items:stretch}
.ka-root .ka-mode-body>.ka-panel.fill{min-width:0;min-height:0;height:auto;align-self:stretch;overflow:hidden;display:flex;flex-direction:column}
.ka-root .ka-mode-body>.ka-panel.fill>.ka-panel-head{min-height:0;flex:none;margin-bottom:12px}
.ka-root .ka-mode-body>.ka-panel.fill>.ka-panel-head p{min-height:0;max-width:none;overflow-wrap:anywhere}
.ka-root .ka-mode-body>.ka-panel.fill>.ka-panel-body{min-height:0;flex:1 1 0;overflow:auto}
.ka-root .ka-mode-body>.ka-mode-usage.fill>.ka-panel-body{overflow:hidden}
@media(max-width:820px){.ka-root .ka-mode-body>.ka-panel.fill{height:270px;min-height:270px}}
/* Preserve full content in short embedded host panes; no filler placeholders. */
.ka-root .ka-account-detail-content .ka-account-usage-grid>div{min-width:0;overflow-wrap:anywhere}
@container byo-workspace (max-height:580px){.ka-root .ka-account-page .ka-account-status.fill{flex:1 0 auto;min-height:380px}.ka-root .ka-account-workspace{min-height:380px}}

/* Both grids share columns and gap, including embedded Crew widths. */
.ka-root .ka-models-quiet{--ka-model-columns:minmax(0,1.35fr) minmax(0,1fr);--ka-model-pane-gap:var(--ka-work-gap)}
/* Model workbench: single toolbar, one directory and one permanent editor. */
.ka-root .ka-models-quiet .ka-model-topbar{display:grid;grid-template-areas:"search controls";grid-template-columns:var(--ka-model-columns);gap:var(--ka-model-pane-gap);align-items:center}
/* One control strip, aligned to the capability pane; dividers are internal. */
.ka-root .ka-models-quiet .ka-model-actions{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(0,1fr) minmax(0,1fr);gap:0;align-items:stretch;min-width:0;width:100%;box-sizing:border-box;border:1px solid var(--ka-border);border-radius:9px;background:var(--ka-surface);min-height:44px}
.ka-root .ka-models-quiet .ka-model-actions>*{min-width:0}
.ka-root .ka-models-quiet .ka-model-actions>*+*{border-inline-start:1px solid var(--ka-border-soft)}
.ka-root .ka-models-quiet .ka-model-actions>.ka-quiet-inline-select{width:100%;min-width:0}
.ka-root .ka-models-quiet .ka-model-actions :is(.ka-quiet-export,.ka-quiet-import,.ka-select-trigger){border:0;border-radius:0;background:transparent;box-shadow:none;height:42px;min-height:42px}
.ka-root .ka-models-quiet .ka-model-actions :is(.ka-quiet-export,.ka-quiet-import){display:flex;align-items:center;justify-content:center;gap:5px;white-space:normal;padding:2px 5px;width:100%;font-size:11px;line-height:1.2}
.ka-root .ka-models-quiet .ka-model-actions :is(.ka-quiet-export,.ka-quiet-import) span{min-width:0;overflow-wrap:anywhere}
.ka-root .ka-models-quiet .ka-model-actions :is(.ka-quiet-export,.ka-quiet-import) svg{flex:none;display:block;width:15px;height:15px}
.ka-root .ka-models-quiet .ka-model-actions .ka-select-trigger{white-space:normal;font-size:11px;line-height:1.2;padding:2px 7px}
.ka-root .ka-models-quiet .ka-model-actions .ka-select-trigger>span:first-child{display:block;white-space:normal;overflow-wrap:anywhere}
.ka-root .ka-models-quiet .ka-model-actions :is(.ka-btn,.ka-select-trigger):hover{background:var(--ka-hover)}
.ka-root .ka-models-quiet .ka-model-actions :is(.ka-btn,.ka-select-trigger):focus-visible{outline:2px solid var(--ka-accent);outline-offset:-2px}
.ka-root .ka-models-quiet .ka-model-actions>.ka-quiet-inline-select .ka-select-trigger{border-radius:8px 0 0 8px}
.ka-root .ka-models-quiet .ka-model-actions>.ka-quiet-import{border-inline-start:1px solid var(--ka-border-soft);border-radius:0 8px 8px 0}
.ka-root .ka-models-quiet .ka-model-directory{border:1px solid var(--ka-border);border-radius:var(--ka-work-radius);background:var(--ka-surface);overflow:hidden;padding:0 11px 10px}
.ka-root .ka-models-quiet .ka-model-pane-title{font-size:13px;font-weight:650;margin:0;padding:12px 4px 10px;line-height:1.4;flex:none;overflow-wrap:anywhere}
.ka-root .ka-models-quiet .ka-model-detail-column>.ka-model-pane-title{padding:12px 15px 10px}
.ka-root .ka-models-quiet .ka-model-detail-column>.ka-cap-inline{flex:1 1 0;height:auto;min-height:0}
.ka-root .ka-models-quiet .ka-model-provider-group{margin:0 0 8px;padding:0 0 3px;border:0;border-radius:0;background:transparent}
.ka-root .ka-models-quiet .ka-model-provider-head{margin:0;padding:8px 4px;gap:6px;background:transparent}
.ka-root .ka-models-quiet :is(.ka-model-provider-head,.ka-model-v4-row){grid-template-columns:minmax(0,1.4fr) minmax(67px,.65fr) minmax(104px,.85fr);gap:6px}
.ka-root .ka-models-quiet .ka-model-provider-title{flex-wrap:wrap;gap:3px 5px}
.ka-root .ka-models-quiet .ka-model-v4-row{min-height:46px;border:1px solid transparent;border-bottom-color:var(--ka-border-soft);border-radius:7px;padding:4px;box-shadow:none}
.ka-root .ka-models-quiet .ka-model-v4-row.ka-model-active{border-color:var(--ka-accent);box-shadow:none;background:var(--ka-quiet-selection)}
.ka-root .ka-models-quiet .ka-model-v4-link{font-size:12px;min-width:0;overflow-wrap:anywhere}
.ka-root .ka-models-quiet .ka-model-open-indicator{display:none}
.ka-root .ka-models-quiet .ka-model-v4-name{gap:4px;min-width:0}
.ka-root .ka-models-quiet .ka-model-v4-limits{font-size:10px}
.ka-root .ka-models-quiet .ka-thinking-choice{height:24px;line-height:1.2;font-size:10px;padding:2px}
.ka-root .ka-models-quiet .ka-cap-inline .ka-cap-drawer-head{padding:2px 15px 9px;gap:6px}
.ka-root .ka-models-quiet .ka-cap-inline .ka-cap-compact-head{display:flex;flex-direction:row;align-items:center;flex-wrap:wrap;column-gap:8px}
.ka-root .ka-models-quiet .ka-cap-inline .ka-cap-compact-head .ka-cap-drawer-headline{flex:1 1 130px;min-width:0}
.ka-root .ka-models-quiet .ka-cap-inline .ka-cap-compact-head .ka-cap-identity{flex:0 1 auto;margin-left:auto;min-width:0}
.ka-root .ka-models-quiet .ka-cap-inline .ka-cap-compact-head .ka-cap-actions{width:auto;flex:0 1 auto;justify-content:flex-end;gap:4px}
.ka-root .ka-models-quiet .ka-cap-inline .ka-cap-compact-head .ka-cap-actions .ka-btn{min-width:0;min-height:27px;padding:4px 6px;font-size:11px}
.ka-root .ka-models-quiet .ka-cap-inline .ka-cap-compact-head :is(.ka-cap-feedback,.ka-cap-unsaved){flex:1 0 100%}
/* The collapsed drawer uses its actual content height; no reserved scrollbar gutter.
   Expanded fields remain reachable by scrolling only when they actually overflow. */
.ka-root .ka-models-quiet .ka-cap-inline .ka-cap-drawer-content{padding:9px 15px 10px;overflow-y:auto;scrollbar-gutter:auto;overscroll-behavior:contain}
.ka-root .ka-models-quiet .ka-cap-inline .ka-cap-v4-heading{margin-top:8px;padding-bottom:5px;margin-bottom:0;font-size:12px}
.ka-root .ka-models-quiet .ka-cap-inline .ka-cap-v4-section>summary{min-height:32px;padding:6px 2px 6px 0;font-size:12px;line-height:1.35;gap:5px;box-sizing:border-box}
.ka-root .ka-models-quiet .ka-cap-inline .ka-cap-v4-section>summary>span{min-width:0;overflow-wrap:anywhere}
.ka-root .ka-models-quiet .ka-cap-inline .ka-cap-v4-section[open]>summary{padding-inline-start:6px}
.ka-root .ka-models-quiet .ka-cap-inline .ka-cap-v4-section:last-child{border-bottom:0}
.ka-root .ka-models-quiet .ka-cap-inline .ka-cap-v4-overview-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
.ka-root .ka-models-quiet .ka-cap-inline .ka-cap-v4-stat{display:flex;flex-direction:column;align-items:flex-start;gap:3px;padding:8px 10px;border:0;border-radius:7px;background:var(--ka-surface-2);min-width:0}
.ka-root .ka-models-quiet .ka-cap-inline .ka-cap-v4-stat strong{text-align:start;font-size:18px;overflow-wrap:anywhere}
.ka-root .ka-models-quiet .ka-cap-inline .ka-cap-v4-overview .ka-cap-group-title{display:none}
@container model-directory (max-width:680px){
 .ka-root .ka-models-quiet .ka-model-topbar{grid-template-areas:"search" "controls";grid-template-columns:minmax(0,1fr)}
 .ka-root .ka-models-quiet .ka-model-actions{grid-template-columns:repeat(3,minmax(0,1fr))}
 .ka-root .ka-models-quiet .ka-model-workspace{grid-template-columns:minmax(0,1fr);grid-template-rows:minmax(230px,auto) minmax(460px,1fr);overflow:auto}
 .ka-root .ka-models-quiet .ka-model-directory{min-height:230px}
 .ka-root .ka-models-quiet .ka-model-detail-column{min-height:460px;max-height:none}
}
@container model-directory (max-width:390px){
 .ka-root .ka-models-quiet .ka-model-actions :is(.ka-quiet-export,.ka-quiet-import){white-space:normal;font-size:11px;padding:0 7px}
 .ka-root .ka-models-quiet :is(.ka-model-provider-head,.ka-model-v4-row){grid-template-columns:minmax(0,1fr) minmax(100px,.8fr)}
 .ka-root .ka-models-quiet .ka-model-provider-colhead:nth-child(2),.ka-root .ka-models-quiet .ka-model-v4-row>.ka-model-v4-limits{display:none}
}

/* Sidebar geometry depends on the embedded viewport, never translated text length. */
@container byo-workspace (min-width:920px){
 .ka-root .ka-side{gap:3px;min-height:0}
 .ka-root .ka-side-navwrap{flex:1 1 0;align-self:stretch;align-items:stretch;width:100%;min-width:0;min-height:0;overflow:visible;padding-bottom:0;scrollbar-gutter:auto}
 .ka-root .ka-side-navwrap .ka-nav{display:grid;grid-template-columns:minmax(0,1fr);grid-auto-rows:minmax(0,1fr);justify-items:stretch;width:100%;min-width:0;height:100%;max-height:340px;min-height:0;gap:2px;overflow:visible;flex:1 1 0}
 .ka-root .ka-side-navwrap .ka-navbtn{justify-self:stretch;width:100%;max-width:none;min-width:0;min-height:0;height:100%;padding:0 9px;gap:8px;white-space:nowrap;line-height:1.25}
 .ka-root .ka-side-navwrap .ka-nav-label{min-width:0;white-space:nowrap;font-size:12px}
 .ka-root .ka-side .ka-health-line{flex-wrap:nowrap;min-height:20px;gap:4px}
 .ka-root .ka-side-config{box-sizing:border-box;flex:0 0 auto;block-size:clamp(142px,23cqh,196px);min-block-size:0;max-block-size:none;overflow:visible}
 .ka-root .ka-side-config-title{display:flex;flex-wrap:nowrap;min-block-size:2.7em;gap:4px}
 .ka-root .ka-side-config-heading,.ka-root .ka-side-config-title .ka-chip{white-space:nowrap;overflow:visible;max-width:none;overflow-wrap:normal;font-size:10px}
 .ka-root .ka-side-config>.ka-side-config-desc{overflow:visible;max-height:none;height:auto;min-height:0;scrollbar-gutter:auto;display:block;-webkit-line-clamp:unset}
}
@container byo-workspace (min-width:920px) and (max-height:620px){
 .ka-root .ka-side{padding:8px 8px 10px;gap:2px}
 .ka-root .ka-side-status{padding:5px 3px;margin:0 3px 3px}
 .ka-root .ka-side .ka-brand{padding:2px 5px 6px}
 .ka-root .ka-side-config{block-size:122px;padding:9px 10px}
 .ka-root .ka-side-config-title{min-block-size:1.8em;margin-bottom:4px}
 .ka-root .ka-side-config-desc{margin-top:4px}
}
@container byo-workspace (max-width:919px){
 .ka-root .ka-side-navwrap{overflow:visible}
 .ka-root .ka-side-navwrap .ka-nav{min-width:0;display:flex;flex-wrap:wrap;overflow:visible;gap:2px}
 .ka-root .ka-side-navwrap .ka-navbtn{min-height:32px;padding:4px 7px}
}
/* Complete localized summaries, sized for the available fixed card, never clipped. */
.ka-root .ka-side-copy-full,.ka-root .ka-side-copy-medium{display:none}
.ka-root .ka-side-copy-compact{display:inline}
@container byo-workspace (min-width:920px) and (min-height:650px){
 .ka-root .ka-side-copy-compact{display:none}
 .ka-root .ka-side-copy-medium{display:inline}
}
@container byo-workspace (min-width:1200px) and (min-height:820px){
 .ka-root .ka-side-copy-medium{display:none}
 .ka-root .ka-side-copy-full{display:inline}
}
@container byo-workspace (min-width:1320px) and (min-height:840px){
 .ka-root .ka-side-config-desc{font-size:12px;line-height:1.5}
}

/* Each model pane owns only its content scroll surface. Preserve selected
   row outlines at provider boundaries, and reserve the fixed drawer overview. */
.ka-root .ka-models-quiet .ka-model-directory>.ka-model-pane-title{flex:0 0 auto}
.ka-root .ka-models-quiet .ka-model-directory>.ka-model-v4-catalog{flex:1 1 0;min-height:0;max-height:none;overflow:auto;overscroll-behavior:contain;padding:1px 2px 4px;scrollbar-gutter:auto}
.ka-root .ka-models-quiet .ka-model-provider-group{overflow:visible;margin-bottom:12px;padding-bottom:3px}
.ka-root .ka-models-quiet .ka-model-provider-group:last-child{margin-bottom:0}
.ka-root .ka-models-quiet .ka-model-v4-row:last-child{border-bottom:1px solid transparent}
.ka-root .ka-models-quiet .ka-model-v4-row.ka-model-active:last-child{border-bottom-color:var(--ka-accent)}
.ka-root .ka-models-quiet .ka-cap-inline>.ka-cap-drawer-head{flex:0 0 auto}
.ka-root .ka-models-quiet .ka-cap-inline>.ka-cap-fixed-overview{flex:0 0 auto;min-width:0;padding:9px 15px 0}
.ka-root .ka-models-quiet .ka-cap-inline>.ka-cap-drawer-content{flex:1 1 0;min-height:0;padding:0 15px 10px;overflow-y:auto;overscroll-behavior:contain;scrollbar-gutter:auto}
/* Distribute the eight closed disclosures across available space. Expanded
   disclosures retain their natural size so every field can be reached. */
.ka-root .ka-models-quiet .ka-cap-inline>.ka-cap-drawer-content:not(:has(>.ka-cap-v4-section[open])){display:flex;flex-direction:column}
.ka-root .ka-models-quiet .ka-cap-inline>.ka-cap-drawer-content:not(:has(>.ka-cap-v4-section[open]))>.ka-cap-v4-section{flex:1 0 auto;min-height:32px}
.ka-root .ka-models-quiet .ka-cap-inline>.ka-cap-drawer-content:not(:has(>.ka-cap-v4-section[open]))>.ka-cap-v4-section>summary{height:100%}

/* Final navigation-specific reset also covers the loading shell. */
.ka-root .ka-side-navwrap .ka-navbtn .ka-ic,
.ka-root[data-ka-scheme] .ka-side-navwrap .ka-navbtn .ka-ic,
.ka-root[data-ka-scheme] .ka-side-navwrap .ka-navbtn.on .ka-ic,
.ka-root:not([data-ka-scheme="dark"]) .ka-side-navwrap .ka-navbtn.on .ka-ic{box-sizing:border-box;width:22px;height:22px;flex:0 0 22px;display:grid;place-items:center;border:0;padding:0;margin:0;background:transparent;box-shadow:none;line-height:0}
.ka-root .ka-side-navwrap .ka-navbtn .ka-ic>svg.ka-nav-pictogram{display:block;position:static;inset:auto;box-sizing:border-box;width:22px;height:22px;min-width:22px;min-height:22px;max-width:22px;max-height:22px;flex:0 0 22px;padding:0;margin:0;border:0;transform:none;overflow:hidden;shape-rendering:geometricPrecision}
.ka-root .ka-side-navwrap .ka-navbtn .ka-nav-ring{visibility:hidden;stroke:currentColor;stroke-opacity:.55;fill:currentColor;fill-opacity:.07}
.ka-root .ka-side-navwrap .ka-navbtn.on .ka-nav-ring{visibility:visible}
@media(forced-colors:active){.ka-root .ka-side-navwrap .ka-navbtn.on .ka-nav-ring{stroke:Highlight;stroke-opacity:1;fill:none}.ka-root .ka-side-navwrap .ka-navbtn.on .ka-nav-glyph{stroke:Highlight}}
/* Form details: natural header, full-height content, no nested scroll surface.
   Both data groups share spare height; labels may wrap without being clipped. */
.ka-root .ka-mode-body>.ka-mode-detail.fill>.ka-panel-body{display:flex;flex-direction:column;overflow:visible}
.ka-root .ka-mode-detail-content{display:flex;flex:1 0 auto;flex-direction:column;min-width:0;gap:0}
.ka-root .ka-mode-detail-content>.ka-mode-kv{flex:1 0 auto;grid-template-rows:repeat(6,minmax(auto,1fr));align-items:center;gap:6px 12px;font-size:11px;line-height:1.35}
.ka-root .ka-mode-detail-content>.ka-profile-bars{display:grid;flex:1 0 auto;grid-template-rows:repeat(6,minmax(auto,1fr));gap:5px;margin:5px 0 0}
.ka-root .ka-mode-detail-content .ka-bar-row{grid-template-columns:minmax(0,.95fr) minmax(24px,1.5fr) 32px;gap:6px;font-size:10px;line-height:1.35}
.ka-root .ka-mode-detail-content .ka-bar-row>span{min-width:0;overflow-wrap:anywhere}
.ka-root .ka-mode-detail-content>.ka-mode-empty{flex:1 0 auto;display:grid;place-items:center}
.ka-root .ka-mode-usage>.ka-panel-body>.ka-mode-usage-scroll{scrollbar-gutter:auto;margin-top:4px}
@container byo-workspace (max-height:760px){
 .ka-root .ka-mode-body>.ka-panel.fill>.ka-panel-head{margin-bottom:8px}
 .ka-root .ka-mode-detail-content>.ka-mode-kv{gap:3px 8px;font-size:10px;line-height:1.25}
 .ka-root .ka-mode-detail-content>.ka-profile-bars{gap:2px;margin-top:3px}
 .ka-root .ka-mode-detail-content .ka-bar-row{font-size:9px;line-height:1.25;gap:4px}
 .ka-root .ka-mode-detail-content>.ka-sep{margin:6px 0}
}
/* At genuinely small sizes allow the existing page scroll, not an inner
   detail scrollbar or clipped text. Usage history remains independently scrollable. */
@container byo-workspace (max-height:640px){
 .ka-root[data-ka-page="modes"] .ka-content{overflow:auto}
 .ka-root[data-ka-page="modes"] .ka-content>.ka-page{height:auto;min-height:100%;overflow:visible}
 .ka-root .ka-mode-page .ka-mode-body{flex:1 0 410px;min-height:410px}
}
@container byo-workspace (max-width:919px){
 .ka-root .ka-mode-page .ka-mode-body{grid-template-columns:minmax(0,1fr);grid-template-rows:auto auto;flex:1 0 auto;overflow:visible}
 .ka-root .ka-mode-page .ka-mode-body>.ka-panel.fill{min-height:410px;height:auto}
 .ka-root .ka-mode-page .ka-mode-body>.ka-mode-usage.fill{height:410px}
}
`
