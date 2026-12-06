# CyberHub Danbooru

Find Danbooru tags, build prompts and optionally tag images locally.

- Version: `1.1.0`
- Channel: `stable`
- Publisher: `official`

## Installation

1. Open **Module Manager** in CyberHub.
2. Click **Check for updates**.
3. Find **Danbooru** and choose **Install** or **Update**.
4. Restart CyberHub when the installation finishes.

The ZIP attached to this repository's GitHub Release can also be imported manually through Settings.

## What it does

The page at `/danbooru` has six tabs. Everything except the optional wiki links runs in the browser against the local tag database.

- **Lookup**: search tags and aliases. Results rank exact tags, exact aliases, tag or word starts, alias starts and other matches, each by post count. A matching alias is shown next to the tag. Select rows to add or copy several tags; double-click or **+** adds one tag to Builder; ↗ opens the tag's wiki page on danbooru.donmai.us in a new tab.
- **Builder**: click search results or use autocomplete to add tags. Drag chips to reorder them. Select a chip to change its weight or move it, or use the keyboard (`+`, `−`, `Alt+←/→`, `Del`). **Sort** orders by subject count (`1girl`, `solo`), then character, copyright, artist, general and meta tags, each by post count. The prompt survives a reload. Favorites are saved by name; saving under an existing name updates it.
- **Checker**: analyses a prompt while you type. It counts known, unknown, duplicate (including aliases such as `1girls`) and rare tags (under 100 posts), and suggests replacements, including typo fixes. Weights such as `(tag:1.2)`, emphasis such as `((tag))`, escaped parentheses, LoRA and embedding syntax and `BREAK` are recognised and kept. **Normalize** rewrites tag spelling only; line breaks are kept.
- **Random**: builds prompts from editable pools. Pools can be added, renamed and deleted; tags not in the database are flagged.
- **Auto-Tag**: drop, choose or paste an image. The model loads on first use. The threshold slider filters the last result without analysing again, tags can be left out with a click, and the Danbooru rating is shown apart and never added to a prompt.
- **Guide**: the "What is Danbooru?" page, links to the Illustrious/NoobAI and Pony prompting guides (PDF) and a shortcut list.

The **Output** switch in the header applies to Builder, Random, Checker's Normalize and Auto-Tag: `tag_name` or `tag name`, and whether parentheses in tags are escaped (`\(` `\)`), which A1111, Forge and ComfyUI need because they read plain parentheses as weights. Emoticon tags such as `^_^` keep their underscores.

`/` focuses the search or prompt field of the current tab, and the address keeps the tab (for example `/danbooru#checker`).

## Configuration and data

- Tag database: `resources/danbooru/tags.csv`, or the **Tag database CSV override** in Settings → Danbooru. **Load CSV…** loads a CSV for the current page only.
- Auto-Tag: `resources/danbooru/model_fp16.onnx` and `tags.json`, or their Settings overrides. The browser ONNX Runtime is served by CyberHub from `resources/danbooru/` (`/onnx/`); if it is missing, the page falls back to the jsDelivr CDN when you load the model.
- Prompting guides: `resources/guides/*.pdf`, served at `/danbooru/guides/illustrious-noobai` and `/danbooru/guides/pony`.
- Browser storage (localStorage): `dbt_vanilla_pools`, `dbt_vanilla_favs`, `dbt_vanilla_hist`, and since 1.1.0 `dbt_vanilla_prefs` (output format, auto-sort, threshold), `dbt_vanilla_builder` (current prompt) and `dbt_vanilla_checker` (Checker text).
- **Export** writes `danbooru-settings.json` (`version: 1`) with pools, favorites, history and, since 1.1.0, `prefs`. **Import** reads exports from 1.0.x and 1.1.0 and skips malformed entries; 1.0.x ignores the added `prefs` key.

## Privacy

CyberHub runs locally. A module uses an external service only when its function requires it and the user starts that action. Danbooru contacts the internet only when you open a wiki link, or when Auto-Tag falls back to the ONNX Runtime CDN because the local runtime files are missing.

## Tests

```bash
node --test tests/danbooru.test.cjs
python3 -m unittest discover -s tests
```

The Node tests run the page's DOM-free `DanbooruCore` script (CSV parsing, search, prompt parsing and formatting). The Python tests stub CyberHub Core and check routes, status, overrides and the guide allowlist. Neither needs a tag database, model or network.

## License

See `LICENSE.md` and `THIRD-PARTY-NOTICES.md`.

## Version 1.1.0

- Redesigned page: database status and output format in the header, tab badges, a selection panel in Lookup, a live Checker with statistics and an issue list, editable pools, a larger Auto-Tag workspace and a Guide tab with the prompting PDFs.
- Fixed: Sort and Auto-sort placed character tags last; Lookup's Exact and sort options also changed Builder search and autocomplete; Normalize dropped weights, and escaped parentheses, emphasis, LoRA and `BREAK` were reported as unknown (`BREAK` was lowercased); the Auto-Tag threshold could not show more tags after analysis; the **All** result limit froze the page with large databases (results now load 500 at a time).
- Added: output format (underscores or spaces, escaped parentheses), chip weights and drag-and-drop order, duplicate and rare-tag checks, typo suggestions, alias hints, wiki links, prompt and Checker persistence, pasted images in Auto-Tag, the guide PDF route and tests.
- Changed: Builder output now escapes parentheses in tags by default (`artoria_pendragon_\(fate\)`); turn off `\( \)` in the header for the 1.0 output. Random follows the same output switch instead of its own "Keep underscores" box, so it writes underscores by default. A real tag now wins over an alias with the same name.

## Version 1.0.1

Notice/license packaging update only; model assets and behavior are unchanged.
