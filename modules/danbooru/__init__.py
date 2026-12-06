"""Danbooru module — native browser toolkit for CyberHub.

Vanilla JavaScript implementation inspired by the standalone Danbooru Toolkit.
Tag workflows are fully local in the browser. Auto-Tag optionally streams a
user-configured ONNX model and labels JSON through authenticated hub routes and
loads onnxruntime-web only when requested.

The page carries two scripts. The first defines ``window.DanbooruCore``: the
DOM-free CSV, search, prompt and formatting logic that ``tests/danbooru.test.cjs``
runs in Node. The second wires the interface.
"""

import os
from core import Module
from core.server import build_shell


class DanbooruModule(Module):
    name = "Danbooru"
    version = "1.1.0"
    icon = "\U0001F3F7"  # 🏷
    description = "Danbooru tag lookup, prompt building, checking, random prompts, and optional ONNX auto-tagging."
    order = 35

    settings_schema = {
        "csv_file": {
            "type": "file", "override": True,
            "label": "Tag database CSV override",
            "desc": "Optional override. Default: resources/danbooru/tags.csv",
            "ext": ".csv", "default": "",
            "placeholder": "Leave empty to use resources/danbooru/tags.csv",
        },
        "model_file": {
            "type": "file", "override": True,
            "label": "Auto-Tag ONNX model override",
            "desc": "Optional override. Default: resources/danbooru/model_fp16.onnx",
            "ext": ".onnx", "default": "",
            "placeholder": "Leave empty to use resources/danbooru/model_fp16.onnx",
        },
        "tags_file": {
            "type": "file", "override": True,
            "label": "Auto-Tag labels JSON override",
            "desc": "Optional override. Default: resources/danbooru/tags.json",
            "ext": ".json", "default": "",
            "placeholder": "Leave empty to use resources/danbooru/tags.json",
        },
    }

    RESOURCE_DEFAULTS = {
        "csv_file": ("danbooru", "tags.csv"),
        "model_file": ("danbooru", "model_fp16.onnx"),
        "tags_file": ("danbooru", "tags.json"),
    }

    # Prompting guides shipped in resources/guides/. Only these files are served.
    GUIDES = (
        ("illustrious-noobai", "Illustrious_NoobAI_Prompting_Master_Guide.pdf",
         "Illustrious / NoobAI Prompting Master Guide"),
        ("pony", "Pony_Prompting_Master_Guide.pdf", "Pony Prompting Master Guide"),
    )

    def routes_get(self):
        return {
            "/danbooru": self._page,
            "/api/danbooru/status": self._api_status,
            "/api/danbooru/guide": self._api_what_is_danbooru,
            "/api/danbooru/what-is-danbooru": self._api_what_is_danbooru,
        }

    def prefix_routes(self):
        return {
            "/danbooru/assets/": self._serve_asset,
            "/danbooru/guides/": self._serve_guide,
        }

    def _page(self, handler, qs):
        html = build_shell(
            self.hub.registry,
            self.hub.settings,
            active_key="danbooru",
            page_title="Danbooru",
            body_html=PAGE_BODY,
        )
        handler.respond_html(html)

    def _resource(self, key):
        """Resolve a Danbooru resource: optional Settings override, else resources/danbooru/."""
        override = str(self.setting(key, "") or "").strip()
        if override:
            return os.path.abspath(override), "override"
        return os.path.abspath(self.hub.resource_path(*self.RESOURCE_DEFAULTS[key])), "default"

    def _guide_path(self, filename):
        return os.path.abspath(self.hub.resource_path("guides", filename))

    def _guides(self):
        return [
            {"id": guide_id, "title": title, "ready": os.path.isfile(self._guide_path(filename))}
            for guide_id, filename, title in self.GUIDES
        ]

    def _api_status(self, handler, qs):
        csv_file, csv_source = self._resource("csv_file")
        model, model_source = self._resource("model_file")
        tags, tags_source = self._resource("tags_file")
        handler.respond_json({
            "csv_configured": csv_source == "override",
            "csv_ready": os.path.isfile(csv_file),
            "csv_name": os.path.basename(csv_file),
            "csv_path": csv_file, "csv_source": csv_source,
            "model_configured": model_source == "override",
            "model_ready": os.path.isfile(model),
            "model_name": os.path.basename(model),
            "model_path": model, "model_source": model_source,
            "tags_configured": tags_source == "override",
            "tags_ready": os.path.isfile(tags),
            "tags_name": os.path.basename(tags),
            "tags_path": tags, "tags_source": tags_source,
            "auto_tag_ready": bool(os.path.isfile(model) and os.path.isfile(tags)),
            "guides": self._guides(),
        })

    def _api_what_is_danbooru(self, handler, qs):
        path = os.path.abspath(self.hub.resource_path("danbooru", "What_is_Danbooru.md"))
        if not os.path.isfile(path):
            handler.respond_json({"error": "What is Danbooru page not found in resources/danbooru/"}, status=404)
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                text = f.read()
        except OSError as e:
            handler.respond_json({"error": str(e)}, status=500)
            return
        handler.respond_json({"name": os.path.basename(path), "markdown": text})

    def _serve_asset(self, handler, remaining_path):
        asset = (remaining_path or "").strip("/").lower()
        keys = {"csv": "csv_file", "model": "model_file", "tags": "tags_file"}
        key = keys.get(asset)
        if not key:
            handler.respond_json({"error": "Unknown Danbooru asset"}, status=404)
            return
        path, source = self._resource(key)
        if not os.path.isfile(path):
            rel = "/".join(self.RESOURCE_DEFAULTS[key])
            handler.respond_json({"error": f"Resource not found. Place it in resources/{rel} or set an override in Settings."}, status=404)
            return
        handler.serve_file(path)

    def _serve_guide(self, handler, remaining_path):
        guide_id = (remaining_path or "").strip("/").lower()
        if guide_id.endswith(".pdf"):
            guide_id = guide_id[:-4]
        entry = next((g for g in self.GUIDES if g[0] == guide_id), None)
        if entry is None:
            handler.respond_json({"error": "Unknown Danbooru guide"}, status=404)
            return
        path = self._guide_path(entry[1])
        if not os.path.isfile(path):
            handler.respond_json({"error": f"Guide not found. Place it in resources/guides/{entry[1]}."}, status=404)
            return
        handler.serve_file(path)


PAGE_BODY = r"""
<style>
.db-page{height:100%;display:flex;flex-direction:column;background:var(--bg-darkest);color:var(--text)}
.db-head{display:flex;align-items:center;justify-content:space-between;gap:16px;flex-wrap:wrap;padding:10px 22px;border-bottom:1px solid var(--border);background:var(--bg-panel);flex-shrink:0}
.db-brand{display:flex;align-items:center;gap:14px;min-width:0}
.db-brand h1{font-size:16px;color:var(--text-bright);line-height:1.2;margin:0;font-weight:600}
.db-source{display:inline-flex;align-items:center;gap:7px;min-width:0;padding:4px 10px;border:1px solid var(--border);border-radius:999px;background:var(--bg-card);font-size:11.5px;color:var(--text-dim)}
.db-source>span:nth-child(2){overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.db-dot{width:7px;height:7px;border-radius:50%;background:var(--text-dim);flex-shrink:0}
.db-source.ready .db-dot{background:var(--green)}.db-source.temp .db-dot{background:var(--orange)}.db-source.missing .db-dot,.db-source.error .db-dot{background:var(--red)}
.db-source.loading .db-dot{animation:dbpulse 1s ease-in-out infinite}@keyframes dbpulse{50%{opacity:.25}}
.db-icon-btn{border:none;background:none;color:var(--text-dim);cursor:pointer;font-size:14px;line-height:1;padding:0 2px}.db-icon-btn:hover{color:var(--text-bright)}
.db-head-actions{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.db-sep{width:1px;height:22px;background:var(--border)}
.db-format{display:inline-flex;align-items:center;border:1px solid var(--border);border-radius:7px;overflow:hidden;background:var(--bg-card)}
.db-format-label{font-size:11px;color:var(--text-dim);padding:0 8px;text-transform:uppercase;letter-spacing:.5px}
.db-seg{border:none;border-left:1px solid var(--border);background:transparent;color:var(--text-dim);font:inherit;font-family:var(--mono);font-size:11.5px;padding:6px 10px;cursor:pointer}
.db-seg[aria-pressed="true"]{background:var(--accent-glow);color:var(--accent);font-weight:600}
.db-seg:hover{color:var(--text-bright)}
.db-btn{border:1px solid var(--border);background:var(--bg-card);color:var(--text);font:inherit;font-size:12px;padding:6px 12px;border-radius:7px;cursor:pointer;transition:border-color .15s,color .15s,background .15s;white-space:nowrap}
.db-btn:hover:not(:disabled){border-color:var(--accent-dim);color:var(--text-bright)}
.db-btn:disabled{opacity:.45;cursor:not-allowed}
.db-btn.primary{background:var(--accent);color:#fff;border-color:var(--accent)}
.db-btn.primary:hover:not(:disabled){background:var(--accent-dim);color:#fff}
.db-btn.danger{color:var(--red)}.db-btn.ghost{background:transparent}
.db-btn.sm{padding:3px 9px;font-size:11px}
.db-tabs{display:flex;gap:2px;padding:0 14px;border-bottom:1px solid var(--border);background:var(--bg-panel);flex-shrink:0;overflow-x:auto}
.db-tab{position:relative;display:inline-flex;align-items:center;gap:6px;border:none;background:transparent;color:var(--text-dim);font:inherit;font-size:13px;font-weight:500;padding:11px 14px;cursor:pointer;white-space:nowrap}
.db-tab:hover{color:var(--text)}
.db-tab[aria-selected="true"]{color:var(--accent)}
.db-tab[aria-selected="true"]:after{content:'';position:absolute;bottom:0;left:12%;right:12%;height:2px;border-radius:2px;background:var(--accent)}
.db-badge{min-width:18px;padding:0 5px;border-radius:9px;background:var(--bg-hover);color:var(--text);font-size:10.5px;line-height:17px;text-align:center}
.db-badge.warn{background:rgba(239,68,68,.16);color:var(--red)}
.db-alert{display:none;padding:7px 22px;border-bottom:1px solid var(--border);font-size:12px;flex-shrink:0}
.db-alert.on{display:block}.db-alert.ok{color:var(--accent);background:var(--accent-glow)}
.db-alert.warn{color:var(--orange);background:rgba(245,158,11,.08)}.db-alert.err{color:var(--red);background:rgba(239,68,68,.08)}
.db-main{flex:1;min-height:0;overflow:auto;padding:16px 22px}
.db-view{display:none;max-width:1480px;margin:0 auto}
.db-view.active{display:flex;flex-direction:column;gap:12px;animation:dbfade .16s ease-out}
.db-view.fit.active{height:100%;min-height:0}
@keyframes dbfade{from{opacity:.3;transform:translateY(3px)}to{opacity:1;transform:none}}
.db-toolbar,.db-actions,.db-row{display:flex;gap:8px;align-items:center;flex-wrap:wrap}
.db-toolbar .db-search{flex:1;min-width:220px}
.db-input,.db-select,.db-textarea,.db-num{border:1px solid var(--border);border-radius:7px;background:var(--bg-input);color:var(--text);font:inherit;font-size:13px;padding:7px 10px;outline:none}
.db-input:focus,.db-select:focus,.db-textarea:focus,.db-num:focus{border-color:var(--accent)}
.db-input{width:100%;min-width:0}.db-row .db-input{flex:1}
.db-num{width:64px}
.db-textarea{width:100%;min-height:200px;resize:vertical;font-family:var(--mono);font-size:12.5px;line-height:1.7}
.db-check-label{display:inline-flex;align-items:center;gap:6px;font-size:12px;color:var(--text);cursor:pointer;white-space:nowrap}
.db-check-label input,.db-table input[type=checkbox]{accent-color:var(--accent)}
.db-hint{font-size:11.5px;color:var(--text-dim);margin:0;line-height:1.5}
.db-panel{background:var(--bg-panel);border:1px solid var(--border);border-radius:9px;overflow:hidden;display:flex;flex-direction:column;min-height:0}
.db-panel-head{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:9px 13px;border-bottom:1px solid var(--border);font-size:11px;color:var(--text-dim);font-weight:600;text-transform:uppercase;letter-spacing:.5px;flex-shrink:0}
.db-panel-head .db-check-label{text-transform:none;letter-spacing:0;font-weight:400}
.db-panel-pad{padding:12px}
.db-panel-foot{display:flex;gap:8px;flex-wrap:wrap;padding:10px 12px;border-top:1px solid var(--border)}
.db-grow{flex:1;min-height:0}
.db-scroll{flex:1;min-height:0;overflow:auto}
.db-empty{padding:34px 20px;text-align:center;color:var(--text-dim);font-size:13px}
.db-more{padding:10px;text-align:center;border-top:1px solid var(--border)}
.db-split{display:grid;gap:14px;flex:1;min-height:0}
.db-split.lookup{grid-template-columns:minmax(0,1fr) 300px}
.db-split.builder{grid-template-columns:minmax(300px,1fr) minmax(400px,500px)}
.db-split.checker{grid-template-columns:minmax(0,1.2fr) minmax(340px,1fr);align-items:start}
.db-split.tagger{grid-template-columns:360px minmax(0,1fr);align-items:start}
.db-col{display:flex;flex-direction:column;gap:10px;min-height:0;min-width:0}
.db-table{width:100%;border-collapse:collapse}
.db-table th{position:sticky;top:0;background:var(--bg-panel);z-index:1;text-align:left;padding:8px 12px;border-bottom:1px solid var(--border);color:var(--text-dim);font-size:10.5px;font-weight:600;text-transform:uppercase;letter-spacing:.6px}
.db-table td{padding:6px 12px;border-bottom:1px solid var(--border);font-size:12px;vertical-align:middle}
.db-table .num{text-align:right;font-variant-numeric:tabular-nums}
.db-table tbody tr{cursor:pointer}.db-table tbody tr:hover{background:var(--bg-hover)}
.db-table tbody tr.sel{background:var(--bg-active)}
.db-table tbody tr.in-prompt td:first-child:after{content:' \2713';color:var(--green);font-family:var(--font)}
.db-col-check{width:30px}.db-col-act{width:70px}
.db-row-act{display:flex;gap:4px;justify-content:flex-end;align-items:center}
.db-row-act a,.db-row-act button{border:1px solid transparent;background:none;color:var(--text-dim);font:inherit;font-size:12px;border-radius:5px;padding:1px 6px;cursor:pointer;text-decoration:none}
.db-row-act a:hover,.db-row-act button:hover{border-color:var(--border-light);color:var(--text-bright)}
.db-aliases{color:var(--text-dim);font-family:var(--mono);font-size:11px;max-width:260px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.db-via{color:var(--text-dim);font-family:var(--font);font-size:10.5px;margin-left:6px}
.mono{font-family:var(--mono)}
.cat-general{color:#d1d5db}.cat-character{color:#60a5fa}.cat-copyright{color:#fbbf24}.cat-artist{color:#c084fc}.cat-meta{color:#34d399}.cat-other{color:#9ca3af}
body.theme-light .cat-general{color:#334155}
body.theme-light .cat-character{color:#1d4ed8}
body.theme-light .cat-copyright{color:#92400e}
body.theme-light .cat-artist{color:#7e22ce}
body.theme-light .cat-meta{color:#065f46;font-weight:700}
body.theme-light .cat-other{color:#64748b}
@media (prefers-color-scheme: light){
  body.theme-system .cat-general{color:#334155}
  body.theme-system .cat-character{color:#1d4ed8}
  body.theme-system .cat-copyright{color:#92400e}
  body.theme-system .cat-artist{color:#7e22ce}
  body.theme-system .cat-meta{color:#065f46;font-weight:700}
  body.theme-system .cat-other{color:#64748b}
}
.db-chips{display:flex;flex-wrap:wrap;align-content:flex-start;gap:5px}
.db-chipbox{min-height:120px;flex:1;overflow:auto;padding:10px;border:1px dashed var(--border-light);border-radius:8px;background:var(--bg-card)}
.db-chip{display:inline-flex;align-items:center;gap:5px;background:var(--bg-card);border:1px solid var(--border);border-radius:6px;padding:3px 8px;font-size:12px;font-family:var(--mono);line-height:1.5;max-width:100%}
.db-chipbox .db-chip{background:var(--bg-panel);cursor:grab}
.db-chip.sel{border-color:var(--accent);box-shadow:0 0 0 1px var(--accent)}
.db-chip.drop{border-color:var(--accent);border-style:dashed}
.db-chip.dragging{opacity:.4}
.db-chip small{color:var(--text-dim);font-size:10.5px}
.db-chip-w{color:var(--orange);font-size:10.5px}
.db-chip-x{border:none;background:none;color:var(--text-dim);cursor:pointer;font-size:14px;line-height:1;padding:0 0 0 2px}
.db-chip-x:hover{color:var(--red)}
button.db-chip{cursor:pointer;font:inherit;font-family:var(--mono);font-size:12px}
button.db-chip.off{opacity:.4;text-decoration:line-through}
.db-chip.rare{border-style:dashed}
.db-chip-tools{display:flex;align-items:center;gap:6px;flex-wrap:wrap;padding:7px 10px;border:1px solid var(--border);border-radius:8px;background:var(--bg-card);font-size:12px}
.db-chip-tools strong{font-family:var(--mono);font-weight:600;color:var(--text-bright);margin-right:4px;max-width:180px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.db-chip-tools .db-num{width:70px;padding:4px 7px;font-size:12px}
.db-output{background:var(--bg-card);border:1px solid var(--border);border-radius:8px;padding:10px 12px;min-height:56px;max-height:150px;overflow:auto;font-family:var(--mono);font-size:12px;word-break:break-word;color:var(--prompt-text);white-space:pre-wrap}
.db-output.empty{color:var(--text-dim)}
.db-stack{display:flex;flex-direction:column;gap:10px;flex:1;min-height:0}
.db-prompt{flex:1.4}
.db-favs{flex:0 0 auto;max-height:38%}
.db-mini-list{overflow:auto;min-height:0}
.db-mini-item{display:flex;align-items:center;gap:8px;border-bottom:1px solid var(--border);padding:6px 12px;font-size:11.5px}
.db-mini-item:last-child{border-bottom:0}
.db-mini-item .grow{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.db-mini-item .when{color:var(--text-dim);min-width:118px}
.db-split.lookup .db-side{align-self:start;max-height:100%}
.db-side .db-chips{min-height:44px;overflow:auto;flex:0 1 auto}
.db-stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(92px,1fr));gap:8px}
.db-stat{background:var(--bg-panel);border:1px solid var(--border);border-radius:9px;padding:9px 12px}
.db-stat b{display:block;font-size:19px;color:var(--text-bright);font-weight:600;font-variant-numeric:tabular-nums}
.db-stat span{font-size:10.5px;color:var(--text-dim);text-transform:uppercase;letter-spacing:.5px}
.db-stat.bad b{color:var(--red)}.db-stat.warn b{color:var(--orange)}.db-stat.good b{color:var(--green)}
.db-issue{display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:7px 0;border-bottom:1px solid var(--border);font-size:12px}
.db-issue:last-child{border-bottom:0}
.db-issue code{font-family:var(--mono);color:var(--red)}
.db-issue.dup code{color:var(--orange)}
.db-issue-group+.db-issue-group{margin-top:12px}
.db-issue-title{display:flex;justify-content:space-between;align-items:center;font-size:11px;font-weight:600;color:var(--text-dim);text-transform:uppercase;letter-spacing:.5px;margin-bottom:2px}
.db-random-output{font-family:var(--mono);line-height:1.7;word-break:break-word;color:var(--prompt-text);min-height:52px}
.db-scroll-x{overflow-x:auto}
.db-pools td{vertical-align:top}
.db-pools tbody tr{cursor:default}.db-pools tbody tr:hover{background:transparent}
.db-pools .db-input{font-size:12px;padding:5px 8px}
.db-pools textarea{width:100%;min-width:240px;min-height:52px;resize:vertical;font-family:var(--mono);font-size:11.5px;line-height:1.55;border:1px solid var(--border);border-radius:7px;background:var(--bg-input);color:var(--text);padding:5px 8px;outline:none}
.db-pools textarea:focus{border-color:var(--accent)}
.db-pools td.center{text-align:center}
.db-pool-name{width:120px}
.db-pool-hint{font-size:10.5px;color:var(--orange);margin-top:3px}
.pool-weight{min-width:170px}.pool-weight-select{width:76px;padding:5px 6px;font-size:12px}
.pool-weight-args{display:inline-flex;align-items:center;gap:4px;margin-left:5px;vertical-align:middle}
.pool-weight-num{width:56px!important;padding:5px 6px!important;font-family:var(--mono);font-size:11px}
.db-dropzone{height:300px;border:2px dashed var(--border-light);border-radius:10px;display:flex;align-items:center;justify-content:center;text-align:center;color:var(--text-dim);cursor:pointer;overflow:hidden;background:var(--bg-panel);font-size:12.5px;line-height:1.7;outline:none}
.db-dropzone:focus-visible,.db-dropzone.drag{border-color:var(--accent);background:var(--accent-glow)}
.db-dropzone img{max-width:100%;max-height:100%;display:block}
.db-image-info{font-size:11.5px;color:var(--text-dim);min-height:16px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.db-confidence{display:flex;align-items:center;gap:10px;color:var(--text-dim);font-size:12px}
.db-confidence input{flex:1;accent-color:var(--accent)}
.db-confidence span{font-family:var(--mono);color:var(--text);min-width:34px}
.db-rating{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:10px;font-size:12px;color:var(--text-dim)}
.db-rating b{color:var(--text-bright)}
.db-rating small{font-family:var(--mono)}
.db-guide{display:grid;grid-template-columns:280px minmax(0,1fr);gap:14px;align-items:start}
.db-guide-link{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:9px 10px;border:1px solid var(--border);border-radius:8px;background:var(--bg-card);color:var(--text);text-decoration:none;font-size:12.5px;margin-bottom:8px}
.db-guide-link:hover{border-color:var(--accent-dim);color:var(--text-bright)}
.db-guide-link span{color:var(--text-dim);font-size:11px}
.db-guide-link.missing{opacity:.5;pointer-events:none}
.db-keys{display:grid;grid-template-columns:auto 1fr;gap:6px 10px;font-size:12px;align-items:center}
.db-keys kbd{font-family:var(--mono);font-size:11px;padding:1px 6px;border:1px solid var(--border-light);border-bottom-width:2px;border-radius:5px;background:var(--bg-card);color:var(--text-bright);justify-self:start}
.guide-doc{line-height:1.75;font-size:13px;max-width:900px}
.guide-doc h1{font-size:24px;margin:0 0 14px;color:var(--text-bright)}
.guide-doc h2{font-size:18px;margin:24px 0 10px;color:var(--text-bright);border-top:1px solid var(--border);padding-top:18px}
.guide-doc h3{font-size:15px;margin:18px 0 8px;color:var(--text)}
.guide-doc p{margin:0 0 12px}.guide-doc ul,.guide-doc ol{margin:0 0 14px 22px;padding:0}.guide-doc li{margin:5px 0}
.guide-doc blockquote{margin:12px 0;padding:10px 14px;border-left:3px solid var(--accent);background:var(--bg-card);color:var(--text-dim)}
.guide-doc code{font-family:var(--mono);font-size:12px;background:var(--bg-card);border:1px solid var(--border);border-radius:4px;padding:1px 4px}
.guide-doc pre{background:var(--bg-card);border:1px solid var(--border);border-radius:8px;padding:12px;overflow:auto}
.guide-doc pre code{border:0;background:transparent;padding:0}
.guide-doc table{width:100%;border-collapse:collapse;margin:12px 0 18px}
.guide-doc th,.guide-doc td{border:1px solid var(--border);padding:8px 10px;vertical-align:top}
.guide-doc th{background:var(--bg-card);color:var(--text-bright);text-align:left}
.guide-doc hr{border:0;border-top:1px solid var(--border);margin:22px 0}
.guide-doc .loading{color:var(--text-dim);text-align:center;padding:30px}
.toast{position:fixed;bottom:24px;left:50%;transform:translateX(-50%);background:var(--accent);color:#fff;padding:9px 18px;border-radius:8px;font-size:12px;z-index:1000;box-shadow:0 8px 32px rgba(0,0,0,.35);display:none;max-width:80vw}
.toast.err{background:var(--red);color:#fff}
.db-auto{position:relative}
.db-auto-list{position:absolute;top:100%;left:0;right:0;background:var(--bg-panel);border:1px solid var(--border-light);border-top:0;border-radius:0 0 7px 7px;max-height:260px;overflow:auto;z-index:200;display:none;box-shadow:0 8px 24px rgba(0,0,0,.35)}
.db-auto-list.open{display:block}
.db-auto-item{padding:7px 11px;cursor:pointer;display:flex;justify-content:space-between;align-items:center;gap:10px;font-size:12px;border-bottom:1px solid var(--border)}
.db-auto-item:last-child{border-bottom:0}
.db-auto-item:hover,.db-auto-item.focus{background:var(--bg-hover)}
.db-auto-item .name{font-family:var(--mono)}
.db-auto-item .meta{color:var(--text-dim);font-size:10px;text-transform:uppercase;letter-spacing:.5px;white-space:nowrap}
@media(max-width:1100px){
  .db-split.lookup,.db-split.builder,.db-split.checker,.db-split.tagger,.db-guide{grid-template-columns:minmax(0,1fr)}
  .db-view.fit.active{height:auto}
  .db-split .db-scroll{max-height:460px}
  .db-chipbox{min-height:140px}
  .db-favs{max-height:none}
}
</style>
<div class="db-page">
  <header class="db-head">
    <div class="db-brand">
      <h1>Danbooru</h1>
      <div class="db-source loading" id="dbSource"><span class="db-dot"></span><span id="csvInfo">Loading tag database…</span><button class="db-icon-btn" id="clearTempCsv" title="Discard the temporary CSV and reload the configured one" aria-label="Discard the temporary CSV" hidden>×</button></div>
    </div>
    <div class="db-head-actions">
      <div class="db-format" role="group" aria-label="Output format">
        <span class="db-format-label">Output</span>
        <button class="db-seg" id="fmtUnderscore" aria-pressed="true" title="Write tags with underscores, for example long_hair">tag_name</button>
        <button class="db-seg" id="fmtSpace" aria-pressed="false" title="Write tags with spaces, for example long hair">tag name</button>
        <button class="db-seg" id="fmtEscape" aria-pressed="true" title="Escape parentheses in tags, for example artoria_pendragon_\(fate\). A1111, Forge and ComfyUI read plain parentheses as weights.">\( \)</button>
      </div>
      <span class="db-sep"></span>
      <input id="csvFile" type="file" accept=".csv,.txt" hidden>
      <input id="importSettingsFile" type="file" accept=".json" hidden>
      <button class="db-btn" id="openCsv" title="Load a CSV tag database for this browser session only">Load CSV…</button>
      <button class="db-btn" id="reloadCsv" title="Reload resources/danbooru/tags.csv or the override from Settings">Reload</button>
      <button class="db-btn" id="exportSettings" title="Export pools, favorites, history and the output format to a JSON file">Export</button>
      <button class="db-btn" id="importSettings" title="Import pools, favorites, history and the output format from a JSON file">Import</button>
    </div>
  </header>
  <nav class="db-tabs" role="tablist" aria-label="Danbooru tools">
    <button class="db-tab" role="tab" id="tab-lookup" data-tab="lookup" aria-controls="view-lookup" aria-selected="true">Lookup</button>
    <button class="db-tab" role="tab" id="tab-builder" data-tab="builder" aria-controls="view-builder" aria-selected="false">Builder <span class="db-badge" id="badgeBuilder" hidden></span></button>
    <button class="db-tab" role="tab" id="tab-checker" data-tab="checker" aria-controls="view-checker" aria-selected="false">Checker <span class="db-badge warn" id="badgeChecker" hidden></span></button>
    <button class="db-tab" role="tab" id="tab-random" data-tab="random" aria-controls="view-random" aria-selected="false">Random</button>
    <button class="db-tab" role="tab" id="tab-tagger" data-tab="tagger" aria-controls="view-tagger" aria-selected="false">Auto-Tag</button>
    <button class="db-tab" role="tab" id="tab-guide" data-tab="guide" aria-controls="view-guide" aria-selected="false">Guide</button>
  </nav>
  <div class="db-alert" id="status" role="status"></div>
  <main class="db-main">
    <section class="db-view fit active" id="view-lookup" role="tabpanel" aria-labelledby="tab-lookup">
      <div class="db-toolbar">
        <div class="db-search"><input class="db-input" id="lookupQuery" type="search" placeholder="Search tags or aliases…   ( / )" autocomplete="off" spellcheck="false" aria-label="Search tags"></div>
        <label class="db-check-label"><input type="checkbox" id="lookupExact"> Exact match</label>
        <select class="db-select" id="lookupSort" aria-label="Sort results"><option value="freq">Best match</option><option value="alpha">A–Z</option></select>
        <select class="db-select" id="resultLimit" aria-label="Results per page" title="Results shown at once"><option value="25">25</option><option value="50" selected>50</option><option value="100">100</option><option value="200">200</option><option value="all">All</option></select>
      </div>
      <div class="db-split lookup">
        <div class="db-panel">
          <div class="db-panel-head"><span>Tag results</span><span id="lookupCount">0</span></div>
          <div class="db-scroll">
            <table class="db-table"><thead><tr><th class="db-col-check"></th><th>Tag</th><th>Category</th><th class="num">Posts</th><th>Aliases</th><th class="db-col-act"></th></tr></thead><tbody id="lookupRows"></tbody></table>
            <div class="db-empty" id="lookupEmpty">Loading tag database…</div>
            <div class="db-more" id="lookupMore" hidden><button class="db-btn sm" id="lookupMoreBtn">Show more</button></div>
          </div>
        </div>
        <aside class="db-panel db-side">
          <div class="db-panel-head"><span>Selection</span><span id="selectionCount">0</span></div>
          <div class="db-panel-pad db-chips" id="selectionChips"></div>
          <div class="db-panel-foot"><button class="db-btn primary" id="lookupToBuilder" disabled>Add to Builder</button><button class="db-btn" id="copySelection" disabled>Copy</button><button class="db-btn ghost" id="clearSelection" disabled>Clear</button></div>
          <div class="db-panel-pad"><p class="db-hint">Click rows to select tags. Double-click or + adds one tag to Builder. ↗ opens the tag's wiki page on danbooru.donmai.us.</p></div>
        </aside>
      </div>
    </section>
    <section class="db-view fit" id="view-builder" role="tabpanel" aria-labelledby="tab-builder">
      <div class="db-split builder">
        <div class="db-col">
          <input class="db-input" id="builderSearch" type="search" placeholder="Search tags; click a row to add it, Enter adds the top result…" autocomplete="off" spellcheck="false" aria-label="Search tags to add">
          <div class="db-panel db-grow">
            <div class="db-scroll">
              <table class="db-table"><thead><tr><th>Tag</th><th>Category</th><th class="num">Posts</th></tr></thead><tbody id="builderRows"></tbody></table>
              <div class="db-empty" id="builderEmpty">Loading tag database…</div>
              <div class="db-more" id="builderMore" hidden><button class="db-btn sm" id="builderMoreBtn">Show more</button></div>
            </div>
          </div>
        </div>
        <div class="db-col">
          <div class="db-panel db-prompt">
            <div class="db-panel-head"><span>Prompt · <span id="builderTotal">0</span></span><label class="db-check-label"><input type="checkbox" id="builderSort"> Auto-sort</label></div>
            <div class="db-panel-pad db-stack">
              <div class="db-auto"><input class="db-input" id="builderAuto" placeholder="Type a tag to add (autocomplete)…" autocomplete="off" spellcheck="false" aria-label="Add a tag"><div class="db-auto-list" id="builderAutoList" role="listbox"></div></div>
              <div class="db-chips db-chipbox" id="builderChips" aria-label="Prompt tags"></div>
              <div class="db-chip-tools" id="chipTools" hidden></div>
              <div class="db-output empty" id="builderOutput">Add tags from Lookup, the search table or the field above.</div>
              <div class="db-actions"><button class="db-btn primary" id="copyBuilder">Copy</button><button class="db-btn" id="sortBuilder" title="Order by subject count, category and post count">Sort</button><button class="db-btn" id="undoBuilder">Undo</button><button class="db-btn" id="builderToChecker">→ Checker</button><button class="db-btn danger" id="clearBuilder">Clear</button></div>
            </div>
          </div>
          <div class="db-panel db-favs">
            <div class="db-panel-head"><span>Favorites</span><button class="db-btn sm ghost danger" id="clearFavorites">Clear all</button></div>
            <div class="db-panel-pad db-row"><input class="db-input" id="favoriteName" placeholder="Name this prompt…"><button class="db-btn" id="saveFavorite">Save</button></div>
            <div class="db-mini-list" id="favoriteList"></div>
          </div>
        </div>
      </div>
    </section>
    <section class="db-view" id="view-checker" role="tabpanel" aria-labelledby="tab-checker">
      <div class="db-split checker">
        <div class="db-col">
          <div class="db-auto"><input class="db-input" id="checkerAuto" placeholder="Quick add: type a tag, Enter appends it to the prompt…" autocomplete="off" spellcheck="false" aria-label="Append a tag"><div class="db-auto-list" id="checkerAutoList" role="listbox"></div></div>
          <textarea class="db-textarea" id="checkerText" placeholder="Paste a prompt: masterpiece, best_quality, 1girl, (blue eyes:1.2), &lt;lora:style:0.8&gt;, BREAK, …" spellcheck="false" aria-label="Prompt to check"></textarea>
          <div class="db-actions"><button class="db-btn primary" id="normalizePrompt" title="Use canonical tag names and the output format; weights, escapes and LoRA stay">Normalize</button><button class="db-btn" id="fixAll" title="Replace each unknown tag with its first suggestion">Fix all</button><button class="db-btn" id="removeUnknown">Remove unknown</button><button class="db-btn" id="removeDuplicates">Remove duplicates</button><button class="db-btn" id="copyChecker">Copy</button><button class="db-btn" id="checkerToBuilder">→ Builder</button><button class="db-btn danger ghost" id="clearChecker">Clear</button></div>
          <p class="db-hint">The check runs while you type. Weights such as (tag:1.2), escaped parentheses, LoRA, embeddings and BREAK are recognised and kept.</p>
        </div>
        <div class="db-col">
          <div class="db-stats" id="checkerStats"></div>
          <div class="db-panel"><div class="db-panel-head"><span>Issues</span><span id="unknownCount">0</span></div><div class="db-panel-pad" id="checkerIssues"></div></div>
          <div class="db-panel"><div class="db-panel-head"><span>Known tags</span><span id="knownCount">0</span></div><div class="db-panel-pad db-chips" id="knownTags"></div></div>
        </div>
      </div>
    </section>
    <section class="db-view" id="view-random" role="tabpanel" aria-labelledby="tab-random">
      <div class="db-toolbar"><button class="db-btn primary" id="generateRandom">Generate</button><button class="db-btn" id="randomToBuilder">→ Builder</button><button class="db-btn" id="copyRandom">Copy</button><span class="db-hint">Uses the output format in the header. Locked pools keep their last pick.</span></div>
      <div class="db-panel db-panel-pad db-random-output" id="randomOutput">Generate a prompt from the pools below.</div>
      <div class="db-panel">
        <div class="db-panel-head"><span>Tag pools</span><span class="db-row"><button class="db-btn sm" id="addPool">+ Add pool</button><button class="db-btn sm ghost" id="resetPools">Reset</button></span></div>
        <div class="db-scroll-x"><table class="db-table db-pools"><thead><tr><th>Pool</th><th>Pick</th><th>Weight</th><th>Lock</th><th>On</th><th>Tags (comma separated)</th><th></th></tr></thead><tbody id="poolRows"></tbody></table></div>
      </div>
      <div class="db-panel"><div class="db-panel-head"><span>History</span><button class="db-btn sm ghost danger" id="clearHistory">Clear</button></div><div class="db-mini-list" id="historyList" style="max-height:240px"></div></div>
    </section>
    <section class="db-view" id="view-tagger" role="tabpanel" aria-labelledby="tab-tagger">
      <div class="db-split tagger">
        <div class="db-col">
          <input id="tagImage" type="file" accept="image/*" hidden>
          <div class="db-dropzone" id="dropzone" tabindex="0" role="button" aria-label="Choose an image to tag"><div id="dropPrompt"><strong>Drop an image here</strong><br>click to choose one, or paste with Ctrl/⌘+V</div></div>
          <div class="db-image-info" id="imageInfo"></div>
          <div class="db-confidence"><label for="threshold">Threshold</label><input type="range" min="5" max="95" value="35" id="threshold"><span id="thresholdLabel">0.35</span></div>
          <div class="db-actions"><button class="db-btn primary" id="predict" disabled>Analyze image</button><button class="db-btn" id="loadModel">Load model</button></div>
          <p class="db-hint" id="taggerConfig">Checking configuration…</p>
        </div>
        <div class="db-panel">
          <div class="db-panel-head"><span>Predicted tags</span><span id="predictionCount">0</span></div>
          <div class="db-panel-pad">
            <div class="db-rating" id="ratingInfo" hidden></div>
            <div class="db-chips" id="predictionTags"><span class="db-hint">Choose an image and analyze it. The model loads on first use.</span></div>
            <div class="db-actions" style="margin-top:14px"><button class="db-btn" id="predCopy" disabled>Copy</button><button class="db-btn" id="predToBuilder" disabled>→ Builder</button><button class="db-btn" id="predToChecker" disabled>→ Checker</button></div>
            <p class="db-hint" style="margin-top:10px">Click a tag to leave it out. Move the threshold to show more or fewer tags without analyzing again. Ratings are shown apart and never added to a prompt.</p>
          </div>
        </div>
      </div>
    </section>
    <section class="db-view" id="view-guide" role="tabpanel" aria-labelledby="tab-guide">
      <div class="db-guide">
        <aside class="db-col">
          <div class="db-panel"><div class="db-panel-head">Prompting guides</div><div class="db-panel-pad" id="guideList"><span class="db-hint">Checking guides…</span></div></div>
          <div class="db-panel"><div class="db-panel-head">Shortcuts</div><div class="db-panel-pad db-keys">
            <kbd>/</kbd><span>Focus the search or prompt field</span>
            <kbd>Enter</kbd><span>Add the highlighted or top tag</span>
            <kbd>+</kbd><span>Raise the weight of the selected chip</span>
            <kbd>−</kbd><span>Lower the weight of the selected chip</span>
            <kbd>Alt ← →</kbd><span>Move the selected chip</span>
            <kbd>Del</kbd><span>Remove the selected chip</span>
          </div></div>
        </aside>
        <article class="db-panel db-panel-pad guide-doc" id="guideDoc"><div class="loading">Loading the Danbooru guide…</div></article>
      </div>
    </section>
  </main>
</div><div class="toast" id="toast" role="status" aria-live="polite"></div>
<script>
/* DanbooruCore: DOM-free tag, prompt and CSV logic. Tests load this block in Node. */
(function(root){
'use strict';
var CAT={0:'general',1:'artist',2:'unknown',3:'copyright',4:'character',5:'meta',6:'invalid',7:'general',8:'artist',9:'contributor',10:'copyright',11:'character',12:'species',13:'invalid',14:'meta',15:'lore'};
var ORDER=[4,11,3,10,1,8,0,7,12,5,14,15,9,2,6,13];
var RANK={};ORDER.forEach(function(c,i){RANK[c]=i;});
var MAIN={general:1,artist:1,copyright:1,character:1,meta:1};
var KEYWORDS={BREAK:1,AND:1,ADDCOMM:1,ADDBASE:1,ADDCOL:1,ADDROW:1};
var QUALITY=['masterpiece','best_quality','high_quality','highres','absurdres'];
var RARE_POSTS=100;
var OPEN='([{',CLOSE=')]}';
var WEIGHT_RE=/:\s*(-?\d*\.?\d+)\s*$/;

function categoryName(cat){return CAT[cat]||'general';}
function categoryClass(cat){var c=CAT[cat];return 'cat-'+(MAIN[c]?c:'other');}
function unescapeTag(s){return String(s).replace(/\\([()\[\]{}])/g,'$1');}
function keyOf(v){return unescapeTag(String(v==null?'':v).trim()).replace(/\s+/g,'_').toLowerCase();}
function emptyDb(){return {items:[],map:{},aliases:{},loaded:false,name:'',hasFreq:false};}

function parseCsv(text,name){
  var lines=String(text||'').split(/\r?\n/).filter(function(x){return x.trim()&&x.trim().charAt(0)!=='#';});
  if(!lines.length)throw new Error('CSV is empty');
  var first=lines[0],delim=first.indexOf('|')>=0?'|':first.indexOf('\t')>=0?'\t':';';
  if(first.indexOf(',')>=0)delim=',';
  function row(line){
    if(delim!==',')return line.split(delim);
    var out=[],cur='',q=false;
    for(var i=0;i<line.length;i++){var ch=line[i];if(ch==='"'){q=!q;}else if(ch===','&&!q){out.push(cur);cur='';}else cur+=ch;}
    out.push(cur);return out;
  }
  var items=[],map={},aliases={},hasFreq=false;
  lines.forEach(function(line){
    var c=row(line);if(!c.length)return;
    var tag=(c[0]||'').trim();if(!tag||tag.toLowerCase()==='tag'||tag.toLowerCase()==='id')return;
    var cat=0,freq=0,als=[];
    if(delim===','&&c.length>=3){cat=parseInt(c[1],10);if(isNaN(cat))cat=0;freq=parseInt(c[2],10)||0;if(c.length>=4)als=(c[3]||'').split(/[, ]+/).filter(Boolean);}
    else if(delim===','&&c.length===2){freq=parseInt(c[1],10)||0;}
    else{tag=(c.length>=2?c[1]:c[0]||'').trim();freq=parseInt(c.length>=4?c[3]:c[2],10)||0;}
    if(!tag)return;
    var low=tag.toLowerCase();if(map[low])return;
    var item={tag:tag,low:low,cat:cat,freq:freq,aliases:als.map(function(a){return a.toLowerCase();})};
    if(freq>0)hasFreq=true;
    items.push(item);map[low]=item;
    item.aliases.forEach(function(a){if(!aliases[a])aliases[a]=low;});
  });
  if(!items.length)throw new Error('No tags found in CSV');
  QUALITY.forEach(function(tag){if(!map[tag]){var it={tag:tag,low:tag,cat:5,freq:999999,aliases:[],synthetic:true};items.push(it);map[tag]=it;}});
  items.sort(function(a,b){return b.freq-a.freq;});
  return {items:items,map:map,aliases:aliases,loaded:true,name:name||'CSV',hasFreq:hasFreq};
}

function lookup(db,v){
  if(!db||!db.loaded)return null;
  var k=keyOf(v);if(!k)return null;
  return db.map[k]||db.map[db.aliases[k]]||null;
}

/* Ranked search: exact tag, exact alias, tag or word start, alias start, substring.
   Items are pre-sorted by post count, so each bucket keeps that order. */
function wordStart(t,low){
  var p=t.indexOf(low);
  while(p>=0){if(p===0||t[p-1]==='_'||t[p-1]==='(')return true;p=t.indexOf(low,p+1);}
  return false;
}
function search(db,q,opts){
  opts=opts||{};
  var limit=opts.limit==null?50:opts.limit;
  if(!db||!db.loaded)return {results:[],total:0};
  var low=keyOf(q),out;
  if(opts.exact&&low){
    var one=lookup(db,low);
    out=one?[{item:one,via:one.low===low?null:low}]:[];
  }else if(!low){
    out=db.items.map(function(it){return {item:it,via:null};});
  }else{
    var buckets=[[],[],[],[],[],[]];
    for(var i=0;i<db.items.length;i++){
      var it=db.items[i],t=it.low,r=-1,via=null;
      if(t===low)r=0;
      else if(t.indexOf(low)>=0)r=wordStart(t,low)?2:4;
      if(r!==0&&it.aliases.length){
        for(var j=0;j<it.aliases.length;j++){
          var a=it.aliases[j];
          if(a===low){r=1;via=a;break;}
          if(a.indexOf(low)===0){if(r<0||r>3){r=3;via=a;}}
          else if(r<0&&a.indexOf(low)>=0){r=5;via=a;}
        }
      }
      if(r>=0)buckets[r].push({item:it,via:via});
    }
    out=[].concat.apply([],buckets);
  }
  if(opts.sort==='alpha')out.sort(function(a,b){return a.item.low<b.item.low?-1:a.item.low>b.item.low?1:0;});
  return {results:limit===Infinity?out:out.slice(0,limit),total:out.length};
}

function isEscaped(s,i){var n=0;while(i>0&&s[i-1]==='\\'){n++;i--;}return n%2===1;}
function counts(s){
  var o={'(':0,'[':0,'{':0},c={'(':0,'[':0,'{':0};
  for(var i=0;i<s.length;i++){
    if(isEscaped(s,i))continue;
    var k=OPEN.indexOf(s[i]);if(k>=0)o[OPEN[k]]++;
    k=CLOSE.indexOf(s[i]);if(k>=0)c[OPEN[k]]++;
  }
  return {open:o,close:c};
}
function matchingClose(s){
  var k=OPEN.indexOf(s[0]);if(k<0)return -1;
  var o=OPEN[k],c=CLOSE[k],depth=0;
  for(var i=0;i<s.length;i++){
    if(isEscaped(s,i))continue;
    if(s[i]===o)depth++;else if(s[i]===c){depth--;if(depth===0)return i;}
  }
  return -1;
}
/* Split weight and emphasis syntax from a prompt chunk: "(blue eyes:1.2)" -> "(" + "blue eyes" + ":1.2)".
   An unmatched bracket is only syntax when letters or digits remain, so ":)" and ";)" stay tags. */
function peelable(rest){rest=rest.trim();return !rest||/[a-z0-9]/i.test(rest);}
function peel(raw){
  var s=String(raw==null?'':raw).trim(),prefix='',suffix='',weight=null,guard=0,changed=true,m,k,n;
  while(changed&&guard++<32){
    changed=false;
    if(s.length>=2&&matchingClose(s)===s.length-1){prefix+=s[0];suffix=s[s.length-1]+suffix;s=s.slice(1,-1).trim();changed=true;continue;}
    n=counts(s);
    k=CLOSE.indexOf(s[s.length-1]);
    if(k>=0&&!isEscaped(s,s.length-1)&&n.close[OPEN[k]]>n.open[OPEN[k]]&&peelable(s.slice(0,-1))){suffix=s[s.length-1]+suffix;s=s.slice(0,-1).trim();changed=true;continue;}
    k=OPEN.indexOf(s[0]);
    if(k>=0&&n.open[OPEN[k]]>n.close[OPEN[k]]&&peelable(s.slice(1))){prefix+=s[0];s=s.slice(1).trim();changed=true;continue;}
    if(weight===null&&(prefix||suffix)&&(m=s.match(WEIGHT_RE))){weight=parseFloat(m[1]);suffix=m[0].trim()+suffix;s=s.slice(0,s.length-m[0].length).trim();changed=true;}
  }
  return {prefix:prefix,core:s,suffix:suffix,weight:weight};
}
function parseChunk(raw,db){
  var t=String(raw==null?'':raw).trim();
  var tok={raw:t,prefix:'',core:t,suffix:'',weight:null,kind:'tag',key:'',item:null};
  if(!t){tok.kind='syntax';return tok;}
  if(KEYWORDS[t]){tok.kind='keyword';return tok;}
  if(/^<[^<>]*>$/.test(t)||/^embedding:/i.test(t)||/^__\S+__$/.test(t)||t.indexOf('|')>=0){tok.kind='extra';return tok;}
  var direct=lookup(db,t);
  if(direct){tok.key=keyOf(t);tok.item=direct;return tok;}
  var p=peel(t);
  tok.prefix=p.prefix;tok.core=p.core;tok.suffix=p.suffix;tok.weight=p.weight;
  if(!p.core){tok.kind='syntax';return tok;}
  if(/^<[^<>]*>$/.test(p.core)){tok.kind='extra';return tok;}
  tok.key=keyOf(p.core);tok.item=lookup(db,p.core);
  return tok;
}
function parsePrompt(text,db){
  var out={lines:[],tokens:[]};
  String(text==null?'':text).replace(/\r/g,'').split('\n').forEach(function(line){
    var entry={chunks:[],trailingComma:/,\s*$/.test(line),blank:!line.trim()};
    if(!entry.blank)line.split(',').forEach(function(part){
      if(!part.trim())return;
      var tok=parseChunk(part,db);tok.line=out.lines.length;entry.chunks.push(tok);out.tokens.push(tok);
    });
    out.lines.push(entry);
  });
  return out;
}
function analyzePrompt(text,db){
  var parsed=parsePrompt(text,db),seen={},res={parsed:parsed,tags:0,known:[],unknown:[],duplicates:[],rare:[],other:[]};
  parsed.tokens.forEach(function(tok){
    if(tok.kind!=='tag'){if(tok.kind!=='syntax')res.other.push(tok);return;}
    res.tags++;
    var id=tok.item?tok.item.low:tok.key;
    if(seen[id]){tok.duplicate=true;res.duplicates.push(tok);}else seen[id]=1;
    if(tok.item){res.known.push(tok);if(db&&db.hasFreq&&!tok.item.synthetic&&(tok.item.freq||0)<RARE_POSTS)res.rare.push(tok);}
    else res.unknown.push(tok);
  });
  return res;
}
function serializePrompt(parsed,fn){
  var lines=[];
  parsed.lines.forEach(function(line){
    if(line.blank){lines.push('');return;}
    var parts=[];
    line.chunks.forEach(function(tok){var v=fn(tok);if(v!=null&&v!=='')parts.push(v);});
    if(!parts.length&&line.chunks.length)return;
    lines.push(parts.join(', ')+(line.trailingComma&&parts.length?',':''));
  });
  return lines.join('\n');
}
function formatWeight(w){return Number(w).toFixed(2).replace(/0+$/,'').replace(/\.$/,'');}
/* Underscores become spaces only when the tag has two letters or digits in a row, so ^_^ and 0_0 stay. */
function formatTagText(tag,opts){
  opts=opts||{};
  var t=unescapeTag(String(tag==null?'':tag));
  if(opts.spaces&&/[a-z0-9]{2}/i.test(t))t=t.replace(/_/g,' ');
  if(opts.escape)t=t.replace(/([()])/g,'\\$1');
  return t;
}
function tokenText(tok,opts,tag){
  if(tok.kind!=='tag')return tok.raw;
  var core=tag!=null?tag:(tok.item?tok.item.tag:tok.key);
  var grouped=tok.prefix.indexOf('(')>=0||tok.suffix.indexOf(')')>=0;
  return tok.prefix+formatTagText(core,{spaces:opts&&opts.spaces,escape:(opts&&opts.escape)||grouped})+tok.suffix;
}
function normalizePrompt(text,db,opts){return serializePrompt(parsePrompt(text,db),function(tok){return tokenText(tok,opts);});}
function isBalanced(tok){
  for(var i=0;i<OPEN.length;i++){
    var o=OPEN[i],c=CLOSE[i];
    if(tok.prefix.split(o).length-1!==tok.suffix.split(c).length-1)return false;
  }
  return true;
}
/* Remove tokens that match; tokens that would leave a weight group unbalanced are kept and counted. */
function removeTokens(text,db,predicate){
  var a=analyzePrompt(text,db),removed=0,kept=0;
  var out=serializePrompt(a.parsed,function(tok){
    if(!predicate(tok))return tok.raw;
    if(!isBalanced(tok)){kept++;return tok.raw;}
    removed++;return null;
  });
  return {text:out,removed:removed,kept:kept};
}
function replaceTokens(text,db,map,opts){
  return serializePrompt(parsePrompt(text,db),function(tok){
    if(tok.kind==='tag'&&!tok.item&&Object.prototype.hasOwnProperty.call(map,tok.key))return tokenText(tok,opts,map[tok.key]);
    return tok.raw;
  });
}
function effectiveWeight(tok){
  if(tok.weight!=null)return tok.weight;
  var up=tok.prefix.split('(').length-1,down=tok.prefix.split('[').length-1;
  if(!up&&!down)return null;
  return Math.round(Math.pow(1.1,up-down)*100)/100;
}
function entriesFromPrompt(text,db){
  var res={entries:[],skipped:0};
  parsePrompt(text,db).tokens.forEach(function(tok){
    if(tok.kind!=='tag'){if(tok.kind!=='syntax')res.skipped++;return;}
    res.entries.push({tag:tok.item?tok.item.tag:tok.key,weight:effectiveWeight(tok)});
  });
  return res;
}
function formatEntry(e,opts){
  opts=opts||{};
  if(e.weight==null||Number(e.weight)===1)return formatTagText(e.tag,opts);
  return '('+formatTagText(e.tag,{spaces:opts.spaces,escape:true})+':'+formatWeight(e.weight)+')';
}
function formatEntries(entries,opts){return entries.map(function(e){return formatEntry(e,opts);}).join(', ');}
function countRank(k){if(/^\d\+?(girl|boy|other)s?$/.test(k))return 0;if(/^multiple_(girls|boys|others)$/.test(k))return 1;if(k==='solo'||k==='solo_focus')return 2;if(k==='no_humans')return 3;return 9;}
/* Subject count first (1girl, solo), then character, copyright, artist, general, meta; ties by post count. */
function sortEntries(entries,db){
  return entries.map(function(e,i){
    var it=lookup(db,e.tag),cat=it?it.cat:2;
    return {e:e,i:i,count:countRank(keyOf(e.tag)),rank:Object.prototype.hasOwnProperty.call(RANK,cat)?RANK[cat]:ORDER.length,freq:it?(it.freq||0):0};
  }).sort(function(a,b){return a.count-b.count||a.rank-b.rank||b.freq-a.freq||a.i-b.i;}).map(function(x){return x.e;});
}
function editDistance(a,b,max){
  if(a===b)return 0;
  if(Math.abs(a.length-b.length)>max)return max+1;
  var prev2=null,prev=[],cur,i,j;
  for(j=0;j<=b.length;j++)prev[j]=j;
  for(i=1;i<=a.length;i++){
    cur=[i];var best=i;
    for(j=1;j<=b.length;j++){
      var cost=a[i-1]===b[j-1]?0:1,v=Math.min(prev[j]+1,cur[j-1]+1,prev[j-1]+cost);
      if(prev2&&i>1&&j>1&&a[i-1]===b[j-2]&&a[i-2]===b[j-1])v=Math.min(v,prev2[j-2]+1);
      cur[j]=v;if(v<best)best=v;
    }
    if(best>max)return max+1;
    prev2=prev;prev=cur;
  }
  return prev[b.length];
}
function suggestCandidates(db,tag,max){
  max=max||5;
  var key=keyOf(tag).replace(/-/g,'_'),seen={},out=[];
  if(!db||!db.loaded||!key)return out;
  function add(v){var it=lookup(db,v);if(it&&!seen[it.low]){seen[it.low]=1;out.push(it.tag);}return out.length>=max;}
  if(add(key))return out;
  var lim=key.length<=4?1:2,typos=[];
  for(var i=0;i<db.items.length;i++){
    var it=db.items[i],t=it.low;
    if(Math.abs(t.length-key.length)>lim||(t[0]!==key[0]&&t[1]!==key[1]))continue;
    var d=editDistance(key,t,lim);if(d<=lim)typos.push({it:it,d:d});
  }
  typos.sort(function(a,b){return a.d-b.d||b.it.freq-a.it.freq;});
  for(i=0;i<typos.length&&i<max;i++)if(add(typos[i].it.tag))return out;
  var tokens=key.split('_').filter(function(x){return x.length>1;});
  for(i=0;i<tokens.length-1;i++)if(add(tokens[i]+'_'+tokens[i+1]))return out;
  for(i=0;i<tokens.length;i++)if(add(tokens[i]))return out;
  var q=tokens[0]||key;
  db.items.some(function(it){if(it.low.indexOf(q)>=0||it.aliases.some(function(a){return a.indexOf(q)>=0;}))return add(it.tag);return false;});
  return out;
}
function chooseRandom(arr,n,rand){rand=rand||Math.random;var a=arr.slice(),out=[];while(a.length&&out.length<n)out.push(a.splice(Math.floor(rand()*a.length),1)[0]);return out;}
function randomTagText(tag,pool,opts,rand){
  rand=rand||Math.random;opts=opts||{};
  var t=String(tag).trim().replace(/\s+/g,'_'),inner=formatTagText(t,{spaces:opts.spaces,escape:true});
  if(pool.weight==='fixed')return '('+inner+':'+formatWeight(pool.wFixed||1.2)+')';
  if(pool.weight==='random'){var lo=Number(pool.wMin||0.8),hi=Number(pool.wMax||1.5);if(hi<lo){var x=lo;lo=hi;hi=x;}return '('+inner+':'+(lo+rand()*(hi-lo)).toFixed(2)+')';}
  return formatTagText(t,opts);
}
var RATINGS={g:'General',s:'Sensitive',q:'Questionable',e:'Explicit',general:'General',sensitive:'Sensitive',questionable:'Questionable',explicit:'Explicit'};
function ratingLabel(tag){var m=/^rating:(.+)$/.exec(String(tag||''));return m?(RATINGS[m[1]]||m[1]):null;}

root.DanbooruCore={CAT:CAT,ORDER:ORDER,RARE_POSTS:RARE_POSTS,categoryName:categoryName,categoryClass:categoryClass,keyOf:keyOf,unescapeTag:unescapeTag,emptyDb:emptyDb,parseCsv:parseCsv,lookup:lookup,search:search,peel:peel,parseChunk:parseChunk,parsePrompt:parsePrompt,analyzePrompt:analyzePrompt,serializePrompt:serializePrompt,formatWeight:formatWeight,formatTagText:formatTagText,tokenText:tokenText,normalizePrompt:normalizePrompt,isBalanced:isBalanced,removeTokens:removeTokens,replaceTokens:replaceTokens,effectiveWeight:effectiveWeight,entriesFromPrompt:entriesFromPrompt,formatEntry:formatEntry,formatEntries:formatEntries,sortEntries:sortEntries,editDistance:editDistance,suggestCandidates:suggestCandidates,chooseRandom:chooseRandom,randomTagText:randomTagText,ratingLabel:ratingLabel};
})(this);
</script>
<script>
(function(){
'use strict';
var C=window.DanbooruCore;
var $=function(id){return document.getElementById(id);};
var KEYS={pools:'dbt_vanilla_pools',favorites:'dbt_vanilla_favs',history:'dbt_vanilla_hist',prefs:'dbt_vanilla_prefs',builder:'dbt_vanilla_builder',checker:'dbt_vanilla_checker'};
var TABS=['lookup','builder','checker','random','tagger','guide'];
var PAGE=500, MAX_WEIGHT=3, MIN_WEIGHT=0.1;
var NO_DB='No tag database loaded. Add resources/danbooru/tags.csv, set an override in Settings → Danbooru, or load a CSV for this session.';
var DEFAULT_POOLS=[
 {name:'Quality',tags:['masterpiece','best_quality','high_quality','normal_quality','low_quality','worst_quality','highres','absurdres','ultra_detailed','intricate_details'],count:3,enabled:true,locked:false,chosen:null,weight:'none',wFixed:1.2,wMin:0.8,wMax:1.5},
 {name:'Subject',tags:['1girl','1boy','2girls','solo','multiple_girls','couple'],count:1,enabled:true,locked:false,chosen:null,weight:'none',wFixed:1.2,wMin:0.8,wMax:1.5},
 {name:'Hair',tags:['long_hair','short_hair','blonde_hair','black_hair','brown_hair','blue_hair','red_hair','white_hair','pink_hair','silver_hair','twintails','ponytail','braid','bob_cut','messy_hair'],count:2,enabled:true,locked:false,chosen:null,weight:'none',wFixed:1.2,wMin:0.8,wMax:1.5},
 {name:'Eyes',tags:['blue_eyes','red_eyes','green_eyes','brown_eyes','purple_eyes','yellow_eyes','heterochromia','closed_eyes'],count:1,enabled:true,locked:false,chosen:null,weight:'none',wFixed:1.2,wMin:0.8,wMax:1.5},
 {name:'Expression',tags:['smile','blush','laugh','serious','angry','crying','surprised','embarrassed','grin','pout','open_mouth','closed_mouth'],count:1,enabled:true,locked:false,chosen:null,weight:'none',wFixed:1.2,wMin:0.8,wMax:1.5},
 {name:'Outfit',tags:['school_uniform','dress','casual','suit','bikini','kimono','hoodie','armor','maid','nurse','witch','military_uniform','jacket','shirt','skirt'],count:1,enabled:true,locked:false,chosen:null,weight:'none',wFixed:1.2,wMin:0.8,wMax:1.5},
 {name:'Pose',tags:['standing','sitting','kneeling','lying','walking','running','jumping','leaning','arms_up','hand_on_hip','crossed_arms','looking_at_viewer','looking_away','from_behind','from_side'],count:1,enabled:true,locked:false,chosen:null,weight:'none',wFixed:1.2,wMin:0.8,wMax:1.5},
 {name:'Background',tags:['outdoors','indoors','simple_background','white_background','nature','city','sky','forest','beach','sunset','night','rain','snow','classroom','bedroom'],count:1,enabled:true,locked:false,chosen:null,weight:'none',wFixed:1.2,wMin:0.8,wMax:1.5},
 {name:'Angle',tags:['upper_body','full_body','portrait','close-up','cowboy_shot','from_above','from_below','dutch_angle','wide_shot'],count:1,enabled:true,locked:false,chosen:null,weight:'none',wFixed:1.2,wMin:0.8,wMax:1.5},
 {name:'Lighting',tags:['soft_lighting','dramatic_lighting','backlighting','natural_lighting','rim_lighting','sunlight','moonlight','neon_lights','golden_hour','volumetric_lighting'],count:1,enabled:false,locked:false,chosen:null,weight:'none',wFixed:1.2,wMin:0.8,wMax:1.5}
];
var POOL_TEMPLATE={name:'Pool',tags:[],count:1,enabled:true,locked:false,chosen:null,weight:'none',wFixed:1.2,wMin:0.8,wMax:1.5};

function clone(x){return JSON.parse(JSON.stringify(x));}
function loadStore(k,fallback){try{var x=localStorage.getItem(k);return x?JSON.parse(x):fallback;}catch(e){return fallback;}}
function saveStore(k,x){try{localStorage.setItem(k,JSON.stringify(x));}catch(e){}}
function esc(v){return String(v==null?'':v).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];});}
function isObj(x){return !!x&&typeof x==='object'&&!Array.isArray(x);}
function clampNum(v,lo,hi,d){v=Number(v);return isFinite(v)?Math.max(lo,Math.min(hi,v)):d;}
function fmtNum(n){return Number(n||0).toLocaleString();}
function roundW(w){return Math.round(w*100)/100;}

function sanitizePools(list){
  if(!Array.isArray(list))return null;
  return list.filter(isObj).map(function(p,i){
    var x=Object.assign({},POOL_TEMPLATE,p);
    x.name=String(x.name||('Pool '+(i+1))).slice(0,60);
    x.tags=(Array.isArray(x.tags)?x.tags:String(x.tags||'').split(',')).map(function(t){return String(t).trim();}).filter(Boolean);
    x.count=Math.round(clampNum(x.count,1,20,1));x.enabled=!!x.enabled;x.locked=!!x.locked;
    x.chosen=Array.isArray(x.chosen)?x.chosen.map(String):null;
    x.weight=['none','fixed','random'].indexOf(x.weight)>=0?x.weight:'none';
    x.wFixed=clampNum(x.wFixed,0.1,3,1.2);x.wMin=clampNum(x.wMin,0.1,3,0.8);x.wMax=clampNum(x.wMax,0.1,3,1.5);
    return x;
  });
}
function sanitizeList(list,fields){
  if(!Array.isArray(list))return [];
  return list.filter(isObj).filter(function(x){return fields.every(function(f){return typeof x[f]==='string';});}).map(function(x){var o={};fields.forEach(function(f){o[f]=x[f];});return o;});
}
function sanitizePrefs(p){
  p=isObj(p)?p:{};
  return {spaces:p.spaces===true,escape:p.escape!==false,autoSort:p.autoSort===true,threshold:clampNum(p.threshold,0.05,0.95,0.35)};
}
function sanitizeEntries(list){
  if(!Array.isArray(list))return [];
  return list.filter(function(e){return isObj(e)&&typeof e.tag==='string'&&e.tag.trim();}).map(function(e){var w=e.weight==null?null:clampNum(e.weight,MIN_WEIGHT,MAX_WEIGHT,null);return {tag:e.tag.trim(),weight:w===1?null:w};});
}

var DB=C.emptyDb(), dbInfo={state:'loading'}, statusInfo=null;
var pools=sanitizePools(loadStore(KEYS.pools,null))||clone(DEFAULT_POOLS);
var favorites=sanitizeList(loadStore(KEYS.favorites,[]),['name','prompt']);
var historyItems=sanitizeList(loadStore(KEYS.history,[]),['time','prompt']);
var prefs=sanitizePrefs(loadStore(KEYS.prefs,{}));
var builder=sanitizeEntries(loadStore(KEYS.builder,[])), builderUndo=[], chipSel=-1, dragFrom=-1;
var selection=new Map();
var tables={lookup:{results:[],total:0,shown:0},builder:{results:[],total:0,shown:0}};
var lastRandom='', suggestionCache=new Map(), lastAnalysis=null, activeTab='lookup', guideLoaded=false;
var tagger={session:null,labels:null,inputType:'float32',image:null,url:'',scores:[],excluded:new Set(),loading:null};

function savePrefs(){saveStore(KEYS.prefs,prefs);}
function toast(msg,err){var t=$('toast');t.textContent=msg;t.className='toast'+(err?' err':'');t.style.display='block';clearTimeout(t._hide);t._hide=setTimeout(function(){t.style.display='none';},2600);}
function setAlert(msg,kind){var el=$('status');el.textContent=msg;el.className='db-alert on '+(kind||'ok');}
function clearAlert(){var el=$('status');el.textContent='';el.className='db-alert';}
function copyText(s){
  if(!s){toast('Nothing to copy',true);return;}
  function fb(){try{var t=document.createElement('textarea');t.value=s;t.style.position='fixed';t.style.opacity='0';document.body.appendChild(t);t.select();var k=document.execCommand('copy');document.body.removeChild(t);toast(k?'Copied':'Could not copy',!k);}catch(e){toast('Could not copy',true);}}
  if(navigator.clipboard&&window.isSecureContext){navigator.clipboard.writeText(s).then(function(){toast('Copied');}).catch(fb);}else fb();
}
function catOf(tag){var it=C.lookup(DB,tag);return it?it.cat:2;}
function tagTitle(it){return it?(C.categoryName(it.cat)+' · '+fmtNum(it.freq)+' posts'+(it.aliases.length?' · aliases: '+it.aliases.slice(0,6).join(', '):'')):'Not in the tag database';}

/* ---------- Tag database ---------- */
function renderDbStatus(){
  var el=$('dbSource'),info=$('csvInfo'),s=dbInfo.state;
  el.className='db-source '+(s==='ready'?(dbInfo.temporary?'temp':'ready'):s);
  if(s==='ready')info.textContent=fmtNum(DB.items.length)+' tags · '+dbInfo.name+' · '+dbInfo.source;
  else if(s==='loading')info.textContent='Loading tag database…';
  else if(s==='missing')info.textContent='No tag database';
  else info.textContent='Tag database unavailable';
  el.title=s==='ready'?(dbInfo.temporary?'Temporary CSV for this browser session':'Configured tag database'):'';
  $('clearTempCsv').hidden=!(s==='ready'&&dbInfo.temporary);
}
function applyDb(db,info){DB=db;dbInfo=info;suggestionCache.clear();renderDbStatus();refreshAll();}
function getStatus(){return fetch('/api/danbooru/status').then(function(r){if(!r.ok)throw new Error('Could not read the Danbooru configuration.');return r.json();}).then(function(d){statusInfo=d;return d;});}
function loadConfiguredCsv(){
  dbInfo={state:'loading'};renderDbStatus();
  return getStatus().then(function(d){
    if(!d.csv_ready){applyDb(C.emptyDb(),{state:'missing'});setAlert(NO_DB,'warn');return;}
    return fetch('/danbooru/assets/csv').then(function(r){if(!r.ok)throw new Error('The configured CSV file is not available.');return r.text();}).then(function(txt){
      var db=C.parseCsv(txt,d.csv_name||'CSV');clearAlert();
      applyDb(db,{state:'ready',name:d.csv_name||'tags.csv',source:d.csv_source==='override'?'Settings override':'resources/danbooru',temporary:false});
    });
  }).catch(function(e){applyDb(C.emptyDb(),{state:'error'});setAlert(e.message,'err');toast(e.message,true);});
}
function refreshAll(){runLookup();runBuilderSearch();renderBuilder();analyzeChecker();renderPools();renderPredictions();}

/* ---------- Tabs ---------- */
function switchTab(tab,opts){
  if(TABS.indexOf(tab)<0)tab='lookup';
  activeTab=tab;
  Array.prototype.forEach.call(document.querySelectorAll('.db-tab'),function(b){var on=b.dataset.tab===tab;b.setAttribute('aria-selected',on?'true':'false');b.tabIndex=on?0:-1;});
  Array.prototype.forEach.call(document.querySelectorAll('.db-view'),function(v){v.classList.toggle('active',v.id==='view-'+tab);});
  if(!(opts&&opts.noHash)&&location.hash!=='#'+tab){try{window.history.replaceState(null,'','#'+tab);}catch(e){}}
  if(tab==='tagger')loadTaggerStatus();
  if(tab==='guide')loadGuide();
}
function focusPrimary(){var id={lookup:'lookupQuery',builder:'builderSearch',checker:'checkerText',tagger:'dropzone'}[activeTab];if(id){$(id).focus();if($(id).select&&id!=='checkerText')$(id).select();}}

/* ---------- Result tables ---------- */
function resultLimit(){var v=$('resultLimit').value;return v==='all'?PAGE:Math.max(1,parseInt(v,10)||50);}
function lookupRow(r){
  var it=r.item,sel=selection.has(it.low),wiki=it.cat<=6?'<a href="https://danbooru.donmai.us/wiki_pages/'+encodeURIComponent(it.tag)+'" target="_blank" rel="noopener noreferrer" title="Open the wiki page on danbooru.donmai.us (external site)" aria-label="Open wiki page">↗</a>':'';
  return '<tr data-tag="'+esc(it.tag)+'" data-key="'+esc(it.low)+'"'+(sel?' class="sel"':'')+'><td class="db-col-check"><input type="checkbox" tabindex="-1" aria-label="Select '+esc(it.tag)+'"'+(sel?' checked':'')+'></td><td class="mono '+C.categoryClass(it.cat)+'">'+esc(it.tag)+(r.via?'<span class="db-via">← '+esc(r.via)+'</span>':'')+'</td><td>'+esc(C.categoryName(it.cat))+'</td><td class="num">'+fmtNum(it.freq)+'</td><td class="db-aliases" title="'+esc(it.aliases.join(', '))+'">'+esc(it.aliases.slice(0,4).join(', '))+'</td><td class="db-col-act"><span class="db-row-act"><button type="button" data-add title="Add to Builder" aria-label="Add to Builder">+</button>'+wiki+'</span></td></tr>';
}
function builderRow(r,inPrompt){
  var it=r.item;
  return '<tr data-tag="'+esc(it.tag)+'" data-key="'+esc(it.low)+'"'+(inPrompt[it.low]?' class="in-prompt"':'')+' title="'+esc(tagTitle(it))+'"><td class="mono '+C.categoryClass(it.cat)+'">'+esc(it.tag)+(r.via?'<span class="db-via">← '+esc(r.via)+'</span>':'')+'</td><td>'+esc(C.categoryName(it.cat))+'</td><td class="num">'+fmtNum(it.freq)+'</td></tr>';
}
function renderTable(name,append){
  var st=tables[name],body=$(name+'Rows'),from=append?st.prevShown:0,slice=st.results.slice(from,st.shown);
  var inPrompt=name==='builder'?builderKeyMap():null;
  var html=slice.map(function(r){return name==='lookup'?lookupRow(r):builderRow(r,inPrompt);}).join('');
  if(append)body.insertAdjacentHTML('beforeend',html);else body.innerHTML=html;
  var empty=$(name+'Empty');empty.style.display=st.total?'none':'block';
  empty.textContent=DB.loaded?'No matching tags.':(dbInfo.state==='loading'?'Loading tag database…':NO_DB);
  $(name+'More').hidden=st.shown>=st.total;
  $(name+'MoreBtn').textContent='Show '+fmtNum(Math.min(PAGE,st.total-st.shown))+' more ('+fmtNum(st.total-st.shown)+' left)';
  if(name==='lookup')$('lookupCount').textContent=st.total>st.shown?fmtNum(st.shown)+' of '+fmtNum(st.total):fmtNum(st.total);
}
function showMore(name){var st=tables[name];st.prevShown=st.shown;st.shown=Math.min(st.total,st.shown+PAGE);renderTable(name,true);}
function runLookup(){
  var r=C.search(DB,$('lookupQuery').value,{exact:$('lookupExact').checked,sort:$('lookupSort').value,limit:Infinity});
  tables.lookup={results:r.results,total:r.total,shown:Math.min(r.total,resultLimit())};renderTable('lookup');
}
function runBuilderSearch(){
  var r=C.search(DB,$('builderSearch').value,{limit:Infinity});
  tables.builder={results:r.results,total:r.total,shown:Math.min(r.total,100)};renderTable('builder');
}
function debounce(fn,ms){var id;return function(){clearTimeout(id);id=setTimeout(fn,ms);};}

/* ---------- Lookup selection ---------- */
function toggleSelect(tag,key){var it=C.lookup(DB,tag);if(!it)return;if(selection.has(it.low))selection.delete(it.low);else selection.set(it.low,it);renderSelection();}
function renderSelection(){
  var items=Array.from(selection.values());
  $('selectionCount').textContent=items.length;
  $('selectionChips').innerHTML=items.length?items.map(function(it){return '<span class="db-chip '+C.categoryClass(it.cat)+'">'+esc(it.tag)+'<button class="db-chip-x" data-unselect="'+esc(it.low)+'" aria-label="Remove from selection">×</button></span>';}).join(''):'<span class="db-hint">No tags selected.</span>';
  ['lookupToBuilder','copySelection','clearSelection'].forEach(function(id){$(id).disabled=!items.length;});
  Array.prototype.forEach.call($('lookupRows').querySelectorAll('tr[data-key]'),function(tr){var on=selection.has(tr.dataset.key);tr.classList.toggle('sel',on);var cb=tr.querySelector('input[type=checkbox]');if(cb)cb.checked=on;});
}

/* ---------- Builder ---------- */
function entryKey(e){var it=C.lookup(DB,e.tag);return it?it.low:C.keyOf(e.tag);}
function builderKeyMap(){var m={};builder.forEach(function(e){m[entryKey(e)]=1;});return m;}
function saveBuilder(){saveStore(KEYS.builder,builder);}
function pushUndo(){builderUndo.push(clone(builder));if(builderUndo.length>50)builderUndo.shift();}
function insertEntry(tag,weight){
  var it=C.lookup(DB,tag),t=it?it.tag:C.keyOf(tag);if(!t)return false;
  var k=it?it.low:t;if(builder.some(function(e){return entryKey(e)===k;}))return false;
  builder.push({tag:t,weight:weight==null||weight===1?null:weight});return true;
}
function commitBuilder(){if(prefs.autoSort)builder=C.sortEntries(builder,DB);chipSel=Math.min(chipSel,builder.length-1);saveBuilder();renderBuilder();}
function addToBuilder(tag,weight){pushUndo();var ok=insertEntry(tag,weight);if(!ok){builderUndo.pop();toast('Already in the prompt');return false;}commitBuilder();return true;}
function addManyToBuilder(entries,replace){
  pushUndo();if(replace)builder=[];var added=0;
  entries.forEach(function(e){if(insertEntry(e.tag,e.weight))added++;});
  if(!added&&!replace){builderUndo.pop();}
  chipSel=-1;commitBuilder();return added;
}
function builderOutput(){return builder.length?C.formatEntries(builder,prefs)+',':'';}
function renderBuilder(){
  var chips=$('builderChips');
  if(!builder.length){chips.innerHTML='<div class="db-empty" style="width:100%;padding:24px">Add tags from Lookup, the search table or the field above.</div>';}
  else chips.innerHTML=builder.map(function(e,i){
    var it=C.lookup(DB,e.tag),w=e.weight!=null?'<span class="db-chip-w">'+C.formatWeight(e.weight)+'</span>':'';
    return '<span class="db-chip '+C.categoryClass(it?it.cat:2)+(i===chipSel?' sel':'')+'" draggable="true" tabindex="0" data-i="'+i+'" title="'+esc(tagTitle(it))+'">'+esc(e.tag)+w+'<button class="db-chip-x" data-remove="'+i+'" aria-label="Remove '+esc(e.tag)+'">×</button></span>';
  }).join('');
  $('builderTotal').textContent=builder.length;
  var out=builderOutput(),o=$('builderOutput');
  o.textContent=out||'Add tags from Lookup, the search table or the field above.';o.classList.toggle('empty',!out);
  $('builderSort').checked=prefs.autoSort;
  var badge=$('badgeBuilder');badge.hidden=!builder.length;badge.textContent=builder.length;
  renderChipTools();renderFavorites();
  var inPrompt=builderKeyMap();
  Array.prototype.forEach.call($('builderRows').querySelectorAll('tr[data-key]'),function(tr){tr.classList.toggle('in-prompt',!!inPrompt[tr.dataset.key]);});
}
function renderChipTools(){
  var box=$('chipTools'),e=builder[chipSel];
  if(!e){box.hidden=true;box.innerHTML='';return;}
  box.hidden=false;
  box.innerHTML='<strong title="'+esc(e.tag)+'">'+esc(e.tag)+'</strong><span class="db-hint">Weight</span><button class="db-btn sm" data-w="-0.05" aria-label="Lower weight">−</button><input class="db-num" id="chipWeight" type="number" min="'+MIN_WEIGHT+'" max="'+MAX_WEIGHT+'" step="0.05" value="'+(e.weight==null?1:e.weight)+'" aria-label="Weight"><button class="db-btn sm" data-w="0.05" aria-label="Raise weight">+</button><button class="db-btn sm ghost" data-w="reset">Reset</button><span class="db-sep"></span><button class="db-btn sm" data-move="-1" aria-label="Move left">←</button><button class="db-btn sm" data-move="1" aria-label="Move right">→</button><button class="db-btn sm danger ghost" data-remove-sel>Remove</button>';
}
function setWeight(i,w){var e=builder[i];if(!e)return;pushUndo();w=w==null?null:roundW(clampNum(w,MIN_WEIGHT,MAX_WEIGHT,1));e.weight=w===1?null:w;saveBuilder();renderBuilder();}
function moveEntry(from,to){if(from<0||to<0||from>=builder.length||to>=builder.length||from===to)return;pushUndo();var e=builder.splice(from,1)[0];builder.splice(to,0,e);chipSel=to;if(prefs.autoSort){prefs.autoSort=false;savePrefs();toast('Auto-sort turned off to keep your order');}saveBuilder();renderBuilder();}
function removeEntry(i){if(!builder[i])return;pushUndo();builder.splice(i,1);if(chipSel>=builder.length)chipSel=builder.length-1;if(chipSel===i)chipSel=-1;saveBuilder();renderBuilder();}
function renderFavorites(){
  $('favoriteList').innerHTML=favorites.length?favorites.map(function(f,i){return '<div class="db-mini-item"><strong style="min-width:70px;max-width:140px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">'+esc(f.name)+'</strong><span class="mono grow" title="'+esc(f.prompt)+'">'+esc(f.prompt)+'</span><button class="db-btn sm" data-fav-load="'+i+'">Load</button><button class="db-btn sm" data-fav-copy="'+i+'">Copy</button><button class="db-btn sm ghost danger" data-fav-remove="'+i+'" aria-label="Delete favorite">×</button></div>';}).join(''):'<div class="db-empty" style="padding:16px">No favorites yet.</div>';
}

/* ---------- Checker ---------- */
function suggestionsFor(key){if(!suggestionCache.has(key))suggestionCache.set(key,C.suggestCandidates(DB,key,4));return suggestionCache.get(key);}
function stat(n,label,cls){return '<div class="db-stat'+(cls&&n?' '+cls:'')+'"><b>'+fmtNum(n)+'</b><span>'+label+'</span></div>';}
function analyzeChecker(){
  var text=$('checkerText').value,a=C.analyzePrompt(text,DB);lastAnalysis=a;
  var unknownKeys=[],seenU={};a.unknown.forEach(function(t){if(!seenU[t.key]){seenU[t.key]=1;unknownKeys.push(t.key);}});
  $('checkerStats').innerHTML=stat(a.tags,'Tags')+stat(a.known.length,'Known',a.tags&&!a.unknown.length?'good':'')+stat(unknownKeys.length,'Unknown','bad')+stat(a.duplicates.length,'Duplicates','warn')+stat(a.rare.length,'Rare','warn')+stat(a.other.length,'LoRA / other');
  $('knownCount').textContent=a.known.length;
  var issues=unknownKeys.length+a.duplicates.length+a.rare.length;
  $('unknownCount').textContent=issues;
  var badge=$('badgeChecker');badge.hidden=!unknownKeys.length;badge.textContent=unknownKeys.length;
  var html='';
  if(!DB.loaded&&a.tags){html='<span class="db-hint">'+esc(NO_DB)+'</span>';}
  else{
    if(unknownKeys.length){
      var any=false;
      var rows=unknownKeys.map(function(k){var hits=suggestionsFor(k);if(hits.length)any=true;return '<div class="db-issue"><code>'+esc(k)+'</code><span>→</span>'+(hits.length?hits.map(function(h){return '<button class="db-btn sm" data-replace-old="'+esc(k)+'" data-replace-new="'+esc(h)+'">'+esc(h)+'</button>';}).join(''):'<span class="db-hint">no suggestion</span>')+'</div>';}).join('');
      html+='<div class="db-issue-group"><div class="db-issue-title"><span>Unknown tags</span>'+(any?'<button class="db-btn sm primary" id="applyAllSuggestions">Fix all</button>':'')+'</div>'+rows+'</div>';
    }
    if(a.duplicates.length){
      html+='<div class="db-issue-group"><div class="db-issue-title"><span>Duplicates</span><button class="db-btn sm" data-remove-dups>Remove</button></div>'+a.duplicates.map(function(t){var name=t.item?t.item.tag:t.key;return '<div class="db-issue dup"><code>'+esc(t.raw)+'</code><span class="db-hint">repeats '+esc(name)+'</span></div>';}).join('')+'</div>';
    }
    if(a.rare.length){
      html+='<div class="db-issue-group"><div class="db-issue-title"><span>Rare tags (under '+C.RARE_POSTS+' posts)</span></div><div class="db-chips">'+a.rare.map(function(t){return '<span class="db-chip rare '+C.categoryClass(t.item.cat)+'" title="'+esc(tagTitle(t.item))+'">'+esc(t.item.tag)+' <small>'+fmtNum(t.item.freq)+'</small></span>';}).join('')+'</div><p class="db-hint" style="margin-top:6px">Models often know rare tags poorly. Consider a more common tag.</p></div>';
    }
    if(!html)html='<span class="db-hint">'+(a.tags?'No issues found.':'Paste or type a prompt to check it.')+'</span>';
  }
  $('checkerIssues').innerHTML=html;
  var known=a.known.concat(a.other);
  $('knownTags').innerHTML=known.length?a.known.map(function(t){return '<span class="db-chip '+C.categoryClass(t.item.cat)+(t.duplicate?' rare':'')+'" title="'+esc(tagTitle(t.item))+'">'+esc(t.item.tag)+(t.weight!=null?'<span class="db-chip-w">'+C.formatWeight(t.weight)+'</span>':'')+'</span>';}).join('')+a.other.map(function(t){return '<span class="db-chip cat-other" title="'+(t.kind==='keyword'?'Prompt keyword':'LoRA, embedding or other syntax')+'">'+esc(t.raw)+'</span>';}).join(''):'<span class="db-hint">None</span>';
  ['normalizePrompt','copyChecker','checkerToBuilder','clearChecker'].forEach(function(id){$(id).disabled=!text.trim();});
  $('fixAll').disabled=!unknownKeys.some(function(k){return suggestionsFor(k).length;});
  $('removeUnknown').disabled=!unknownKeys.length;
  $('removeDuplicates').disabled=!a.duplicates.length;
}
function setCheckerText(v){$('checkerText').value=v;saveStore(KEYS.checker,v);analyzeChecker();}
function fixAll(){
  if(!lastAnalysis)return;var map={},n=0;
  lastAnalysis.unknown.forEach(function(t){if(map[t.key])return;var h=suggestionsFor(t.key);if(h.length){map[t.key]=h[0];n++;}});
  if(!n){toast('No suggestions to apply',true);return;}
  setCheckerText(C.replaceTokens($('checkerText').value,DB,map,prefs));toast('Replaced '+n+' unknown tag'+(n===1?'':'s'));
}
function removeWhere(pred,label){
  var r=C.removeTokens($('checkerText').value,DB,pred);setCheckerText(r.text);
  toast(r.removed?('Removed '+r.removed+' '+label+(r.kept?' · '+r.kept+' kept inside weight groups':'')):(r.kept?r.kept+' '+label+' are inside weight groups; edit them by hand':'Nothing to remove'),!r.removed&&!!r.kept);
}

/* ---------- Random ---------- */
function savePools(){saveStore(KEYS.pools,pools);}
function weightControls(p,i){
  var s=p.weight||'none';
  var select='<select class="db-select pool-weight-select" data-pool-weight="'+i+'" aria-label="Weight mode"><option value="none"'+(s==='none'?' selected':'')+'>—</option><option value="fixed"'+(s==='fixed'?' selected':'')+'>Fixed</option><option value="random"'+(s==='random'?' selected':'')+'>Random</option></select>';
  var args='';
  if(s==='fixed')args='<span class="pool-weight-args"><input class="db-num pool-weight-num" type="number" min="0.1" max="3" step="0.05" value="'+Number(p.wFixed||1.2)+'" data-pool-fixed="'+i+'" aria-label="Weight"></span>';
  else if(s==='random')args='<span class="pool-weight-args"><input class="db-num pool-weight-num" type="number" min="0.1" max="3" step="0.05" value="'+Number(p.wMin||0.8)+'" data-pool-min="'+i+'" aria-label="Minimum weight"><span>–</span><input class="db-num pool-weight-num" type="number" min="0.1" max="3" step="0.05" value="'+Number(p.wMax||1.5)+'" data-pool-max="'+i+'" aria-label="Maximum weight"></span>';
  return select+args;
}
function poolHint(p){
  if(!DB.loaded)return '';
  var unknown=p.tags.filter(function(t){return !C.lookup(DB,t);});
  return unknown.length?'<div class="db-pool-hint" title="'+esc(unknown.join(', '))+'">'+unknown.length+' not in the tag database: '+esc(unknown.slice(0,3).join(', '))+(unknown.length>3?'…':'')+'</div>':'';
}
function renderPools(){
  $('poolRows').innerHTML=pools.map(function(p,i){
    return '<tr><td><input class="db-input db-pool-name" type="text" value="'+esc(p.name)+'" data-pool-name="'+i+'" aria-label="Pool name"></td><td><input class="db-num" style="width:52px" type="number" min="1" max="20" value="'+p.count+'" data-pool-count="'+i+'" aria-label="Tags to pick"></td><td class="pool-weight">'+weightControls(p,i)+'</td><td class="center"><input type="checkbox" data-pool-lock="'+i+'" '+(p.locked?'checked':'')+' aria-label="Lock pick"></td><td class="center"><input type="checkbox" data-pool-on="'+i+'" '+(p.enabled?'checked':'')+' aria-label="Pool enabled"></td><td><textarea data-pool-tags="'+i+'" spellcheck="false" aria-label="Pool tags">'+esc(p.tags.join(', '))+'</textarea>'+poolHint(p)+'</td><td><button class="db-btn sm ghost danger" data-pool-remove="'+i+'" title="Delete pool" aria-label="Delete pool">×</button></td></tr>';
  }).join('')||'<tr><td colspan="7"><div class="db-empty">No pools. Add one or reset to the defaults.</div></td></tr>';
  renderHistory();
}
function generateRandom(){
  var result=[];
  pools.forEach(function(p){
    if(!p.enabled||!p.tags.length)return;
    var tags=(p.locked&&p.chosen)?p.chosen:C.chooseRandom(p.tags,p.count);
    if(p.locked)p.chosen=tags.slice();
    result=result.concat(tags.map(function(t){return C.randomTagText(t,p,prefs);}));
  });
  lastRandom=result.join(', ');
  $('randomOutput').textContent=lastRandom||'No enabled pools with tags.';
  if(lastRandom){historyItems.unshift({time:new Date().toLocaleString(),prompt:lastRandom});historyItems=historyItems.slice(0,50);saveStore(KEYS.history,historyItems);renderHistory();}
  savePools();
}
function renderHistory(){
  $('historyList').innerHTML=historyItems.length?historyItems.map(function(h,i){return '<div class="db-mini-item"><span class="when">'+esc(h.time)+'</span><span class="mono grow" title="'+esc(h.prompt)+'">'+esc(h.prompt)+'</span><button class="db-btn sm" data-history-builder="'+i+'">→ Builder</button><button class="db-btn sm" data-history-copy="'+i+'">Copy</button></div>';}).join(''):'<div class="db-empty" style="padding:16px">No history yet.</div>';
}
function promptToBuilder(text,label){
  var r=C.entriesFromPrompt(text,DB);if(!r.entries.length){toast('No tags to send',true);return;}
  var had=builder.length;addManyToBuilder(r.entries,true);switchTab('builder');
  toast((label||'Sent')+' '+builder.length+' tags to Builder'+(r.skipped?' · '+r.skipped+' LoRA/other items skipped':'')+(had?' · Undo restores the previous prompt':''));
}

/* ---------- Auto-Tag ---------- */
function loadTaggerStatus(){
  return getStatus().then(function(d){
    var ready=!!d.auto_tag_ready;
    if(tagger.session)return d;
    $('taggerConfig').textContent=ready?((d.model_source==='override'?'Settings override: ':'resources/danbooru: ')+d.model_name+' + '+d.tags_name+'. Loads on first use.'):'Add model_fp16.onnx and tags.json to resources/danbooru/ or set overrides in Settings → Danbooru.';
    $('loadModel').disabled=!ready;updatePredictButton();return d;
  }).catch(function(){$('taggerConfig').textContent='Could not read the Auto-Tag configuration.';});
}
function updatePredictButton(){$('predict').disabled=!tagger.image||!(tagger.session||(statusInfo&&statusInfo.auto_tag_ready))||!!tagger.loading;}
function loadOrt(){
  return new Promise(function(resolve,reject){
    if(window.ort){resolve(window.ort);return;}
    function tryLoad(url,fallback){var s=document.createElement('script');s.src=url;s.onload=function(){resolve(window.ort);};s.onerror=function(){if(fallback)tryLoad(fallback,null);else reject(new Error('Could not load ONNX Runtime. Place ort.min.js in resources/danbooru/ or ensure internet access.'));};document.head.appendChild(s);}
    tryLoad('/onnx/ort.min.js','https://cdn.jsdelivr.net/npm/onnxruntime-web@1.21.0/dist/ort.min.js');
  });
}
function loadModel(){
  if(tagger.session)return Promise.resolve(tagger.session);
  if(tagger.loading)return tagger.loading;
  $('loadModel').disabled=true;$('taggerConfig').textContent='Loading ONNX Runtime and model…';
  tagger.loading=(async function(){
    try{
      await loadOrt();
      tagger.labels=await fetch('/danbooru/assets/tags').then(function(r){if(!r.ok)throw new Error('tags.json is not available');return r.json();});
      if(!Array.isArray(tagger.labels))throw new Error('tags.json must contain a list of labels');
      var session=await ort.InferenceSession.create('/danbooru/assets/model',{executionProviders:['wasm']});
      tagger.inputType='float32';
      try{var zero=new ort.Tensor('float32',new Float32Array(3*224*224),[1,3,224,224]);await session.run({[session.inputNames[0]]:zero});}
      catch(probe){if(/float16|expected.*float16/i.test(String(probe.message||probe)))tagger.inputType='float16';else throw probe;}
      tagger.session=session;
      $('taggerConfig').textContent='Model ready · '+fmtNum(tagger.labels.length)+' output tags · '+tagger.inputType;
      $('loadModel').textContent='Model loaded';
      toast('Auto-Tag model loaded');return session;
    }catch(e){$('taggerConfig').textContent=e.message;toast(e.message,true);$('loadModel').disabled=false;throw e;}
    finally{tagger.loading=null;updatePredictButton();}
  })();
  updatePredictButton();
  return tagger.loading;
}
function floatToHalf(val){var f=new Float32Array([val]),bits=new Uint32Array(f.buffer)[0],sign=(bits>>16)&0x8000,exp=((bits>>23)&255)-127+15,mant=bits&0x7fffff;if(exp<=0)return sign;if(exp>=31)return sign|0x7c00;return sign|(exp<<10)|(mant>>13);}
function imageTensor(img){
  var c=document.createElement('canvas');c.width=224;c.height=224;
  var x=c.getContext('2d'),sc=Math.min(224/img.naturalWidth,224/img.naturalHeight),w=Math.round(img.naturalWidth*sc),h=Math.round(img.naturalHeight*sc);
  x.fillStyle='#000';x.fillRect(0,0,224,224);x.drawImage(img,Math.round((224-w)/2),Math.round((224-h)/2),w,h);
  var p=x.getImageData(0,0,224,224).data,total=3*224*224,i,plane=224*224;
  if(tagger.inputType==='float16'){var half=new Uint16Array(total);for(i=0;i<plane;i++){half[i]=floatToHalf(p[i*4]/255);half[plane+i]=floatToHalf(p[i*4+1]/255);half[2*plane+i]=floatToHalf(p[i*4+2]/255);}return new ort.Tensor('float16',half,[1,3,224,224]);}
  var out=new Float32Array(total);for(i=0;i<plane;i++){out[i]=p[i*4]/255;out[plane+i]=p[i*4+1]/255;out[2*plane+i]=p[i*4+2]/255;}
  return new ort.Tensor('float32',out,[1,3,224,224]);
}
async function predict(){
  if(!tagger.image)return;
  try{
    $('predict').disabled=true;$('predict').textContent='Analyzing…';
    var session=await loadModel();
    var outputs=await session.run({[session.inputNames[0]]:imageTensor(tagger.image)}),data=outputs[session.outputNames[0]].data;
    var scores=[];for(var i=0;i<data.length;i++){if(data[i]>=0.01&&tagger.labels[i]!=null)scores.push({tag:String(tagger.labels[i]),score:Number(data[i])});}
    scores.sort(function(a,b){return b.score-a.score;});
    tagger.scores=scores;tagger.excluded=new Set();renderPredictions();
  }catch(e){toast('Auto-Tag failed: '+e.message,true);}
  finally{$('predict').textContent='Analyze image';updatePredictButton();}
}
function threshold(){return Number($('threshold').value)/100;}
function visiblePredictions(){var t=threshold();return tagger.scores.filter(function(p){return p.score>=t&&!C.ratingLabel(p.tag);});}
function includedPredictions(){return visiblePredictions().filter(function(p){return !tagger.excluded.has(p.tag);});}
function renderPredictions(){
  var vis=visiblePredictions(),inc=includedPredictions();
  $('predictionCount').textContent=vis.length===inc.length?vis.length:inc.length+' of '+vis.length;
  var ratings=tagger.scores.filter(function(p){return C.ratingLabel(p.tag);}),ri=$('ratingInfo');
  ri.hidden=!ratings.length;
  ri.innerHTML=ratings.length?'Rating: <b>'+esc(C.ratingLabel(ratings[0].tag))+'</b> <small>'+ratings[0].score.toFixed(2)+'</small>'+ratings.slice(1,4).map(function(r){return ' · '+esc(C.ratingLabel(r.tag))+' <small>'+r.score.toFixed(2)+'</small>';}).join(''):'';
  $('predictionTags').innerHTML=vis.length?vis.map(function(p){var it=C.lookup(DB,p.tag);return '<button type="button" class="db-chip '+C.categoryClass(it?it.cat:0)+(tagger.excluded.has(p.tag)?' off':'')+'" data-pred="'+esc(p.tag)+'" aria-pressed="'+(tagger.excluded.has(p.tag)?'false':'true')+'" title="'+esc(tagTitle(it))+'">'+esc(p.tag)+' <small>'+p.score.toFixed(2)+'</small></button>';}).join(''):'<span class="db-hint">'+(tagger.scores.length?'No tags above the threshold.':(tagger.image?'Analyze the image to see tags.':'Choose an image and analyze it. The model loads on first use.'))+'</span>';
  ['predCopy','predToBuilder','predToChecker'].forEach(function(id){$(id).disabled=!inc.length;});
}
function setTagImage(file){
  if(!file||!/^image\//.test(file.type||'')){if(file)toast('Choose an image file',true);return;}
  var url=URL.createObjectURL(file),img=new Image();
  img.onload=function(){
    if(tagger.url)URL.revokeObjectURL(tagger.url);
    tagger.url=url;tagger.image=img;tagger.scores=[];tagger.excluded=new Set();
    $('dropzone').innerHTML='<img src="'+url+'" alt="Selected image">';
    $('imageInfo').textContent=(file.name||'Pasted image')+' · '+img.naturalWidth+' × '+img.naturalHeight;
    renderPredictions();updatePredictButton();
    if(tagger.session)predict();
  };
  img.onerror=function(){URL.revokeObjectURL(url);toast('Could not read this image',true);};
  img.src=url;
}

/* ---------- Guide ---------- */
function inlineMarkdown(s){return esc(s).replace(/`([^`]+)`/g,'<code>$1</code>').replace(/\*\*([^*]+)\*\*/g,'<strong>$1</strong>').replace(/\*([^*]+)\*/g,'<em>$1</em>');}
function renderMarkdown(md){
  var lines=String(md||'').replace(/\r/g,'').split('\n'),html=[],para=[],list=null,quote=[],code=[],table=[],inCode=false;
  function flushPara(){if(para.length){html.push('<p>'+inlineMarkdown(para.join(' '))+'</p>');para=[];}}
  function flushList(){if(list){html.push('<'+list.type+'>'+list.items.map(function(x){return '<li>'+inlineMarkdown(x)+'</li>';}).join('')+'</'+list.type+'>');list=null;}}
  function flushQuote(){if(quote.length){html.push('<blockquote>'+quote.map(inlineMarkdown).join('<br>')+'</blockquote>');quote=[];}}
  function flushTable(){if(table.length){var rows=table.filter(function(r){return !/^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$/.test(r);}).map(function(r){return r.trim().replace(/^\||\|$/g,'').split('|').map(function(c){return c.trim();});});if(rows.length){var head=rows.shift();html.push('<table><thead><tr>'+head.map(function(c){return '<th>'+inlineMarkdown(c)+'</th>';}).join('')+'</tr></thead><tbody>'+rows.map(function(row){return '<tr>'+row.map(function(c){return '<td>'+inlineMarkdown(c)+'</td>';}).join('')+'</tr>';}).join('')+'</tbody></table>');}table=[];}}
  lines.forEach(function(line){
    if(/^```/.test(line)){if(inCode){html.push('<pre><code>'+esc(code.join('\n'))+'</code></pre>');code=[];inCode=false;}else{flushPara();flushList();flushQuote();flushTable();inCode=true;}return;}
    if(inCode){code.push(line);return;}
    if(/^\s*\|.+\|\s*$/.test(line)){flushPara();flushList();flushQuote();table.push(line);return;}else flushTable();
    if(!line.trim()){flushPara();flushList();flushQuote();return;}
    var h=line.match(/^(#{1,4})\s+(.+)$/);if(h){flushPara();flushList();flushQuote();html.push('<h'+h[1].length+'>'+inlineMarkdown(h[2])+'</h'+h[1].length+'>');return;}
    if(/^\s*---+\s*$/.test(line)){flushPara();flushList();flushQuote();html.push('<hr>');return;}
    var q=line.match(/^>\s?(.*)$/);if(q){flushPara();flushList();quote.push(q[1]);return;}
    var ul=line.match(/^\s*[-*]\s+(.+)$/);if(ul){flushPara();flushQuote();if(!list||list.type!=='ul'){flushList();list={type:'ul',items:[]};}list.items.push(ul[1]);return;}
    var ol=line.match(/^\s*\d+\.\s+(.+)$/);if(ol){flushPara();flushQuote();if(!list||list.type!=='ol'){flushList();list={type:'ol',items:[]};}list.items.push(ol[1]);return;}
    flushList();flushQuote();para.push(line.trim());
  });
  if(inCode)html.push('<pre><code>'+esc(code.join('\n'))+'</code></pre>');
  flushTable();flushPara();flushList();flushQuote();
  return html.join('');
}
function renderGuides(d){
  var list=(d&&Array.isArray(d.guides))?d.guides:[];
  $('guideList').innerHTML=list.length?list.map(function(g){return '<a class="db-guide-link'+(g.ready?'':' missing')+'" href="/danbooru/guides/'+encodeURIComponent(g.id)+'" target="_blank" rel="noopener">'+esc(g.title)+'<span>'+(g.ready?'PDF ↗':'missing')+'</span></a>';}).join('')+'<p class="db-hint">Original Cyberdelia reference guides from resources/guides/.</p>':'<span class="db-hint">No prompting guides found in resources/guides/.</span>';
}
function loadGuide(){
  if(guideLoaded)return;guideLoaded=true;
  getStatus().then(renderGuides).catch(function(){renderGuides(null);});
  fetch('/api/danbooru/what-is-danbooru').then(function(r){return r.json().then(function(d){if(!r.ok||d.error)throw new Error(d.error||'Could not load the Danbooru guide');return d;});}).then(function(d){$('guideDoc').innerHTML=renderMarkdown(d.markdown||'');}).catch(function(e){$('guideDoc').innerHTML='<div class="db-empty">'+esc(e.message)+'</div>';});
}

/* ---------- Output format ---------- */
function renderFormat(){
  $('fmtUnderscore').setAttribute('aria-pressed',prefs.spaces?'false':'true');
  $('fmtSpace').setAttribute('aria-pressed',prefs.spaces?'true':'false');
  $('fmtEscape').setAttribute('aria-pressed',prefs.escape?'true':'false');
}
function setFormat(patch){Object.assign(prefs,patch);savePrefs();renderFormat();renderBuilder();renderPredictions();}

/* ---------- Autocomplete (Builder and Checker) ---------- */
function attachAutocomplete(inputId,listId,onPick){
  var input=$(inputId),list=$(listId),items=[],focusIdx=-1,debounceId=null;
  function close(){list.classList.remove('open');list.innerHTML='';items=[];focusIdx=-1;input.removeAttribute('aria-activedescendant');}
  function render(){
    if(!items.length){close();return;}
    list.innerHTML=items.map(function(r,i){var it=r.item;return '<div class="db-auto-item'+(i===focusIdx?' focus':'')+'" role="option" id="'+listId+'-'+i+'" data-idx="'+i+'"><span class="name '+C.categoryClass(it.cat)+'">'+esc(it.tag)+(r.via?'<span class="db-via">← '+esc(r.via)+'</span>':'')+'</span><span class="meta">'+esc(C.categoryName(it.cat))+' · '+fmtNum(it.freq)+'</span></div>';}).join('');
    list.classList.add('open');
    if(focusIdx>=0){var el=list.children[focusIdx];if(el&&el.scrollIntoView)el.scrollIntoView({block:'nearest'});input.setAttribute('aria-activedescendant',listId+'-'+focusIdx);}
  }
  function refresh(){var q=input.value.trim();if(!q||!DB.loaded){close();return;}items=C.search(DB,q,{limit:12}).results;focusIdx=items.length?0:-1;render();}
  function pick(tag){onPick(tag);input.value='';close();}
  input.addEventListener('input',function(){clearTimeout(debounceId);debounceId=setTimeout(refresh,80);});
  input.addEventListener('focus',refresh);
  input.addEventListener('blur',function(){setTimeout(close,150);});
  input.addEventListener('keydown',function(e){
    if(!list.classList.contains('open')){if(e.key==='Enter'&&input.value.trim()){e.preventDefault();pick(input.value.trim());}return;}
    if(e.key==='ArrowDown'){e.preventDefault();focusIdx=Math.min(items.length-1,focusIdx+1);render();}
    else if(e.key==='ArrowUp'){e.preventDefault();focusIdx=Math.max(0,focusIdx-1);render();}
    else if(e.key==='Enter'){e.preventDefault();if(focusIdx>=0)pick(items[focusIdx].item.tag);else if(input.value.trim())pick(input.value.trim());}
    else if(e.key==='Escape'){close();}
  });
  list.addEventListener('mousedown',function(e){var row=e.target.closest('.db-auto-item');if(!row)return;e.preventDefault();var r=items[Number(row.dataset.idx)];if(r)pick(r.item.tag);});
}
attachAutocomplete('builderAuto','builderAutoList',function(tag){addToBuilder(tag,null);});
attachAutocomplete('checkerAuto','checkerAutoList',function(tag){
  var v=$('checkerText').value.replace(/\s+$/,''),it=C.lookup(DB,tag),text=C.formatTagText(it?it.tag:C.keyOf(tag),prefs);
  setCheckerText(v+(!v?'':(/,$/.test(v)?' ':', '))+text+',');
});

/* ---------- Events: header ---------- */
Array.prototype.forEach.call(document.querySelectorAll('.db-tab'),function(b){b.addEventListener('click',function(){switchTab(b.dataset.tab);});});
document.querySelector('.db-tabs').addEventListener('keydown',function(e){
  if(e.key!=='ArrowLeft'&&e.key!=='ArrowRight'&&e.key!=='Home'&&e.key!=='End')return;
  e.preventDefault();
  var i=TABS.indexOf(activeTab),n=TABS.length;
  i=e.key==='Home'?0:e.key==='End'?n-1:(i+(e.key==='ArrowLeft'?-1:1)+n)%n;
  switchTab(TABS[i]);$('tab-'+TABS[i]).focus();
});
$('reloadCsv').onclick=function(){loadConfiguredCsv();};
$('openCsv').onclick=function(){$('csvFile').click();};
$('csvFile').onchange=function(){
  var file=this.files[0];this.value='';if(!file)return;
  var fr=new FileReader();
  fr.onload=function(){try{var db=C.parseCsv(fr.result,file.name);clearAlert();applyDb(db,{state:'ready',name:file.name,source:'temporary',temporary:true});toast('Temporary CSV loaded for this page. Settings → Danbooru sets the default database.');}catch(e){toast(e.message,true);}};
  fr.readAsText(file);
};
$('clearTempCsv').onclick=function(){loadConfiguredCsv().then(function(){toast('Temporary CSV discarded');});};
$('fmtUnderscore').onclick=function(){setFormat({spaces:false});};
$('fmtSpace').onclick=function(){setFormat({spaces:true});};
$('fmtEscape').onclick=function(){setFormat({escape:!prefs.escape});};
$('exportSettings').onclick=function(){
  var dump={version:1,exported_at:new Date().toISOString(),pools:pools,favorites:favorites,history:historyItems,prefs:prefs};
  var blob=new Blob([JSON.stringify(dump,null,2)],{type:'application/json'}),a=document.createElement('a');
  a.href=URL.createObjectURL(blob);a.download='danbooru-settings.json';document.body.appendChild(a);a.click();document.body.removeChild(a);
  setTimeout(function(){URL.revokeObjectURL(a.href);},2000);toast('Settings exported');
};
$('importSettings').onclick=function(){$('importSettingsFile').click();};
$('importSettingsFile').onchange=function(){
  var file=this.files[0];this.value='';if(!file)return;
  var fr=new FileReader();
  fr.onload=function(){
    try{
      var data=JSON.parse(fr.result);if(!isObj(data))throw new Error('File is not a valid settings export');
      var imported=[];
      var p=sanitizePools(data.pools);if(p){pools=p;savePools();imported.push('pools');}
      if(Array.isArray(data.favorites)){favorites=sanitizeList(data.favorites,['name','prompt']);saveStore(KEYS.favorites,favorites);imported.push('favorites');}
      if(Array.isArray(data.history)){historyItems=sanitizeList(data.history,['time','prompt']).slice(0,50);saveStore(KEYS.history,historyItems);imported.push('history');}
      if(isObj(data.prefs)){prefs=sanitizePrefs(data.prefs);savePrefs();renderFormat();imported.push('output format');}
      if(!imported.length){toast('Nothing to import: the file has no pools, favorites or history',true);return;}
      renderPools();renderBuilder();renderPredictions();toast('Imported: '+imported.join(', '));
    }catch(e){toast('Import failed: '+e.message,true);}
  };
  fr.readAsText(file);
};

/* ---------- Events: Lookup ---------- */
var lookupLater=debounce(runLookup,120);
$('lookupQuery').addEventListener('input',lookupLater);
$('lookupQuery').addEventListener('keydown',function(e){if(e.key==='Enter'){e.preventDefault();runLookup();var r=tables.lookup.results[0];if(r){toggleSelect(r.item.tag);}}});
$('lookupExact').onchange=runLookup;$('lookupSort').onchange=runLookup;$('resultLimit').onchange=runLookup;
$('lookupMoreBtn').onclick=function(){showMore('lookup');};
$('lookupRows').addEventListener('click',function(e){
  var tr=e.target.closest('tr[data-tag]');if(!tr||e.target.closest('a'))return;
  if(e.target.closest('[data-add]')){if(addToBuilder(tr.dataset.tag,null))toast('Added '+tr.dataset.tag+' to Builder');return;}
  toggleSelect(tr.dataset.tag);
});
$('lookupRows').addEventListener('dblclick',function(e){var tr=e.target.closest('tr[data-tag]');if(!tr||e.target.closest('a,button'))return;addToBuilder(tr.dataset.tag,null);switchTab('builder');});
$('selectionChips').addEventListener('click',function(e){var b=e.target.closest('[data-unselect]');if(b){selection.delete(b.dataset.unselect);renderSelection();}});
$('lookupToBuilder').onclick=function(){var items=Array.from(selection.values());var n=addManyToBuilder(items.map(function(it){return {tag:it.tag,weight:null};}),false);selection.clear();renderSelection();switchTab('builder');toast(n?'Added '+n+' tag'+(n===1?'':'s'):'All selected tags are already in the prompt');};
$('copySelection').onclick=function(){copyText(C.formatEntries(Array.from(selection.values()).map(function(it){return {tag:it.tag,weight:null};}),prefs));};
$('clearSelection').onclick=function(){selection.clear();renderSelection();};

/* ---------- Events: Builder ---------- */
$('builderSearch').addEventListener('input',debounce(runBuilderSearch,120));
$('builderSearch').addEventListener('keydown',function(e){if(e.key==='Enter'){e.preventDefault();runBuilderSearch();var r=tables.builder.results[0];if(r&&addToBuilder(r.item.tag,null)){this.select();}}});
$('builderMoreBtn').onclick=function(){showMore('builder');};
$('builderRows').addEventListener('click',function(e){var tr=e.target.closest('tr[data-tag]');if(tr)addToBuilder(tr.dataset.tag,null);});
$('builderChips').addEventListener('click',function(e){
  var rm=e.target.closest('[data-remove]');if(rm){removeEntry(Number(rm.dataset.remove));return;}
  var chip=e.target.closest('.db-chip[data-i]');if(!chip)return;
  var i=Number(chip.dataset.i);chipSel=chipSel===i?-1:i;renderBuilder();
  if(chipSel>=0){var el=$('builderChips').querySelector('[data-i="'+chipSel+'"]');if(el)el.focus();}
});
$('builderChips').addEventListener('keydown',function(e){
  var chip=e.target.closest('.db-chip[data-i]');if(!chip)return;
  var i=Number(chip.dataset.i),e2=builder[i];if(!e2)return;
  var refocus=function(j){var el=$('builderChips').querySelector('[data-i="'+j+'"]');if(el)el.focus();};
  if(e.key==='Enter'||e.key===' '){e.preventDefault();chipSel=chipSel===i?-1:i;renderBuilder();refocus(i);}
  else if(e.key==='Delete'||e.key==='Backspace'){e.preventDefault();removeEntry(i);refocus(Math.min(i,builder.length-1));}
  else if(e.key==='+'||e.key==='='){e.preventDefault();chipSel=i;setWeight(i,(e2.weight==null?1:e2.weight)+0.05);refocus(i);}
  else if(e.key==='-'||e.key==='_'){e.preventDefault();chipSel=i;setWeight(i,(e2.weight==null?1:e2.weight)-0.05);refocus(i);}
  else if(e.altKey&&(e.key==='ArrowLeft'||e.key==='ArrowRight')){e.preventDefault();var j=i+(e.key==='ArrowLeft'?-1:1);moveEntry(i,j);refocus(Math.max(0,Math.min(builder.length-1,j)));}
});
$('builderChips').addEventListener('dragstart',function(e){var chip=e.target.closest('.db-chip[data-i]');if(!chip)return;dragFrom=Number(chip.dataset.i);chip.classList.add('dragging');try{e.dataTransfer.effectAllowed='move';e.dataTransfer.setData('text/plain',builder[dragFrom].tag);}catch(x){}});
$('builderChips').addEventListener('dragover',function(e){if(dragFrom<0)return;e.preventDefault();var chip=e.target.closest('.db-chip[data-i]');Array.prototype.forEach.call(this.querySelectorAll('.drop'),function(c){if(c!==chip)c.classList.remove('drop');});if(chip)chip.classList.add('drop');});
$('builderChips').addEventListener('drop',function(e){if(dragFrom<0)return;e.preventDefault();var chip=e.target.closest('.db-chip[data-i]'),to=chip?Number(chip.dataset.i):builder.length-1;var from=dragFrom;dragFrom=-1;moveEntry(from,to);});
$('builderChips').addEventListener('dragend',function(){dragFrom=-1;Array.prototype.forEach.call(this.querySelectorAll('.drop,.dragging'),function(c){c.classList.remove('drop');c.classList.remove('dragging');});});
$('chipTools').addEventListener('click',function(e){
  var w=e.target.closest('[data-w]'),mv=e.target.closest('[data-move]'),rm=e.target.closest('[data-remove-sel]'),cur=builder[chipSel];if(!cur)return;
  if(w){setWeight(chipSel,w.dataset.w==='reset'?1:(cur.weight==null?1:cur.weight)+Number(w.dataset.w));}
  if(mv)moveEntry(chipSel,chipSel+Number(mv.dataset.move));
  if(rm)removeEntry(chipSel);
});
$('chipTools').addEventListener('change',function(e){if(e.target.id==='chipWeight')setWeight(chipSel,Number(e.target.value));});
$('copyBuilder').onclick=function(){copyText(builderOutput());};
$('sortBuilder').onclick=function(){if(!builder.length)return;pushUndo();builder=C.sortEntries(builder,DB);chipSel=-1;saveBuilder();renderBuilder();};
$('undoBuilder').onclick=function(){if(builderUndo.length){builder=builderUndo.pop();chipSel=-1;saveBuilder();renderBuilder();}else toast('Nothing to undo');};
$('clearBuilder').onclick=function(){if(builder.length){pushUndo();builder=[];chipSel=-1;saveBuilder();renderBuilder();toast('Prompt cleared · Undo restores it');}};
$('builderToChecker').onclick=function(){if(!builder.length){toast('The prompt is empty',true);return;}setCheckerText(builderOutput());switchTab('checker');};
$('builderSort').onchange=function(){prefs.autoSort=this.checked;savePrefs();if(this.checked&&builder.length){pushUndo();builder=C.sortEntries(builder,DB);saveBuilder();}renderBuilder();};
$('saveFavorite').onclick=function(){
  var n=$('favoriteName').value.trim();if(!n||!builder.length){toast('Add a name and some tags first',true);return;}
  var prompt=C.formatEntries(builder,{spaces:false,escape:false}),i=favorites.findIndex(function(f){return f.name===n;});
  if(i>=0){favorites[i].prompt=prompt;toast('Favorite "'+n+'" updated');}else{favorites.push({name:n,prompt:prompt});toast('Favorite saved');}
  saveStore(KEYS.favorites,favorites);$('favoriteName').value='';renderFavorites();
};
$('favoriteName').addEventListener('keydown',function(e){if(e.key==='Enter'){e.preventDefault();$('saveFavorite').click();}});
$('clearFavorites').onclick=function(){if(favorites.length&&confirm('Delete all favorites?')){favorites=[];saveStore(KEYS.favorites,favorites);renderFavorites();}};
$('favoriteList').addEventListener('click',function(e){
  var l=e.target.closest('[data-fav-load]'),c=e.target.closest('[data-fav-copy]'),r=e.target.closest('[data-fav-remove]');
  if(l){addManyToBuilder(C.entriesFromPrompt(favorites[Number(l.dataset.favLoad)].prompt,DB).entries,true);toast('Favorite loaded · Undo restores the previous prompt');}
  if(c){copyText(C.formatEntries(C.entriesFromPrompt(favorites[Number(c.dataset.favCopy)].prompt,DB).entries,prefs));}
  if(r){var f=favorites[Number(r.dataset.favRemove)];if(f&&confirm('Delete favorite "'+f.name+'"?')){favorites.splice(Number(r.dataset.favRemove),1);saveStore(KEYS.favorites,favorites);renderFavorites();}}
});

/* ---------- Events: Checker ---------- */
var saveChecker=debounce(function(){saveStore(KEYS.checker,$('checkerText').value);},400);
$('checkerText').addEventListener('input',debounce(analyzeChecker,200));
$('checkerText').addEventListener('input',saveChecker);
$('normalizePrompt').onclick=function(){setCheckerText(C.normalizePrompt($('checkerText').value,DB,prefs));toast('Normalized');};
$('fixAll').onclick=fixAll;
$('removeUnknown').onclick=function(){removeWhere(function(t){return t.kind==='tag'&&!t.item;},'unknown tags');};
$('removeDuplicates').onclick=function(){removeWhere(function(t){return !!t.duplicate;},'duplicates');};
$('copyChecker').onclick=function(){copyText($('checkerText').value);};
$('checkerToBuilder').onclick=function(){promptToBuilder($('checkerText').value,'Sent');};
$('clearChecker').onclick=function(){if($('checkerText').value&&confirm('Clear the prompt?'))setCheckerText('');};
$('checkerIssues').addEventListener('click',function(e){
  if(e.target.closest('#applyAllSuggestions')){fixAll();return;}
  if(e.target.closest('[data-remove-dups]')){$('removeDuplicates').click();return;}
  var b=e.target.closest('[data-replace-old]');if(!b)return;
  var map={};map[b.dataset.replaceOld]=b.dataset.replaceNew;setCheckerText(C.replaceTokens($('checkerText').value,DB,map,prefs));
});

/* ---------- Events: Random ---------- */
$('generateRandom').onclick=generateRandom;
$('copyRandom').onclick=function(){copyText(lastRandom);};
$('randomToBuilder').onclick=function(){if(lastRandom)promptToBuilder(lastRandom,'Sent');else toast('Generate a prompt first',true);};
$('resetPools').onclick=function(){if(confirm('Replace all pools with the defaults?')){pools=clone(DEFAULT_POOLS);savePools();renderPools();}};
$('addPool').onclick=function(){pools.push(Object.assign(clone(POOL_TEMPLATE),{name:'Pool '+(pools.length+1)}));savePools();renderPools();var el=document.querySelector('[data-pool-name="'+(pools.length-1)+'"]');if(el){el.focus();el.select();}};
$('clearHistory').onclick=function(){if(historyItems.length&&confirm('Clear all history?')){historyItems=[];saveStore(KEYS.history,historyItems);renderHistory();}};
$('poolRows').addEventListener('change',function(e){
  var el=e.target,d=el.dataset,i,rerender=false;
  if(d.poolName!==undefined){i=Number(d.poolName);pools[i].name=el.value.trim().slice(0,60)||('Pool '+(i+1));}
  if(d.poolCount!==undefined){i=Number(d.poolCount);pools[i].count=Math.round(clampNum(el.value,1,20,1));el.value=pools[i].count;}
  if(d.poolWeight!==undefined){i=Number(d.poolWeight);pools[i].weight=el.value;rerender=true;}
  if(d.poolFixed!==undefined){i=Number(d.poolFixed);pools[i].wFixed=clampNum(el.value,0.1,3,1.2);}
  if(d.poolMin!==undefined){i=Number(d.poolMin);pools[i].wMin=clampNum(el.value,0.1,3,0.8);}
  if(d.poolMax!==undefined){i=Number(d.poolMax);pools[i].wMax=clampNum(el.value,0.1,3,1.5);}
  if(d.poolLock!==undefined){i=Number(d.poolLock);pools[i].locked=el.checked;if(!el.checked)pools[i].chosen=null;}
  if(d.poolOn!==undefined){i=Number(d.poolOn);pools[i].enabled=el.checked;}
  if(d.poolTags!==undefined){i=Number(d.poolTags);pools[i].tags=el.value.split(/[,\n]/).map(function(t){return t.trim();}).filter(Boolean);pools[i].chosen=null;rerender=true;}
  savePools();if(rerender)renderPools();
});
$('poolRows').addEventListener('click',function(e){var b=e.target.closest('[data-pool-remove]');if(!b)return;var i=Number(b.dataset.poolRemove),p=pools[i];if(p&&confirm('Delete pool "'+p.name+'"?')){pools.splice(i,1);savePools();renderPools();}});
$('historyList').addEventListener('click',function(e){
  var b=e.target.closest('[data-history-builder]'),c=e.target.closest('[data-history-copy]');
  if(b)promptToBuilder(historyItems[Number(b.dataset.historyBuilder)].prompt,'Sent');
  if(c)copyText(historyItems[Number(c.dataset.historyCopy)].prompt);
});

/* ---------- Events: Auto-Tag ---------- */
$('loadModel').onclick=function(){loadModel().catch(function(){});};
$('dropzone').onclick=function(){$('tagImage').click();};
$('dropzone').addEventListener('keydown',function(e){if(e.key==='Enter'||e.key===' '){e.preventDefault();$('tagImage').click();}});
$('dropzone').ondragover=function(e){e.preventDefault();this.classList.add('drag');};
$('dropzone').ondragleave=function(){this.classList.remove('drag');};
$('dropzone').ondrop=function(e){e.preventDefault();this.classList.remove('drag');setTagImage(e.dataTransfer.files[0]);};
$('tagImage').onchange=function(){setTagImage(this.files[0]);this.value='';};
$('predict').onclick=predict;
$('threshold').oninput=function(){$('thresholdLabel').textContent=threshold().toFixed(2);prefs.threshold=threshold();renderPredictions();};
$('threshold').onchange=savePrefs;
$('predictionTags').addEventListener('click',function(e){var b=e.target.closest('[data-pred]');if(!b)return;var t=b.dataset.pred;if(tagger.excluded.has(t))tagger.excluded.delete(t);else tagger.excluded.add(t);renderPredictions();});
$('predCopy').onclick=function(){copyText(C.formatEntries(includedPredictions().map(function(p){return {tag:p.tag,weight:null};}),prefs));};
$('predToBuilder').onclick=function(){var n=addManyToBuilder(includedPredictions().map(function(p){return {tag:p.tag,weight:null};}),false);switchTab('builder');toast(n?'Added '+n+' tag'+(n===1?'':'s'):'All tags are already in the prompt');};
$('predToChecker').onclick=function(){setCheckerText(C.formatEntries(includedPredictions().map(function(p){return {tag:p.tag,weight:null};}),prefs)+',');switchTab('checker');};
document.addEventListener('paste',function(e){
  if(activeTab!=='tagger')return;
  var items=(e.clipboardData&&e.clipboardData.items)||[];
  for(var i=0;i<items.length;i++){if(items[i].kind==='file'&&/^image\//.test(items[i].type)){e.preventDefault();setTagImage(items[i].getAsFile());return;}}
});

/* ---------- Global keys and start-up ---------- */
document.addEventListener('keydown',function(e){
  if(e.key!=='/'||e.ctrlKey||e.metaKey||e.altKey)return;
  var t=e.target,tag=(t&&t.tagName)||'';
  if(/^(INPUT|TEXTAREA|SELECT)$/.test(tag)||(t&&t.isContentEditable))return;
  e.preventDefault();focusPrimary();
});
window.addEventListener('hashchange',function(){var t=location.hash.slice(1);if(TABS.indexOf(t)>=0&&t!==activeTab)switchTab(t,{noHash:true});});
try{localStorage.removeItem('dbt_vanilla_csv');localStorage.removeItem('dbt_vanilla_csv_name');}catch(e){}
$('checkerText').value=String(loadStore(KEYS.checker,'')||'');
$('threshold').value=Math.round(prefs.threshold*100);$('thresholdLabel').textContent=prefs.threshold.toFixed(2);
renderFormat();renderDbStatus();renderSelection();refreshAll();
switchTab((location.hash||'').slice(1)||'lookup',{noHash:!location.hash});
loadConfiguredCsv();loadTaggerStatus();
})();
</script>
"""
