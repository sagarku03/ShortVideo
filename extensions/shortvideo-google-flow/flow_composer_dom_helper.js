// Page automation and request guard, migrated from the integrated Flow implementation.

        if (!window.__agFlow || window.__agFlow.v !== 37) {
          window.__agFlow = (function () {
            var IMAGE_RPC = 'ogiZ0b';
            var EDIT_RPC = 'jIps6';
            var UPSCALE_RPC = 'SPrCad';
            var EXTEND_RPC = 'fZytfe';
            var UPSCALE_VIDEO_RPC = 'p0UkFb';
            var GEN_RPCS = [IMAGE_RPC, 'YhhmEf', 'eb1hJf', 'nprQif', 'MZZa6b', EDIT_RPC, UPSCALE_RPC, EXTEND_RPC, UPSCALE_VIDEO_RPC];
            var READ_ONLY_RPCS = ['nzlxg', 'HTrJv', 'UpteDb', 'Zzl0ze', 'as29s', 'jwpduf', 'IxdSwd', 'jHPbke', 'o8DA4', 'mYWVGd', 'pGCYOe', 'GjQLTd', 'QZasKb', 'rqZuUc'];
            var UPLOAD_RPC = 'maseQ';
            var REFS_RPC = 'MZZa6b';

            function shown(el) {
              if (!el || !el.getBoundingClientRect) return false;
              var r = el.getBoundingClientRect();
              if (r.width < 2 || r.height < 2) return false;
              var s = getComputedStyle(el);
              return s.display !== 'none' && s.visibility !== 'hidden' && parseFloat(s.opacity) !== 0;
            }
            // Single-row compact Flow ProseMirror collapses to width 0 when empty; treat as shown if its host is visible.
            function shownEditor(el) {
              if (shown(el)) return true;
              if (!el || !el.getBoundingClientRect) return false;
              var s = getComputedStyle(el);
              if (s.display === 'none' || s.visibility === 'hidden' || parseFloat(s.opacity) === 0) return false;
              var r = el.getBoundingClientRect();
              if (r.height >= 12) {
                var host = el.closest && el.closest('flow-rich-text-editor, flow-prompt-box, flow-base-prompt-box, flow-creative-agent-prompt-box, flow-agent-prompt-box, .agent-panel-prompt-box');
                if (host && shown(host)) return true;
              }
              return false;
            }
            // Backgrounded Flow tabs can stall the fade-out splash animation with pointer-events: auto over the canvas.
            function clearStuckLoader() {
              try {
                var lp = document.querySelector('flow-loading-page.loading-page-fade-out, flow-loading-page');
                if (!lp) return;
                if (!document.querySelector('flow-base-prompt-box, flow-prompt-box, flow-character-page, flow-home-page, button.settings-trigger-button, [aria-label="Settings trigger"], [aria-label="Flow Agent"], [aria-label="Flow agent"]')) return;
                lp.style.pointerEvents = 'none';
                lp.style.display = 'none';
                try { lp.dispatchEvent(new Event('animationend', { bubbles: true })); } catch (e) {}
                try { lp.dispatchEvent(new Event('transitionend', { bubbles: true })); } catch (e) {}
              } catch (e) {}
            }
            function disabled(el) {
              return !el || !!el.disabled || el.getAttribute('aria-disabled') === 'true' || !!(el.classList && (el.classList.contains('mat-mdc-button-disabled') || el.classList.contains('read-only')));
            }
            function norm(t) { return String(t || '').replace(/\s+/g, ' ').trim(); }
            function normPrompt(t) { return String(t || '').replace(/[\u200B-\u200D\uFEFF]/g, '').replace(/\u00A0/g, ' ').replace(/\s+/g, ' ').trim(); }
            function label(el) {
              var aria = el.getAttribute('aria-label') || '';
              var txt = norm(el.innerText || el.textContent);
              return norm(txt && txt.indexOf(aria) >= 0 ? txt : aria + ' ' + txt).slice(0, 200);
            }
            function isElChecked(el) {
              if (!el) return false;
              var cls = String(el.className || '');
              var host = el.closest && el.closest('mat-button-toggle, mat-chip-option, mat-radio-button');
              var hostCls = host ? String(host.className || '') : '';
              var checkedAttr = el.getAttribute('aria-checked') || (host && host.getAttribute('aria-checked'));
              var pressedAttr = el.getAttribute('aria-pressed') || (host && host.getAttribute('aria-pressed'));
              var selectedAttr = el.getAttribute('aria-selected') || (host && host.getAttribute('aria-selected'));
              return checkedAttr === 'true' || pressedAttr === 'true' || selectedAttr === 'true' ||
                /mat-button-toggle-checked|mat-mdc-button-toggle-checked|mdc-evolution-chip--selected/.test(cls + ' ' + hostCls);
            }
            function radioLabel(el) {
              if (!el) return '';
              var base = label(el);
              var ics = el.querySelectorAll ? el.querySelectorAll('mat-icon') : [];
              var ic = '';
              for (var i = 0; i < ics.length; i++) ic += ' ' + norm(ics[i].textContent);
              ic = ic.trim();
              if (/crop_16_9/.test(ic) && base.indexOf('16:9') < 0) base += ' 16:9 landscape';
              if (/crop_9_16/.test(ic) && base.indexOf('9:16') < 0) base += ' 9:16 portrait';
              if (/crop_square/.test(ic) && base.indexOf('1:1') < 0) base += ' 1:1 square';
              if (/videocam/.test(ic) && !/\bvideo\b/i.test(base)) base += ' Video';
              if (/(^|\s)image(\s|$)/.test(ic) && !/\bimage\b/i.test(base)) base += ' Image';
              return norm(base);
            }
            function point(el) {
              try { el.scrollIntoView({ block: 'center', inline: 'center', behavior: 'instant' }); } catch (e) {}
              var r = el.getBoundingClientRect();
              var vv = window.visualViewport;
              var ox = vv ? vv.offsetLeft : 0, oy = vv ? vv.offsetTop : 0;
              var vw = vv ? vv.width : window.innerWidth, vh = vv ? vv.height : window.innerHeight;
              var cx = r.left + r.width / 2 - ox;
              var cy = r.top + r.height / 2 - oy;
              return {
                found: true,
                x: Math.round(cx),
                y: Math.round(cy),
                fx: cx / vw,
                fy: cy / vh,
                label: label(el),
                checked: isElChecked(el),
                disabled: disabled(el)
              };
            }
            function byAria(name, root) {
              var list = (root || document).querySelectorAll('[aria-label]');
              for (var i = 0; i < list.length; i++) {
                if (list[i].getAttribute('aria-label') === name && shown(list[i])) return list[i];
              }
              return null;
            }
            // Shortest visible label matching the pattern wins (most specific element)
            function byText(pattern, sel, root) {
              var re = new RegExp(pattern, 'i'), best = null, bestLen = Infinity;
              (root || document).querySelectorAll(sel || 'button, [role="button"]').forEach(function (el) {
                if (!shown(el)) return;
                var l = label(el);
                if (l && re.test(l) && l.length < bestLen) { best = el; bestLen = l.length; }
              });
              return best;
            }
            var SIDE_PANEL_SEL = '.agent-panel-animation-container, .agent-panel-wrapper, flow-agent-panel, flow-agent-side-panel, flow-agent-chat, .agent-side-panel, [class*="agent-side-panel"]';
            function isPromptBoxHost(el) {
              return !!(el && el.matches && el.matches('.agent-panel-prompt-box, flow-creative-agent-prompt-box, flow-prompt-box, flow-base-prompt-box, flow-agent-prompt-box, .agent-prompt-box, div.prompt-box, [class*="prompt-box"]'));
            }
            function isInAgentBox(el) {
              return !!(el && el.closest && el.closest(SIDE_PANEL_SEL + ', .agent-panel-prompt-box, flow-creative-agent-prompt-box, flow-agent-prompt-box, .agent-prompt-box'));
            }
            function openAgentPanelEl() {
              var list = document.querySelectorAll(SIDE_PANEL_SEL + ', [class*="agent-chat"]');
              for (var i = 0; i < list.length; i++) {
                var el = list[i];
                if (isPromptBoxHost(el) || !shown(el) || (el.classList && el.classList.contains('agent-panel-slide-out')) || (el.closest && el.closest('.agent-panel-slide-out'))) continue;
                var r = el.getBoundingClientRect();
                if (r.width >= 120 && r.height >= 80) return el;
              }
              return null;
            }
            function promptEl(allowAgent) {
              var pmList = document.querySelectorAll('div.ProseMirror[contenteditable="true"]');
              for (var i = 0; i < pmList.length; i++) {
                if (shownEditor(pmList[i]) && !isInAgentBox(pmList[i])) return pmList[i];
              }
              var list = document.querySelectorAll('[contenteditable="true"], textarea');
              for (var j = 0; j < list.length; j++) {
                if (shownEditor(list[j]) && !isInAgentBox(list[j])) return list[j];
              }
              if (allowAgent) {
                for (var k = 0; k < pmList.length; k++) if (shownEditor(pmList[k])) return pmList[k];
                for (var m = 0; m < list.length; m++) if (shownEditor(list[m])) return list[m];
              }
              return null;
            }
            var RADIO_SEL = '[role="radio"], mat-button-toggle button, mat-button-toggle, button[aria-checked], button[aria-pressed]';
            // The settings popover is the CDK overlay pane (or settings component) containing controls
            function pane() {
              var panes = document.querySelectorAll('.cdk-overlay-pane, flow-prompt-box-settings');
              for (var i = 0; i < panes.length; i++) {
                if (!shown(panes[i])) continue;
                if (panes[i].querySelector('[role="radio"], mat-button-toggle, [aria-checked], [aria-pressed], flow-duration-slider, [role="slider"], input[type="range"], button[aria-label="Select model family"], button.aspect-ratio-menu-trigger, button[aria-label^="Aspect ratio"]')) {
                  return panes[i];
                }
              }
              return null;
            }
            function menu() {
              var settingsPane = pane();
              var list = document.querySelectorAll('[role="menu"], .flow-model-picker-panel');
              for (var i = 0; i < list.length; i++) if (shown(list[i]) && (!settingsPane || !settingsPane.contains(list[i]))) return list[i];
              var panes = document.querySelectorAll('.cdk-overlay-pane');
              for (var j = 0; j < panes.length; j++) {
                if (shown(panes[j]) && panes[j] !== settingsPane && !panes[j].querySelector('flow-prompt-box-settings') && panes[j].querySelector('[role="menuitem"], [role="menuitemradio"], flow-menu-item, .flow-model-picker-panel')) return panes[j];
              }
              return null;
            }
            // The asset picker ("+" ingredients and Start/End frame slots) is the overlay pane with the asset list
            function picker() {
              var direct = document.querySelector('flow-add-menu-popover-content, flow-add-menu-side-nav');
              if (direct && shown(direct)) return direct.closest('.cdk-overlay-pane') || direct;
              var panes = document.querySelectorAll('.cdk-overlay-pane');
              for (var i = 0; i < panes.length; i++) {
                var p = panes[i];
                if (shown(p) && !p.querySelector('flow-prompt-box-settings') && (p.querySelector('[role="listbox"][aria-label="Asset list"], flow-add-menu-side-nav, flow-add-menu-popover-content, flow-character-tile, [data-character-name], button.asset-item, button.detail-add-to-prompt-btn') || byText('upload\\s*media|add\\s*to\\s*prompt|characters', 'button, [role="tab"], [role="menuitem"]', p))) return p;
              }
              return null;
            }
            function listbox() { var p = picker(); return p && p.querySelector('[role="listbox"]'); }
            // The prompt bar: the nearest container of the prompt box that also holds "Start generation".
            // Chips elsewhere (e.g. an image's info panel listing its own ingredients) must never be counted.
            function promptRoot() {
              var boxes = document.querySelectorAll('flow-prompt-box, flow-base-prompt-box');
              for (var k = 0; k < boxes.length; k++) {
                if (shown(boxes[k]) && !isInAgentBox(boxes[k])) return boxes[k];
              }
              var pm = promptEl();
              if (!pm) return null;
              var box = pm.closest('flow-prompt-box') || pm.closest('flow-base-prompt-box');
              if (box) return box;
              var el = pm;
              for (var i = 0; el && i < 12; i++) {
                if (el.querySelector && el.querySelector('[aria-label="Start generation"]')) return el;
                el = el.parentElement;
              }
              el = pm;
              for (var j = 0; el.parentElement && j < 4; j++) el = el.parentElement;
              return el;
            }
            function chips() {
              // Same custom-element query as flow_mcp: hosts may use display: contents and have no rect.
              var boxes = Array.from(document.querySelectorAll('flow-prompt-box, flow-base-prompt-box'));
              var pBox = boxes.find(function (b) { return shown(b) && !isInAgentBox(b); })
                || boxes.find(function (b) { return !isInAgentBox(b); })
                || boxes[0] || null;
              if (!pBox) return [];
              var custom = Array.from(pBox.querySelectorAll('flow-ingredient-chip, flow-character-chip, [data-type="mention"]'));
              if (custom.length) return custom;
              return Array.from(pBox.querySelectorAll('[aria-label="Ingredient"], [aria-label="Image ingredient"], [aria-label*="character" i]'));
            }
            function clearChipsKick() {
              var list = chips();
              if (!list.length) return { ok: true, cleared: 0, remaining: 0 };
              list.forEach(function (chip) {
                var removeBtn = chip.querySelector('.hover-icon-overlay, mat-icon.hover-icon, button[aria-label*="remove" i], button[aria-label*="delete" i], button') || chip;
                clickEl(removeBtn);
              });
              return { ok: chips().length === 0, remaining: chips().length };
            }
            function clearChips() { return clearChipsKick(); }
            function refCount() { return chips().length; }
            function mediaIdOf(el) {
              var nodes = [el].concat(Array.prototype.slice.call(el.querySelectorAll('[data-media-id], [media-id], img, video, source, a[href]')));
              for (var i = 0; i < nodes.length; i++) {
                var n = nodes[i];
                var id = n.getAttribute('data-media-id') || n.getAttribute('media-id');
                if (id) return id;
                var src = n.currentSrc || n.getAttribute('src') || n.getAttribute('poster') || n.getAttribute('href') || '';
                var m = /\/(?:image|video)\/([^?\/#]+)/.exec(src);
                if (m) return m[1];
              }
              return null;
            }
            function cleanTextWithoutIcons(el) {
              if (!el) return '';
              var t = norm(el.innerText || el.textContent);
              var ics = el.querySelectorAll ? el.querySelectorAll('mat-icon, .material-symbols-outlined, .material-symbols-rounded, .google-symbols, i') : [];
              for (var i = 0; i < ics.length; i++) {
                var it = norm(ics[i].textContent);
                if (it) t = t.replace(it, ' ');
              }
              return norm(t);
            }
            function cleanAssetTitle(value) {
              return norm(value).replace(/^[@#]/, '').replace(/\.(png|jpe?g|webp|gif|mp4|webm|mov)$/i, '').toLowerCase();
            }
            // The media id or title each attached chip really carries
            function chipIds() {
              return chips().map(function (el) {
                var id = mediaIdOf(el);
                if (id) return id;
                var attr = el.getAttribute('data-character-name') || el.getAttribute('aria-label') || '';
                var imgAlt = el.querySelector && el.querySelector('img') ? (el.querySelector('img').getAttribute('alt') || '') : '';
                var txt = cleanTextWithoutIcons(el);
                return norm((txt || imgAlt || attr).split('\n')[0]);
              });
            }
            function chipPoint(index) { var c = chips()[index]; return c ? point(c) : { found: false }; }
            function pickerTab(name) {
              var p = picker();
              var el = p && byText('(^|\\s)' + name + '\\s*$', '[role="tab"]', p);
              return el ? point(el) : { found: false };
            }
            function pickerOptionAt(i) {
              var lb = listbox();
              var list = lb ? Array.prototype.filter.call(lb.querySelectorAll('[role="option"]'), shown) : [];
              return list[i] ? point(list[i]) : { found: false };
            }
            function pickerOptions() {
              var lb = listbox();
              var list = lb ? Array.prototype.filter.call(lb.querySelectorAll('[role="option"]'), shown) : [];
              return { count: list.length, first: list.length ? point(list[0]) : null, labels: list.slice(0, 10).map(label) };
            }
            // Lock the fitted Flow viewport and suppress IME requests without blocking DOM text editing.
            function freezeZoom(on) {
              var state = window.__agFlowInputLock;
              if (!on) {
                if (!state) return { ok: true };
                state.observer.disconnect();
                document.removeEventListener('focusin', state.onFocus, true);
                if (window.visualViewport) window.visualViewport.removeEventListener('resize', state.applyViewport);
                state.fields.forEach(function (original, el) {
                  if (original == null) el.removeAttribute('inputmode');
                  else el.setAttribute('inputmode', original);
                });
                var meta = document.querySelector('meta[name="viewport"]');
                if (meta) {
                  if (state.createdViewport) meta.remove();
                  else if (state.originalViewport == null) meta.removeAttribute('content');
                  else meta.setAttribute('content', state.originalViewport);
                }
                window.__agFlowInputLock = null;
                return { ok: true };
              }
              if (state) {
                state.applyViewport();
                return { ok: true, scale: state.scale };
              }
              var meta = document.querySelector('meta[name="viewport"]');
              state = { originalViewport: meta && meta.getAttribute('content'), createdViewport: !meta, fields: new Map() };
              window.__agFlowInputLock = state;
              function protect(el) {
                if (!el || !el.matches || !el.matches('input, textarea, [contenteditable="true"], [contenteditable="plaintext-only"]')) return;
                if (!state.fields.has(el)) state.fields.set(el, el.getAttribute('inputmode'));
                if (el.getAttribute('inputmode') !== 'none') el.setAttribute('inputmode', 'none');
              }
              function protectFields() {
                document.querySelectorAll('input, textarea, [contenteditable="true"], [contenteditable="plaintext-only"]').forEach(protect);
              }
              state.applyViewport = function () {
                var current = document.querySelector('meta[name="viewport"]');
                if (!current) {
                  current = document.createElement('meta');
                  current.name = 'viewport';
                  (document.head || document.documentElement).appendChild(current);
                }
                var width = 1280, vv = window.visualViewport;
                var physicalWidth = vv ? vv.width * vv.scale : window.innerWidth;
                state.scale = Math.max(0.01, physicalWidth / width).toFixed(6);
                var locked = 'width=' + width + ', initial-scale=' + state.scale + ', minimum-scale=' + state.scale + ', maximum-scale=' + state.scale + ', user-scalable=no';
                if (current.getAttribute('content') !== locked) current.setAttribute('content', locked);
              };
              state.onFocus = function (event) { protect(event.target); };
              state.observer = new MutationObserver(function () { state.applyViewport(); protectFields(); });
              state.observer.observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ['content', 'inputmode'] });
              document.addEventListener('focusin', state.onFocus, true);
              if (window.visualViewport) window.visualViewport.addEventListener('resize', state.applyViewport);
              protectFields();
              state.applyViewport();
              return { ok: true, scale: state.scale };
            }
            // Grid tiles: hover a tile (by its unique title) so its "More options" button appears
            function tileHover(title) {
              var tiles = document.querySelectorAll('flow-grid-tile-container');
              for (var i = 0; i < tiles.length; i++) {
                if (tiles[i].getAttribute('aria-label') !== title) continue;
                var t = tiles[i];
                try { t.scrollIntoView({ block: 'center', behavior: 'instant' }); } catch (e) {}
                var r = t.getBoundingClientRect();
                var opts = { bubbles: true, cancelable: true, clientX: r.left + r.width / 2, clientY: r.top + r.height / 2 };
                [t].concat(Array.prototype.slice.call(t.querySelectorAll('*'), 0, 30)).forEach(function (el) {
                  ['pointerover', 'pointerenter', 'mouseover', 'mouseenter', 'mousemove'].forEach(function (type) {
                    try { el.dispatchEvent(type.indexOf('pointer') === 0 ? new PointerEvent(type, opts) : new MouseEvent(type, opts)); } catch (e) {}
                  });
                });
                return { found: true };
              }
              return { found: false };
            }
            function tileMoreOptions(title) {
              var tiles = document.querySelectorAll('flow-grid-tile-container');
              for (var i = 0; i < tiles.length; i++) {
                if (tiles[i].getAttribute('aria-label') !== title) continue;
                var b = tiles[i].querySelector('button[aria-label="More options"]');
                return b ? point(b) : { found: false, tile: true };
              }
              return { found: false };
            }

            // ---------- Agent mode (spark switch, Agent pill, and expanded side panel) ----------
            var AGENT_TOGGLE_REJECT_RE = /instruction|setting|option|expand|collapse|close|session|menu|history|chat|approve|reject|add ingredient|add media|generate|submit/i;
            var AGENT_TOGGLE_LABEL_RE = /^(?:agent(?:\s*\(?beta\)?|\s*new)?|agent mode|flow agent|google flow agent|(?:turn (?:on|off)|toggle|enable|disable|enter|exit|use|switch (?:to|off|out of)) (?:the )?(?:flow )?agent(?: mode)?|turn (?:flow )?agent (?:on|off))$/i;
            function iconTxt(el) {
              if (!el || !el.querySelectorAll) return '';
              var ics = el.querySelectorAll('mat-icon, i, svg, [class*="icon"]');
              var out = '';
              for (var i = 0; i < ics.length; i++) out += ' ' + norm(ics[i].textContent);
              return out.toLowerCase();
            }
            function isNoiseNode(el) {
              return !!(el && el.closest && el.closest('flow-project-nav-list, mat-sidenav, flow-navigation-header, flow-media-filter-bar, flow-agent-chat-message, flow-agent-message, .agent-message-container, flow-grid-tile-container, flow-tile-container, .cdk-overlay-pane, mat-dialog-container, nav, header'));
            }
            function agentPill() {
              var root = promptRoot();
              var directSwitch = (root && root.querySelector('flow-agent-mode-switch button, flow-agent-mode-switch [role="switch"]')) ||
                document.querySelector('flow-prompt-box flow-agent-mode-switch button, flow-base-prompt-box flow-agent-mode-switch button, flow-agent-mode-switch button');
              if (directSwitch && shown(directSwitch)) return directSwitch;
              var scopes = root ? [root, document] : [document];
              for (var s = 0; s < scopes.length; s++) {
                var list = scopes[s].querySelectorAll("button[role='switch'], [role='switch'], mat-slide-toggle, mat-mdc-slide-toggle, .mat-mdc-slide-toggle, .mdc-switch, button.agent-mode-chip, button.agent-chip, button.agent-toggle, button.spark-toggle, [class*='agent-mode-chip'], [class*='agent-switch'], [class*='agent-toggle'], [class*='spark-switch'], [class*='spark-toggle'], button[aria-pressed], button, [role='button'], mat-chip, mat-chip-option, mat-button-toggle");
                for (var i = 0; i < list.length; i++) {
                  var el = list[i];
                  if (!shown(el) || isNoiseNode(el)) continue;
                  var aria = norm((el.getAttribute('aria-label') || '') + ' ' + (el.getAttribute('mattooltip') || el.getAttribute('title') || ''));
                  var txt = norm(el.innerText || el.textContent).replace(/\b(?:spark|spark_off|auto_awesome|magic_button|wand_stars|close)\b/gi, '').trim();
                  if (AGENT_TOGGLE_REJECT_RE.test(aria) || AGENT_TOGGLE_REJECT_RE.test(txt)) continue;
                  var ic = iconTxt(el);
                  var cls = String(el.className || '').toLowerCase();
                  if (AGENT_TOGGLE_LABEL_RE.test(aria) || AGENT_TOGGLE_LABEL_RE.test(txt) || /(^|\s)agent(\s+mode)?\s*$/i.test(txt)) {
                    return el.matches("button, [role='switch'], [role='button']") ? el : (el.querySelector("button[role='switch'], [role='switch'], button, input[type='checkbox']") || el);
                  }
                  if (!/article_spark|tune|settings|arrow_forward|send|arrow_upward/.test(ic) &&
                      (/agent|spark|brainstorm/i.test(aria) || /(^|\s)(spark|spark_off|auto_awesome|magic_button|wand_stars)(\s|$)/.test(ic) || /(agent|spark)[-_]?(switch|toggle)|agent-mode-chip/.test(cls))) {
                    return el.matches("button, [role='switch'], [role='button']") ? el : (el.querySelector("button[role='switch'], [role='switch'], button, input[type='checkbox']") || el);
                  }
                }
              }
              return null;
            }
            function pillChecked(p) {
              if (!p) return false;
              var cls = String(p.className || '');
              var sel = p.getAttribute('aria-pressed') || p.getAttribute('aria-selected') || p.getAttribute('aria-checked');
              var dataState = (p.getAttribute('data-state') || '').toLowerCase();
              var host = p.closest && p.closest('mat-slide-toggle, .mat-mdc-slide-toggle, .mdc-switch, mat-button-toggle, mat-chip-option');
              var hostCls = host ? String(host.className || '') : '';
              var hostSel = host ? (host.getAttribute('aria-pressed') || host.getAttribute('aria-selected') || host.getAttribute('aria-checked')) : null;
              var box = p.matches && p.matches("input[type='checkbox']") ? p : (p.querySelector && p.querySelector("input[type='checkbox']"));
              if (box && box.checked) return true;
              if (/mat-mdc-slide-toggle-checked|mat-checked|mdc-switch--selected|mdc-switch--checked|mat-button-toggle-checked|mat-mdc-button-toggle-checked|mdc-evolution-chip--selected/.test(cls + ' ' + hostCls)) return true;
              if (/(^|\s)(on|checked|is-on|agent-on|toggle-on)(\s|$)/.test(cls)) return true;
              if (dataState === 'on' || dataState === 'checked' || p.getAttribute('data-active') === 'true' || p.getAttribute('data-selected') === 'true') return true;
              if (sel === 'true' || hostSel === 'true' || cls.indexOf('agent-mode-chip-checked') >= 0 || /(^|\s)(active|selected)(\s|$)/.test(cls) || cls.indexOf('mat-mdc-tab-active') >= 0) return true;
              if (sel === 'false' || hostSel === 'false' || dataState === 'off' || dataState === 'unchecked') return false;
              var ic = iconTxt(p);
              if (/(^|\s)spark_off(\s|$)/.test(ic)) return false;
              if (/(^|\s)spark(\s|$)/.test(ic)) return true;
              return false;
            }
            function agentState() {
              var pill = agentPill();
              var panelEl = openAgentPanelEl();
              var hasAgentPrompt = false;
              var apBoxes = document.querySelectorAll('flow-agent-prompt-box, .agent-prompt-box');
              for (var i = 0; i < apBoxes.length; i++) if (shown(apBoxes[i])) { hasAgentPrompt = true; break; }
              var hasInstr = !!byAria('Agent instructions');
              var da = window.__flowAgent && typeof window.__flowAgent.status === 'function' ? window.__flowAgent.status() : null;
              var on = !!(panelEl || (pill ? pillChecked(pill) : (hasAgentPrompt || hasInstr)) || (da && da.active));
              return { found: !!(pill || panelEl || (da && da.found)), on: on,
                instructions: hasInstr, panel: !!(panelEl || byAria('Start new session')) };
            }
            function agentOff() {
              clearStuckLoader();
              closeSettings();
              var panelEl = openAgentPanelEl();
              if (panelEl || byAria('Start new session')) {
                var closeScope = panelEl || document.querySelector('.agent-panel-header, flow-agent-panel, flow-agent-side-panel, .agent-side-panel, ' + SIDE_PANEL_SEL);
                if (closeScope) {
                  var closeBtn = closeScope.querySelector('button[aria-label="Close"], button[aria-label*="close" i], button[aria-label*="collapse" i]');
                  if (!closeBtn) {
                    var btns = closeScope.querySelectorAll('button');
                    for (var i = 0; i < btns.length; i++) {
                      if (shown(btns[i]) && /right_panel_close|left_panel_close|collapse_content|close/i.test(iconTxt(btns[i]))) { closeBtn = btns[i]; break; }
                    }
                  }
                  if (closeBtn && shown(closeBtn)) clickEl(closeBtn);
                }
              }
              var pill = agentPill();
              if (pill && pillChecked(pill)) {
                clickEl(pill);
              } else if (!pill || !pillChecked(pill)) {
                var exitBtn = byText('^\\s*(exit agent|turn off agent|standard mode|back to standard)\\s*$', 'button, [role="button"]');
                if (exitBtn && shown(exitBtn)) clickEl(exitBtn);
              }
              invalidateSettings();
              return agentState();
            }

            // ---------- Project grid: search + tile menu (picker-free attach, upscales) ----------
            function setInputValue(input, value) {
              input.focus();
              var desc = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
              desc.set.call(input, value);
              input.dispatchEvent(new Event('input', { bubbles: true }));
              input.dispatchEvent(new Event('change', { bubbles: true }));
            }
            function gridSearch(value) {
              var input = document.querySelector('input[aria-label="Search"]');
              if (!input) return { ok: false };
              setInputValue(input, value);
              ['keydown', 'keypress', 'keyup'].forEach(function (type) {
                input.dispatchEvent(new KeyboardEvent(type, { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true }));
              });
              input.blur();
              return { ok: true };
            }
            function tiles(title) {
              return Array.prototype.filter.call(document.querySelectorAll('flow-grid-tile-container'), function (t) {
                return t.getAttribute('aria-label') === title;
              });
            }
            function tileCount(title) { return { count: tiles(title).length }; }
            function hover(t) {
              try { t.scrollIntoView({ block: 'center', behavior: 'instant' }); } catch (e) {}
              var r = t.getBoundingClientRect();
              var o = { bubbles: true, cancelable: true, clientX: r.left + r.width / 2, clientY: r.top + r.height / 2 };
              [t].concat(Array.prototype.slice.call(t.querySelectorAll('*'), 0, 40)).forEach(function (el) {
                ['pointerover', 'pointerenter', 'mouseover', 'mouseenter', 'mousemove'].forEach(function (type) {
                  try { el.dispatchEvent(type.indexOf('pointer') === 0 ? new PointerEvent(type, o) : new MouseEvent(type, o)); } catch (e) {}
                });
              });
            }
            // Opens the "More options" menu of the (unique) tile with this title; script clicks work for this menu
            function tileMenu(title) {
              var list = tiles(title);
              if (list.length !== 1) return { ok: false, count: list.length };
              hover(list[0]);
              var b = list[0].querySelector('button[aria-label="More options"]');
              if (!b) return { ok: false, count: 1, noButton: true };
              b.click();
              return { ok: true };
            }
            function matchesModelText(candLabel, wantName) {
              var text = String(candLabel || '').toLowerCase();
              var model = String(wantName || '').toLowerCase().trim();
              if (!text || !model) return false;
              var i = text.indexOf(model);
              if (i < 0) return false;
              var rest = text.slice(i + model.length).trimStart();
              return !rest.startsWith('.') && !(rest.startsWith('lite') && !model.endsWith('lite'));
            }
            function menuClick(name) {
              var best = null, bestLen = Infinity;
              var els = document.querySelectorAll('[role="menu"] [role="menuitem"], [role="menu"] [role="menuitemradio"], .cdk-overlay-pane [role="menuitem"], .cdk-overlay-pane [role="menuitemradio"], .cdk-overlay-pane flow-menu-item, .flow-model-picker-panel button, .flow-model-picker-panel [role="option"]');
              els.forEach(function (el) {
                var l = label(el);
                if (shown(el) && matchesModelText(l, name) && l.length < bestLen) { best = el; bestLen = l.length; }
              });
              if (!best) {
                var want = String(name || '').toLowerCase();
                els.forEach(function (el) {
                  var l = label(el);
                  if (shown(el) && l.toLowerCase().indexOf(want) >= 0 && l.length < bestLen) { best = el; bestLen = l.length; }
                });
              }
              if (!best) return { ok: false };
              if (disabled(best)) return { ok: false, disabled: true };
              return clickEl(best);
            }
            function clickEl(selOrEl) {
              var el = (typeof selOrEl === 'string') ? document.querySelector(selOrEl) : selOrEl;
              if (!el) return { ok: false, error: 'element_not_found' };
              if (disabled(el)) return { ok: false, error: 'element_disabled' };
              try { el.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'instant' }); } catch (e) {}
              var r = el.getBoundingClientRect ? el.getBoundingClientRect() : { left: 0, top: 0, width: 0, height: 0 };
              var cx = Math.round(r.left + r.width / 2), cy = Math.round(r.top + r.height / 2);
              var downOpts = { bubbles: true, cancelable: true, composed: true, view: window, button: 0, buttons: 1, clientX: cx, clientY: cy };
              var upOpts = { bubbles: true, cancelable: true, composed: true, view: window, button: 0, buttons: 0, clientX: cx, clientY: cy };
              var pDown = Object.assign({ pointerId: 1, isPrimary: true, pointerType: 'mouse' }, downOpts);
              var pUp = Object.assign({ pointerId: 1, isPrimary: true, pointerType: 'mouse' }, upOpts);
              try { el.dispatchEvent(new PointerEvent('pointerdown', pDown)); } catch (e) {}
              try { el.dispatchEvent(new MouseEvent('mousedown', downOpts)); } catch (e) {}
              try { if (typeof el.focus === 'function') el.focus({ preventScroll: true }); } catch (e) {}
              try { el.dispatchEvent(new PointerEvent('pointerup', pUp)); } catch (e) {}
              try { el.dispatchEvent(new MouseEvent('mouseup', upOpts)); } catch (e) {}
              if (typeof el.click === 'function') {
                el.click();
              } else {
                try { el.dispatchEvent(new MouseEvent('click', upOpts)); } catch (e) {}
              }
              return { ok: true, label: label(el), x: cx, y: cy };
            }
            function findRadio(pattern, root) {
              if (!root) return null;
              var re = new RegExp(pattern, 'i'), best = null, bestLen = Infinity;
              root.querySelectorAll(RADIO_SEL).forEach(function (el) {
                if (!shown(el)) return;
                if (el.tagName === 'MAT-BUTTON-TOGGLE' && el.querySelector('[role="radio"], button')) return;
                var l = radioLabel(el);
                if (l && re.test(l) && l.length < bestLen) { best = el; bestLen = l.length; }
              });
              return best;
            }
            function isAspectTrigger(el) {
              if (!el) return false;
              var aria = el.getAttribute && (el.getAttribute('aria-label') || '');
              return /^aspect ratio/i.test(aria) || (el.classList && el.classList.contains('aspect-ratio-menu-trigger'));
            }
            function findAspectButton(root) {
              if (!root) return null;
              var el = root.querySelector('button.aspect-ratio-menu-trigger') || root.querySelector('button[aria-label^="Aspect ratio"]');
              return el && shown(el) ? el : null;
            }
            function findModelButton(root) {
              if (!root) return null;
              var el = root.querySelector('button[aria-label="Select model family"]') || root.querySelector('button[aria-label*="model" i]');
              if (el && shown(el) && !isAspectTrigger(el)) return el;
              var btns = Array.prototype.filter.call(root.querySelectorAll('button'), shown);
              return btns.find(function (b) { return !isAspectTrigger(b) && /nano|banana|imagen|veo|omni/i.test(label(b)); }) ||
                btns.find(function (b) { return !isAspectTrigger(b) && b.getAttribute('aria-haspopup') === 'menu'; }) || null;
            }
            function clickAria(name) { clearStuckLoader(); var el = byAria(name); if (!el) return { ok: false }; return clickEl(el); }
            function clickRadio(pattern) {
              var root = pane();
              if (!root) return { ok: false, error: 'pane_not_found' };
              var el = findRadio(pattern, root);
              if (!el) return { ok: false, error: 'radio_not_found' };
              if (isElChecked(el)) return { ok: true, alreadyChecked: true };
              var target = el.tagName === 'MAT-BUTTON-TOGGLE' ? (el.querySelector('[role="radio"], button') || el) : el;
              return clickEl(target);
            }
            function clickModelButton() {
              var root = pane();
              if (!root) return { ok: false, error: 'pane_not_found' };
              var el = findModelButton(root);
              if (!el) return { ok: false, error: 'model_button_not_found' };
              return clickEl(el);
            }
            function aspectButton() {
              var root = pane();
              if (!root) return { found: false };
              var el = findAspectButton(root);
              if (!el) return { found: false };
              var pt = point(el);
              var m = /\b(\d+:\d+)\b/.exec(pt.label || '');
              pt.ratio = m ? m[1] : null;
              return pt;
            }
            function clickAspectButton() {
              var root = pane();
              if (!root) return { ok: false, error: 'pane_not_found' };
              var el = findAspectButton(root);
              if (!el) return { ok: false, error: 'aspect_button_not_found' };
              return clickEl(el);
            }
            function clickAspectOption(ratio) {
              var want = String(ratio || '').trim();
              if (!want) return { ok: false, error: 'invalid_ratio' };
              var re = new RegExp('(?:^|[^0-9])' + want.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '(?:$|[^0-9])');
              var aliases = {
                '8:1': /wide banner/i, '4:1': /panoramic/i, '21:9': /cinematic/i,
                '16:9': /widescreen|landscape|horizontal/i, '3:2': /\bphoto\b/i, '4:3': /\btv\b|standard/i, '5:4': /\bprint\b/i,
                '1:8': /skyscraper/i, '1:4': /tall banner/i, '9:16': /stories|portrait|vertical/i,
                '2:3': /\bposter\b/i, '3:4': /\bportrait\b/i, '4:5': /\bsocial\b/i, '1:1': /profile|square/i
              };
              var aliasRe = aliases[want] || null;
              var best = null, bestLen = Infinity, fallback = null, fallbackLen = Infinity;
              var els = document.querySelectorAll('.cdk-overlay-pane flow-menu-item, .cdk-overlay-pane [role="menuitem"], .cdk-overlay-pane [role="menuitemradio"], .cdk-overlay-pane [role="option"], .cdk-overlay-pane button.mat-mdc-menu-item');
              els.forEach(function (el) {
                if (!shown(el) || (el.closest && el.closest('flow-prompt-box-settings'))) return;
                var l = label(el);
                if (re.test(l) && l.length < bestLen) { best = el; bestLen = l.length; }
                else if (aliasRe && aliasRe.test(l) && l.length < fallbackLen) { fallback = el; fallbackLen = l.length; }
              });
              var pick = best || fallback;
              if (!pick) return { ok: false, error: 'aspect_option_not_found' };
              var target = pick.tagName === 'FLOW-MENU-ITEM' ? (pick.querySelector('button, [role="menuitem"], [role="menuitemradio"]') || pick) : pick;
              if (disabled(target)) return { ok: false, disabled: true };
              return clickEl(target);
            }
            function setThinkingLevel(level) {
              var want = String(level || '').trim().toLowerCase();
              if (!/^(low|medium|high)$/.test(want)) return { ok: false, error: 'invalid_thinking_level' };
              var root = pane();
              if (!root) return { ok: false, error: 'pane_not_found' };
              var groups = root.querySelectorAll('mat-button-toggle-group, [role="radiogroup"]');
              var targetGroup = null;
              for (var i = 0; i < groups.length; i++) {
                var txt = norm(groups[i].innerText || groups[i].textContent).toLowerCase();
                if (/\blow\b/.test(txt) && /\bmedium\b/.test(txt) && /\bhigh\b/.test(txt)) { targetGroup = groups[i]; break; }
              }
              var scope = targetGroup || root;
              var btn = findRadio('^\\s*' + want + '\\s*$', scope);
              if (!btn) return { ok: false, error: 'thinking_level_not_offered' };
              if (isElChecked(btn)) return { ok: true, alreadyChecked: true, level: want };
              var target = btn.tagName === 'MAT-BUTTON-TOGGLE' ? (btn.querySelector('[role="radio"], button') || btn) : btn;
              return clickEl(target);
            }
            function setImageResolution(res) {
              var want = String(res || '').trim().toLowerCase();
              if (!/^(1k|2k)$/.test(want)) return { ok: false, error: 'invalid_image_resolution' };
              var root = pane();
              if (!root) return { ok: false, error: 'pane_not_found' };
              var btn = findRadio('^\\s*' + want + '(?:\\s+info)?\\s*$', root);
              if (!btn) return { ok: false, error: 'image_resolution_not_offered' };
              if (isElChecked(btn)) return { ok: true, alreadyChecked: true, resolution: want };
              var target = btn.tagName === 'MAT-BUTTON-TOGGLE' ? (btn.querySelector('[role="radio"], button') || btn) : btn;
              return clickEl(target);
            }
            function clickPickerTab(name) {
              var p = picker();
              var el = p && byText('(^|\\s)' + name + '\\s*$', '[role="tab"]', p);
              if (!el) return { ok: false, error: 'picker_tab_not_found' };
              return clickEl(el);
            }
            function clickChip(index) {
              var c = chips()[index];
              if (!c) return { ok: false, error: 'chip_not_found' };
              var removeBtn = c.querySelector('.hover-icon-overlay, mat-icon.hover-icon, button') || c;
              return clickEl(removeBtn);
            }
            function submitButton() {
              var root = promptRoot();
              if (!root) return null;
              var buttons = Array.prototype.filter.call(root.querySelectorAll('button'), function (b) {
                if (!shown(b)) return false;
                if (b.closest && b.closest('flow-agent-mode-switch, flow-project-nav-list, mat-sidenav, flow-navigation-header, flow-media-filter-bar')) return false;
                if (b.matches('.add-menu-trigger, .settings-trigger-button, .aspect-ratio-menu-trigger, .agent-mode-chip, .switch, [role="switch"]')) return false;
                var aria = norm((b.getAttribute('aria-label') || '') + ' ' + (b.getAttribute('mattooltip') || b.getAttribute('title') || '')).toLowerCase();
                if (/flow agent|agent mode|turn (?:on|off) (?:flow )?agent/.test(aria)) return false;
                var ic = iconTxt(b);
                if (/(?:^|\s)(spark|spark_off|auto_awesome|magic_button|wand_stars)(?:\s|$)/.test(ic)) return false;
                return true;
              });
              return buttons.find(function (b) {
                return b.matches("flow-generate-icon-button button, button.generate-icon-button, button[aria-label='Start generation'], button[aria-label='Submit prompt'], div.submit-controls button[type='submit']");
              }) || buttons.find(function (b) {
                var icon = b.querySelector('mat-icon');
                return icon && /^(arrow_forward|arrow_right_alt|east|send|arrow_upward)$/.test(norm(icon.textContent));
              }) || null;
            }
            function clickSubmit() {
              clearStuckLoader();
              var btn = submitButton();
              if (!btn) return { ok: false, error: 'submit_button_not_found' };
              if (disabled(btn)) {
                var box = promptEl();
                if (box && normPrompt(box.innerText || box.textContent || box.value || '').length > 0) {
                  try {
                    box.focus({ preventScroll: true });
                    box.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: '' }));
                    box.dispatchEvent(new Event('change', { bubbles: true }));
                  } catch (e) {}
                }
              }
              if (disabled(btn)) return { ok: false, error: 'submit_button_disabled' };
              return clickEl(btn);
            }
            function pressEnter() {
              var el = promptEl();
              if (!el) return { ok: false, error: 'prompt_box_not_found' };
              try { el.focus(); } catch (e) {}
              ['keydown', 'keypress', 'keyup'].forEach(function (type) {
                el.dispatchEvent(new KeyboardEvent(type, {
                  key: 'Enter', code: 'Enter', keyCode: 13, which: 13,
                  bubbles: true, cancelable: true, view: window
                }));
              });
              return { ok: true };
            }
            function clickPickerOption(i) {
              var lb = listbox();
              var list = lb ? Array.prototype.filter.call(lb.querySelectorAll('[role="option"]'), shown) : [];
              if (!list[i]) return { ok: false, error: 'option_not_found' };
              return clickEl(list[i]);
            }
            function clickPickerButton(pattern) {
              var p = picker();
              var el = p && byText(pattern, 'button, [role="button"]', p);
              if (!el) return { ok: false, error: 'button_not_found' };
              return clickEl(el);
            }
            function tapArm() {
              window.__agFlowTapHitCheck = function (ev) {
                var btn = submitButton();
                if (!btn) return false;
                if (ev.target && (ev.target === btn || btn.contains(ev.target))) return true;
                var pt = (ev.touches && ev.touches[0]) || (ev.changedTouches && ev.changedTouches[0]) || ev;
                if (pt && typeof pt.clientX === 'number' && typeof pt.clientY === 'number') {
                  var r = btn.getBoundingClientRect();
                  if (r.width > 0 && r.height > 0 && pt.clientX >= r.left - 4 && pt.clientX <= r.right + 4 && pt.clientY >= r.top - 4 && pt.clientY <= r.bottom + 4) return true;
                }
                return false;
              };
              if (!window.__agFlowTapListen) {
                window.__agFlowTapListen = true;
                window.__agFlowTapSeq = 0;
                window.__agFlowTapSubmitSeq = 0;
                window.__agFlowTapLast = null;
                ['pointerdown', 'mousedown', 'touchstart', 'click'].forEach(function (evName) {
                  window.addEventListener(evName, function (ev) {
                    if (!ev.isTrusted) return;
                    window.__agFlowTapSeq++;
                    var hitSubmit = false;
                    try { hitSubmit = !!(window.__agFlowTapHitCheck && window.__agFlowTapHitCheck(ev)); } catch (e) {}
                    if (hitSubmit) window.__agFlowTapSubmitSeq = (window.__agFlowTapSubmitSeq || 0) + 1;
                    var pt = (ev.touches && ev.touches[0]) || (ev.changedTouches && ev.changedTouches[0]) || ev;
                    window.__agFlowTapLast = {
                      seq: window.__agFlowTapSeq,
                      submitSeq: window.__agFlowTapSubmitSeq || 0,
                      hitSubmit: hitSubmit,
                      ev: evName,
                      x: Math.round((pt && pt.clientX) || 0),
                      y: Math.round((pt && pt.clientY) || 0),
                      tag: ev.target && ev.target.tagName,
                      aria: ev.target && ev.target.getAttribute ? (ev.target.getAttribute('aria-label') || '') : ''
                    };
                  }, true);
                });
              }
              return { seq: window.__agFlowTapSeq || 0, submitSeq: window.__agFlowTapSubmitSeq || 0 };
            }
            function tapSeen(sinceSeq, sinceSubmitSeq) {
              var cur = window.__agFlowTapSeq || 0;
              var curSub = window.__agFlowTapSubmitSeq || 0;
              return {
                hit: cur > (sinceSeq || 0),
                hitSubmit: sinceSubmitSeq == null ? (curSub > 0) : (curSub > sinceSubmitSeq),
                seq: cur,
                submitSeq: curSub,
                last: window.__agFlowTapLast || null
              };
            }
            function submitInfo() {
              clearStuckLoader();
              var btn = submitButton();
              if (!btn) {
                var root = promptRoot() || document;
                var warn = root.querySelector('button[aria-label*="Insufficient credits" i], button.prompt-warning-button');
                if (warn && shown(warn)) return { found: false, insufficientCredits: true, error: 'insufficient_credits' };
                return { found: false, error: 'submit_button_not_found' };
              }
              if (disabled(btn)) {
                var box = promptEl();
                if (box && normPrompt(box.innerText || box.textContent || box.value || '').length > 0) {
                  try {
                    box.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: '' }));
                    box.dispatchEvent(new Event('change', { bubbles: true }));
                  } catch (e) {}
                }
              }
              if (disabled(btn)) return { found: true, disabled: true, error: 'submit_button_disabled' };

              try { btn.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'instant' }); } catch (e) {}
              var r = btn.getBoundingClientRect();
              var vv = window.visualViewport;
              var vw = vv ? vv.width : window.innerWidth;
              var vh = vv ? vv.height : window.innerHeight;
              var ox = vv ? vv.offsetLeft : 0;
              var oy = vv ? vv.offsetTop : 0;
              var cx = r.left + r.width / 2 - ox;
              var cy = r.top + r.height / 2 - oy;
              var inViewport = vw > 0 && vh > 0 && cx > 0 && cy > 0 && cx < vw && cy < vh;
              var hit = inViewport ? document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2) : null;
              var canTap = !!hit && (hit === btn || btn.contains(hit));

              return {
                found: true,
                disabled: false,
                canTap: canTap,
                error: canTap ? null : (inViewport ? 'submit_button_covered' : 'submit_button_outside_viewport'),
                x: Math.round(cx),
                y: Math.round(cy),
                fx: cx / vw,
                fy: cy / vh
              };
            }

            // ---------- Editor: version history ----------
            function mainImageId() {
              var best = null;
              document.querySelectorAll('img').forEach(function (img) {
                var r = img.getBoundingClientRect();
                if (r.width > 300 && shown(img) && (!best || r.width > best.getBoundingClientRect().width)) best = img;
              });
              var m = best ? /\/image\/([^?\/#]+)/.exec(best.currentSrc || best.src || '') : null;
              return { id: m ? m[1] : null };
            }
            function historyItems() {
              return Array.prototype.filter.call(document.querySelectorAll('flow-tile-container'), shown);
            }
            function openHistory() {
              if (historyItems().length) return { ok: true, count: historyItems().length };
              var b = byText('(^|\\s)show history\\s*$');
              if (!b) return { ok: false };
              b.click();
              return { ok: true };
            }
            function historyCount() { return { count: historyItems().length }; }
            function historyClick(i) {
              var it = historyItems()[i];
              if (!it) return { ok: false };
              var target = it.querySelector('button, img') || it;
              target.click();
              return { ok: true };
            }

            // ---------- UI ----------
            function ui() {
              clearStuckLoader();
              var w = window.WIZ_global_data;
              var m = /\/project\/([^/?#]+)/.exec(location.pathname);
              var trigger = byAria('Settings trigger');
              return {
                url: location.href,
                path: location.pathname,
                ready: !!(w && w.SNlM0e),
                projectId: m ? m[1] : null,
                prompt: !!promptEl(),
                settingsTrigger: !!trigger,
                settingsText: trigger ? norm(trigger.innerText || trigger.textContent) : null,
                agentInstructions: !!byAria('Agent instructions'),
                agentOn: agentState().on,
                newProject: !!byText('new\\s*project'),
                signIn: !!byText('^\\s*(sign\\s*in|log\\s*in)\\b', 'a, button, [role="button"]'),
                account: (function () {
                  var el = document.querySelector('[aria-label^="Google Account:"]');
                  if (!el) return null;
                  return norm(el.getAttribute('aria-label').replace(/^Google Account:\s*/, '')).replace(/\s*\(/, ' (').replace(/\)\s*,.*$/, ')');
                })(),
                settingsOpen: !!pane(),
                menuOpen: !!menu(),
                pickerOpen: !!picker(),
                refs: refCount(),
                chipIds: chipIds(),
                startSlot: !!byText('^\\s*start\\s*$'),
                endSlot: !!byText('^\\s*end\\s*$')
              };
            }
            function aria(name) { var el = byAria(name); return el ? point(el) : { found: false }; }
            function text(pattern, sel) { var el = byText(pattern, sel); return el ? point(el) : { found: false }; }
            function agentToggle() { var el = agentPill() || byText('^\\s*(\\S+\\s+)?agent\\s*$'); return el ? point(el) : { found: false }; }
            function radio(pattern) {
              var root = pane();
              if (!root) return { found: false };
              var el = findRadio(pattern, root);
              return el ? point(el) : { found: false };
            }
            function radios() {
              var root = pane(), out = [];
              if (!root) return out;
              root.querySelectorAll(RADIO_SEL).forEach(function (el) {
                if (!shown(el)) return;
                if (el.tagName === 'MAT-BUTTON-TOGGLE' && el.querySelector('[role="radio"], button')) return;
                out.push(radioLabel(el) + (isElChecked(el) ? ' [on]' : ''));
              });
              return out;
            }
            function modelButton() {
              var root = pane();
              if (!root) return { found: false };
              var el = findModelButton(root);
              return el ? point(el) : { found: false };
            }
            function menuItem(name) {
              if (!menu()) return { found: false };
              var best = null, bestLen = Infinity;
              var els = document.querySelectorAll('[role="menu"] [role="menuitem"], [role="menu"] [role="menuitemradio"], .cdk-overlay-pane [role="menuitem"], .cdk-overlay-pane [role="menuitemradio"], .cdk-overlay-pane flow-menu-item, .flow-model-picker-panel button, .flow-model-picker-panel [role="option"]');
              els.forEach(function (el) {
                var l = label(el);
                if (shown(el) && matchesModelText(l, name) && l.length < bestLen) { best = el; bestLen = l.length; }
              });
              if (!best) {
                var want = String(name || '').toLowerCase();
                els.forEach(function (el) {
                  var l = label(el);
                  if (shown(el) && l.toLowerCase().indexOf(want) >= 0 && l.length < bestLen) { best = el; bestLen = l.length; }
                });
              }
              return best ? point(best) : { found: false };
            }
            function menuItems() {
              var root = menu(), out = [];
              if (root) root.querySelectorAll('[role="menuitem"], [role="menuitemradio"], flow-menu-item, button, [role="option"]').forEach(function (el) { if (shown(el)) out.push(label(el)); });
              return out;
            }
            function setDuration(sec) {
              var dur = parseInt(sec, 10);
              if (!dur || isNaN(dur)) return { ok: false, error: 'invalid_duration' };
              var root = pane();
              if (!root) return { ok: false, error: 'pane_not_found' };
              var durRe = new RegExp('(^|\\s)' + dur + 's(\\s|$)', 'i');
              var btn = findRadio('(^|\\s)' + dur + 's( info)?$', root);
              if (btn) {
                var res = isElChecked(btn) ? { ok: true, alreadyChecked: true } : clickEl(btn);
                if (res.ok) return { ok: true, via: 'radio', duration: dur };
              }
              var sliderHost = root.querySelector('flow-duration-slider');
              var input = (sliderHost && sliderHost.querySelector('input[type="range"], [role="slider"]')) ||
                root.querySelector('input[type="range"], [role="slider"]');
              if (!input) return { ok: false, error: 'duration_control_not_found' };
              var minV = parseFloat(input.getAttribute('min') || input.min || '0');
              var maxV = parseFloat(input.getAttribute('max') || input.max || '12');
              if (isNaN(minV)) minV = 0;
              if (isNaN(maxV)) maxV = 12;
              var sliderVal = (minV >= 3 && maxV >= 10) ? dur : Math.max(0, dur - 3);
              sliderVal = Math.max(minV, Math.min(maxV, sliderVal));
              if (input.tagName === 'INPUT') {
                var desc = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
                if (desc && desc.set) desc.set.call(input, String(sliderVal));
                else input.value = String(sliderVal);
              } else {
                input.setAttribute('aria-valuenow', String(dur));
                input.value = String(sliderVal);
              }
              ['input', 'change'].forEach(function (evName) {
                try { input.dispatchEvent(new Event(evName, { bubbles: true })); } catch (e) {}
              });
              var valText = norm((sliderHost && sliderHost.innerText) || root.innerText || '');
              return { ok: true, via: 'slider', duration: dur, sliderVal: sliderVal, matched: durRe.test(valText) };
            }
            function cost() {
              var root = pane();
              var txt = root ? (root.innerText || '') : '';
              var m = /Generating will use (\d+) credits?/i.exec(txt) || /(\d+)\s*credits?/i.exec(txt);
              if (m) return { cost: Number(m[1]) };
              if (/\bfree\b/i.test(txt)) return { cost: 0 };
              return { cost: null };
            }
            function pickerButton(pattern) {
              var p = picker();
              var el = p && byText(pattern, 'button, [role="button"]', p);
              return el ? point(el) : { found: false };
            }
            function pickerSearch(value) {
              var p = picker();
              var input = p && p.querySelector('input[aria-label="Search assets"]');
              if (!input) return { ok: false };
              input.focus();
              input.select();
              document.execCommand('insertText', false, value);
              if (input.value !== value) {
                var desc = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value');
                desc.set.call(input, value);
                input.dispatchEvent(new Event('input', { bubbles: true }));
              }
              return { ok: true };
            }
            function pickerItem(mediaId) {
              var lb = listbox();
              if (!lb) return { found: false };
              var opts = lb.querySelectorAll('[role="option"]');
              for (var i = 0; i < opts.length; i++) {
                var img = opts[i].querySelector('img');
                var src = img ? (img.currentSrc || img.src || '') : '';
                if (src.indexOf('/' + mediaId) >= 0 && shown(opts[i])) return point(opts[i]);
              }
              return { found: false };
            }
            function pickerScroll(reset) {
              var root = picker();
              if (!root) return { ok: false };
              var scroller = Array.prototype.find.call(root.querySelectorAll('[role="listbox"], cdk-virtual-scroll-viewport, div'), function (el) {
                return shown(el) && el.scrollHeight > el.clientHeight && /auto|scroll/.test(getComputedStyle(el).overflowY);
              });
              if (!scroller) return { ok: false };
              var before = scroller.scrollTop;
              scroller.scrollTop = reset ? 0 : before + Math.max(200, scroller.clientHeight * 0.8);
              return { ok: true, moved: scroller.scrollTop !== before };
            }
            function findPrompt() { var el = promptEl(); return el ? point(el) : { found: false }; }
            function promptValue() { var el = promptEl(); return { value: el ? norm(el.tagName === 'TEXTAREA' ? el.value : el.innerText) : '' }; }
            function setPrompt(value) {
              var el = promptEl();
              if (!el) return { ok: false, error: 'prompt box not found' };
              el.focus();
              if (el.tagName === 'TEXTAREA') {
                el.select();
                document.execCommand('insertText', false, value);
              } else {
                var range = document.createRange();
                range.selectNodeContents(el);
                var sel = window.getSelection();
                sel.removeAllRanges();
                sel.addRange(range);
                document.execCommand('delete', false);
                document.execCommand('insertText', false, value);
              }
              var v = normPrompt(el.tagName === 'TEXTAREA' ? el.value : (el.innerText || el.textContent));
              return { ok: v === normPrompt(value), value: v.slice(0, 200) };
            }
            function blurAll() {
              try { if (document.activeElement && document.activeElement.blur) document.activeElement.blur(); } catch (e) {}
              try { window.getSelection().removeAllRanges(); } catch (e) {}
              return { ok: true };
            }
            function escape() {
              var ev = { key: 'Escape', code: 'Escape', keyCode: 27, bubbles: true, cancelable: true };
              (document.activeElement || document.body).dispatchEvent(new KeyboardEvent('keydown', ev));
              document.body.dispatchEvent(new KeyboardEvent('keydown', ev));
              return { ok: true };
            }
            function closeSettings() {
              escape();
              if (menu() || pane()) {
                var bds = Array.prototype.filter.call(document.querySelectorAll('.cdk-overlay-backdrop'), shown);
                for (var i = bds.length - 1; i >= 0; i--) {
                  clickEl(bds[i]);
                }
              }
              if (pane()) escape();
              return { ok: !pane() };
            }
            function controls() {
              var out = [];
              document.querySelectorAll('button, [role="button"], [role="radio"], [role="menuitem"]').forEach(function (el) {
                if (!shown(el)) return;
                var l = label(el);
                if (l && l.length <= 80 && out.indexOf(l) < 0) out.push(l);
              });
              return out.slice(0, 60);
            }

            // Like the extension, reuse unchanged settings instead of opening the popover for every prompt.
            // Keep the exact request key too: the compact trigger does not expose every video setting.
            var settingsCache = null;
            function settingsFingerprint() {
              var trigger = byAria('Settings trigger');
              return trigger ? norm(trigger.innerText || trigger.textContent) : null;
            }
            function cachedSettings(key) {
              var c = settingsCache;
              var fp = settingsFingerprint();
              return { matches: !!c && !!fp && !agentState().on && c.key === key && c.path === location.pathname &&
                c.root === promptRoot() && c.fingerprint === fp &&
                !pane() && !menu() && !picker(), cost: c ? c.cost : null };
            }
            function rememberSettings(key, value) {
              settingsCache = { key: key, path: location.pathname, root: promptRoot(),
                fingerprint: settingsFingerprint(), cost: value };
              return { ok: true };
            }
            function invalidateSettings() { settingsCache = null; return { ok: true }; }

            function configureSettingsFast(isVideo, targetRatio, targetDuration, targetCount, targetModel) {
              if (agentState().on) return { success: false, reason: 'Agent mode is active' };
              var trigger = document.querySelector("button[aria-label='Settings trigger'], button.settings-trigger-button");
              var trigText = (trigger ? (trigger.innerText || '') : '').toLowerCase();
              var cleanRatio = (targetRatio || '').replace(':', '_').replace('/', '_');
              var isAlreadyImage = !isVideo && (trigText.indexOf('banana') >= 0 || trigText.indexOf('imagen') >= 0 || trigText.indexOf('image') >= 0);
              var isAlreadyVideo = isVideo && trigText.indexOf('video') >= 0 && (!targetDuration || trigText.indexOf(targetDuration + 's') >= 0);
              var ratioMatches = !targetRatio || trigText.indexOf(cleanRatio) >= 0 || trigText.indexOf(targetRatio) >= 0;
              var countMatches = !targetCount || trigText.indexOf('x' + targetCount) >= 0;

              if (trigger && ((isAlreadyImage && ratioMatches && countMatches) || (isAlreadyVideo && ratioMatches && countMatches))) {
                return { success: true, skipped: true, cost: (cost() || {}).cost };
              }

              var settings = pane() || document.querySelector('flow-prompt-box-settings');
              if (!settings && trigger) {
                trigger.click();
                settings = pane() || document.querySelector('flow-prompt-box-settings');
              }
              if (!settings) return { success: false, reason: 'Settings popover not found' };

              var modeRadios = Array.prototype.slice.call(settings.querySelectorAll("button[role='radio'], mat-button-toggle button"));
              if (isVideo) {
                var vBtn = modeRadios.find(function(b) { return (b.innerText || '').indexOf('Video') >= 0 || (b.innerHTML || '').indexOf('videocam') >= 0; });
                if (vBtn && vBtn.getAttribute('aria-checked') !== 'true') vBtn.click();
              } else {
                var iBtn = modeRadios.find(function(b) { return (b.innerText || '').indexOf('Image') >= 0 || (b.innerHTML || '').indexOf('image') >= 0; });
                if (iBtn && iBtn.getAttribute('aria-checked') !== 'true') iBtn.click();
              }

              if (targetRatio) {
                var ratioBtn = modeRadios.find(function(b) {
                  var t = (b.innerText || '') + ' ' + (b.getAttribute('aria-label') || '');
                  return t.indexOf(targetRatio) >= 0 || t.indexOf(cleanRatio) >= 0;
                });
                if (ratioBtn && ratioBtn.getAttribute('aria-checked') !== 'true') ratioBtn.click();
              }

              if (isVideo && targetDuration) {
                var durBtn = modeRadios.find(function(b) {
                  var t = (b.innerText || '') + ' ' + (b.getAttribute('aria-label') || '');
                  return t.indexOf(targetDuration + 's') >= 0;
                });
                if (durBtn && durBtn.getAttribute('aria-checked') !== 'true') durBtn.click();
              }

              var c = (cost() || {}).cost;
              escape();
              return { success: true, skipped: false, cost: c };
            }

            function openAddMenu() {
              if (picker()) return { ok: true, open: true };
              var root = promptRoot();
              var addBtn = root && Array.prototype.find.call(root.querySelectorAll("button[aria-label*='Add ingredients' i], button.add-menu-trigger, flow-add-menu button"), shown);
              return addBtn ? clickEl(addBtn) : { ok: false, error: 'add_menu_button_not_found' };
            }
            function isAddMenuOpen() {
              return { open: !!picker() };
            }
            function switchAddMenuTab(tabName) {
              var root = picker();
              if (!root) return { ok: false, error: 'picker_not_open' };
              var allTabs = Array.prototype.filter.call(root.querySelectorAll('[role="tab"]'), shown);
              var tabEl = allTabs.find(function(t) {
                var text = norm(t.innerText || t.textContent).toLowerCase(), name = tabName.toLowerCase();
                return text === name || text.endsWith(' ' + name);
              });
              if (tabEl && tabEl.getAttribute('aria-selected') === 'true') return { ok: true, alreadySelected: true };
              if (tabEl) return clickEl(tabEl);
              return { ok: false, error: 'tab_not_found' };
            }
            // Port of flow_mcp/service-worker.js: attachLibraryAssetsBatch (generation path).
            async function attachLibraryAssetBatch(targets, doClear, promptText, targetMediaId) {
              clearStuckLoader();
              const poll = (fn, timeout = 900, interval = 15) => new Promise(resolve => {
                const res = fn();
                if (res) return resolve(res);
                const start = performance.now();
                const id = setInterval(() => {
                  const res2 = fn();
                  if (res2 || performance.now() - start > timeout) {
                    clearInterval(id);
                    resolve(res2 || null);
                  }
                }, interval);
              });

              const getPromptChips = () => chips();

              // Clear stale/excess chips in prompt box if explicitly requested
              if (doClear || targets.includes(":clear_stale")) {
                clearChipsKick();
                await new Promise(r => setTimeout(r, 100));
              }

              const attached = [];
              const cleanTargets = targets
                .filter(t => t && t !== ":clear_stale" && t !== ":recent_images" && t !== ":latest_images")
                .map(t => String(t || "").replace(/^[@#]/, "").trim().toLowerCase());

              const findMenuPane = () => {
                const direct = document.querySelector("flow-add-menu-popover-content, flow-add-menu-side-nav");
                if (direct && shown(direct)) return direct.closest(".cdk-overlay-pane") || direct;
                const p = picker();
                if (p && shown(p)) return p;
                const panes = Array.from(document.querySelectorAll(".cdk-overlay-pane"));
                return panes.find(pane => shown(pane) && !pane.querySelector("flow-prompt-box-settings") && pane.querySelector("button.asset-item, flow-character-tile, [data-character-name], [role='tab'], [role='option'], [role='menuitem']")) || null;
              };

              // Helper to open Add ingredients / Add media menu
              const ensureMenuOpen = async () => {
                if (findMenuPane()) return true;

                const backdrop = document.querySelector(".cdk-overlay-backdrop");
                if (backdrop) {
                  clickEl(backdrop);
                  await new Promise(r => setTimeout(r, 120));
                }

                const root = promptRoot() || document;
                const addBtn = root.querySelector("button.add-menu-trigger, button[aria-label*='Add ingredients' i], flow-add-menu button")
                  || document.querySelector("flow-prompt-box button.add-menu-trigger, flow-base-prompt-box button.add-menu-trigger, button.add-menu-trigger, button[aria-label*='Add ingredients' i], flow-add-menu button");
                if (addBtn) {
                  clickEl(addBtn);
                  await poll(() => findMenuPane(), 1200, 15);
                }
                return !!findMenuPane();
              };

              if (!(await ensureMenuOpen())) {
                return { success: false, reason: "Could not open Add ingredients/media menu" };
              }

              // Helper to switch tabs inside Dec 2026 Add popover/menu
              const switchTab = async (tabName) => {
                const menuPane = findMenuPane() || document;
                const tabs = Array.from(menuPane.querySelectorAll("mat-list-item[role='tab'], [role='tab'], button[role='tab'], flow-add-menu-side-nav button, .cdk-overlay-pane [role='tab']"));
                const want = tabName.toLowerCase();
                const tabEl = tabs.find(t => shown(t) && cleanTextWithoutIcons(t).toLowerCase().includes(want));
                if (tabEl) {
                  clickEl(tabEl);
                  await new Promise(r => setTimeout(r, 90));
                  return true;
                }
                return false;
              };

              const ITEM_SEL = "flow-character-tile, [data-character-name], button.asset-item, flow-menu-item, [role='option'], [role='menuitem'], .cdk-overlay-pane button, .cdk-overlay-pane [role='button']";

              // Helper to find match across data-character-name, visible text (without mat-icon), aria-label, alt, title
              const findMatch = (targetName) => {
                const menuPane = findMenuPane() || document;
                const btns = Array.from(menuPane.querySelectorAll(ITEM_SEL)).filter(el => {
                  if (!shown(el) || disabled(el)) return false;
                  const role = el.getAttribute("role") || "";
                  if (role === "tab") return false;
                  return true;
                });
                const cleanMediaId = targetMediaId && !String(targetMediaId).startsWith("char:") ? String(targetMediaId) : "";
                if (cleanMediaId) {
                  const byId = btns.find(b => b.outerHTML.includes(cleanMediaId) || mediaIdOf(b) === cleanMediaId);
                  if (byId) return byId;
                }
                const clean = String(targetName || "").replace(/^[:#@]/, "").replace(/^char:/, "").toLowerCase().trim();
                const cleanSpaced = clean.replace(/[_-]+/g, " ").trim();
                const cleanSlug = clean.replace(/[\s-]+/g, "_").trim();
                const normName = (s) => cleanTextWithoutIcons(s).toLowerCase().split("\n")[0].replace(/\.(png|jpe?g|webp)$/i, "").replace(/^[@#]/, "").trim();

                // Priority 1: Exact name/title/data-character-name match
                let match = btns.find(b => {
                  const attr = (b.getAttribute("data-character-name") || "").toLowerCase().replace(/^[@#]/, "").trim();
                  const title = normName(b);
                  const aria = (b.getAttribute("aria-label") || "").toLowerCase().replace(/^[@#]/, "").trim();
                  return [attr, title, aria].some(v => v && (v === clean || v === cleanSpaced || v === cleanSlug));
                });
                if (match) return match;

                // Priority 2: Word boundary / inclusion without icon noise
                return btns.find(b => {
                  const txt = cleanTextWithoutIcons(b).toLowerCase();
                  const attr = (b.getAttribute("data-character-name") || "").toLowerCase();
                  const aria = (b.getAttribute("aria-label") || "").toLowerCase();
                  const alt = (b.querySelector("img")?.getAttribute("alt") || "").toLowerCase();
                  const title = (b.getAttribute("title") || "").toLowerCase();
                  const all = `${attr} ${txt} ${aria} ${alt} ${title}`;
                  return all.includes(clean) || all.includes(cleanSpaced) || all.includes(cleanSlug);
                });
              };

              // Pass 1: Attach all specific character / vehicle / prop handles first
              for (const targetName of cleanTargets) {
                if (!targetName) continue;
                if (getPromptChips().length >= 5) break;

                const tabNames = ["Characters", "Avatars", "All", "Images", "Uploads", "Style", "Voices", "Videos"];
                let hitMatch = false;
                // First try current visible view before cycling tabs (avoids unnecessary clicks)
                if (await ensureMenuOpen()) {
                  const immediate = findMatch(targetName);
                  if (immediate) {
                    const prevLen = getPromptChips().length;
                    clickEl(immediate);
                    await new Promise(r => setTimeout(r, 90));
                    const addPromptBtn = Array.from(document.querySelectorAll("button")).find(b => shown(b) && (cleanTextWithoutIcons(b) || "").includes("Add to prompt") && !disabled(b));
                    if (addPromptBtn) clickEl(addPromptBtn);
                    await poll(() => getPromptChips().length > prevLen, 600, 15);
                    attached.push(targetName);
                    hitMatch = true;
                  }
                }
                if (hitMatch) continue;

                for (const tabName of tabNames) {
                  if (getPromptChips().length >= 5) break;
                  if (!(await ensureMenuOpen())) break;
                  const switched = await switchTab(tabName);
                  if (!switched && tabName !== "All") continue;

                  const match = findMatch(targetName);
                  if (match) {
                    const prevLen = getPromptChips().length;
                    clickEl(match);
                    await new Promise(r => setTimeout(r, 90));
                    const addPromptBtn = Array.from(document.querySelectorAll("button")).find(b => shown(b) && (cleanTextWithoutIcons(b) || "").includes("Add to prompt") && !disabled(b));
                    if (addPromptBtn) clickEl(addPromptBtn);

                    await poll(() => getPromptChips().length > prevLen, 600, 15);
                    attached.push(targetName);
                    break;
                  }
                }
              }

              // Pass 2: Targeted Scene-Specific Image Matching (Zero Dummy Padding)
              if (promptText && getPromptChips().length < 5) {
                const stopwords = new Set([
                  "with", "from", "that", "this", "they", "into", "their", "have", "been",
                  "paper", "cutout", "halftone", "cinematic", "lighting", "style", "animation",
                  "stop-motion", "documentary", "tactile", "textures", "jitter", "volumetric",
                  "wide", "shot", "camera", "dolly", "zoom", "angle", "tracking"
                ]);
                const promptWords = String(promptText).toLowerCase()
                  .replace(/[^a-z0-9_\-#]/g, " ")
                  .split(/\s+/)
                  .filter(w => w.length >= 4 && !stopwords.has(w));

                const sceneTags = (String(promptText).match(/(#[a-zA-Z0-9_\-]+)/g) || [])
                  .map(t => t.replace(/^#/, "").toLowerCase());

                if (await ensureMenuOpen()) {
                  await switchTab("Images");
                  const menuPane = findMenuPane() || document;
                  const imgBtns = Array.from(menuPane.querySelectorAll("button.asset-item, flow-character-tile, .cdk-overlay-pane button"))
                    .filter(b => shown(b) && b.querySelector("img") && !disabled(b));

                  for (const imgBtn of imgBtns) {
                    if (getPromptChips().length >= 5) break;
                    const txt = cleanTextWithoutIcons(imgBtn).toLowerCase();
                    const aria = (imgBtn.getAttribute("aria-label") || "").toLowerCase();
                    const alt = (imgBtn.querySelector("img")?.getAttribute("alt") || "").toLowerCase();
                    const fullInfo = `${txt} ${aria} ${alt}`;

                    const matchesTag = sceneTags.some(tag => tag.length >= 3 && fullInfo.includes(tag));
                    const matchesWord = promptWords.filter(word => fullInfo.includes(word)).length >= 2;
                    if (!matchesTag && !matchesWord) continue;

                    const cleanTitle = txt.split("\n")[0].trim().toLowerCase();
                    if (attached.some(att => att.toLowerCase().includes(cleanTitle) || cleanTitle.includes(att.toLowerCase()))) continue;

                    if (!(await ensureMenuOpen())) break;
                    const prevLen = getPromptChips().length;
                    clickEl(imgBtn);
                    await new Promise(r => setTimeout(r, 90));

                    const addPromptBtn = Array.from(document.querySelectorAll("button")).find(b => shown(b) && (cleanTextWithoutIcons(b) || "").includes("Add to prompt") && !disabled(b));
                    if (addPromptBtn) clickEl(addPromptBtn);

                    await poll(() => getPromptChips().length > prevLen, 600, 15);
                    attached.push(cleanTitle);
                  }
                }
              }

              // Close backdrop cleanly
              closeSettings();

              const finalChips = getPromptChips().map(c => cleanTextWithoutIcons(c) || c.getAttribute("aria-label") || "");
              return {
                success: attached.length > 0 || finalChips.length > 0,
                attachedCount: attached.length,
                attached,
                chipsCount: finalChips.length,
                chips: finalChips
              };
            }

            // evaluateJavascript cannot await a Promise; keep the extension's result for Kotlin to collect.
            function attachStart(key, targetName, targetMediaId) {
              window.__agFlowRes[key] = { done: false };
              var beforeChips = chips();
              var beforeCount = beforeChips.length;
              attachLibraryAssetBatch([targetName.replace(/^@/, '').trim()], false, '', targetMediaId).then(function (value) {
                // Frame slots use Image ingredient buttons, outside the extension's ingredient-chip count.
                var afterChips = chips();
                var count = afterChips.length;
                if (count > beforeCount) {
                  value.success = true;
                  value.chipsCount = count;
                  if (targetMediaId && !String(targetMediaId).startsWith('char:')) {
                    var added = afterChips.filter(function (c) { return beforeChips.indexOf(c) < 0; });
                    var chipEl = added.length ? added[added.length - 1] : afterChips[afterChips.length - 1];
                    if (chipEl && !chipEl.getAttribute('data-media-id')) chipEl.setAttribute('data-media-id', targetMediaId);
                  }
                }
                window.__agFlowRes[key] = { done: true, value: value };
              }, function (error) {
                window.__agFlowRes[key] = { done: true, error: String(error) };
              });
              return { ok: true };
            }
            function clickAddToPrompt() {
              var root = picker();
              if (!root) return { ok: false, error: 'picker_not_open' };
              var btns = Array.prototype.filter.call(root.querySelectorAll('button'), shown);
              var addPromptBtn = btns.find(function(b) {
                return (b.matches('button.detail-add-to-prompt-btn') || /(^|\s)add to prompt\s*$/i.test(label(b))) && !disabled(b);
              });
              if (addPromptBtn) return clickEl(addPromptBtn);
              return { ok: false, error: 'button_not_found' };
            }
            function closeAddMenu() {
              if (!picker()) return { ok: true };
              var backdrop = Array.prototype.filter.call(document.querySelectorAll('.cdk-overlay-backdrop'), shown).pop();
              if (backdrop) clickEl(backdrop);
              escape();
              return { ok: true };
            }

            function clearPromptFast() {
              if (chipIds().length) return { ok: false };
              if (promptValue().value) setPrompt('');
              blurAll();
              return { ok: chipIds().length === 0 && promptValue().value === '' };
            }

            function fastInsertPrompt(text) {
              clearStuckLoader();
              // 3-tier instant text insertion: execCommand -> ClipboardEvent paste -> ProseMirror/textarea DOM fallback.
              var box = promptEl();
              if (!box) {
                var boxes = document.querySelectorAll("div.ProseMirror[contenteditable='true'], flow-rich-text-editor div[role='textbox'], [contenteditable='true'][role='textbox'], div[contenteditable='true'], textarea");
                for (var bi = 0; bi < boxes.length; bi++) {
                  if (shownEditor(boxes[bi]) && !isInAgentBox(boxes[bi])) { box = boxes[bi]; break; }
                }
              }
              if (!box) return { success: false, reason: 'Prompt box not found' };
              var want = normPrompt(text);
              var isSamePrompt = function () {
                var cur = normPrompt(box.tagName === 'TEXTAREA' ? box.value : (box.innerText || box.textContent));
                if (!want) return true;
                if (cur === want) return true;
                if (want.indexOf('@') >= 0) {
                  var cleanWant = want.replace(/@[A-Za-z0-9_.-]+/g, ' ').replace(/\s+/g, ' ').trim();
                  if (cleanWant.length >= 10 && cur.indexOf(cleanWant.slice(0, 24)) >= 0) return true;
                }
                return false;
              };
              try { box.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'instant' }); } catch (e) {}
              try { box.focus(); } catch (e) {}

              if (box.tagName === 'TEXTAREA' || box.tagName === 'INPUT') {
                var proto = box.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
                var desc = Object.getOwnPropertyDescriptor(proto, 'value');
                if (desc && desc.set) desc.set.call(box, String(text || ''));
                else box.value = String(text || '');
                box.dispatchEvent(new Event('input', { bubbles: true }));
                box.dispatchEvent(new Event('change', { bubbles: true }));
                return { success: isSamePrompt() };
              }

              // Tier 1: Selection + execCommand insertText (instantaneous)
              try {
                var range = document.createRange();
                range.selectNodeContents(box);
                var sel = window.getSelection();
                if (sel) { sel.removeAllRanges(); sel.addRange(range); }
                document.execCommand('selectAll', false, null);
                document.execCommand('delete', false, null);
                document.execCommand('insertText', false, String(text || ''));
                if (!isSamePrompt()) {
                  box.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: String(text || '') }));
                }
              } catch (e) {}

              if (!isSamePrompt() && typeof DataTransfer === 'function' && typeof ClipboardEvent === 'function') {
                // Tier 2: ClipboardEvent paste fallback (for ProseMirror)
                try {
                  var r2 = document.createRange();
                  r2.selectNodeContents(box);
                  var s2 = window.getSelection();
                  if (s2) { s2.removeAllRanges(); s2.addRange(r2); }
                  document.execCommand('delete', false, null);
                  var dt = new DataTransfer();
                  dt.setData('text/plain', String(text || ''));
                  box.dispatchEvent(new ClipboardEvent('paste', {
                    bubbles: true, cancelable: true, clipboardData: dt
                  }));
                  if (!isSamePrompt()) {
                    box.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertFromPaste', data: String(text || '') }));
                  }
                } catch (e) {}
              }

              if (!isSamePrompt()) {
                // Tier 3: Preserve ProseMirror paragraphs cleanly across lines + input/change events
                try {
                  while (box.firstChild) box.removeChild(box.firstChild);
                  String(text || '').split('\n').forEach(function (line) {
                    var p = document.createElement('p');
                    if (line) p.textContent = line;
                    else p.appendChild(document.createElement('br'));
                    box.appendChild(p);
                  });
                  box.dispatchEvent(new InputEvent('beforeinput', {
                    bubbles: true, cancelable: true, inputType: 'insertFromPaste', data: String(text || '')
                  }));
                  box.dispatchEvent(new InputEvent('input', {
                    bubbles: true, cancelable: true, inputType: 'insertFromPaste', data: String(text || '')
                  }));
                  box.dispatchEvent(new Event('change', { bubbles: true }));
                } catch (e) {}
              }

              // Close @-mention autocomplete listbox ONLY if open so it does not intercept clicks/Enter
              if (String(text || '').indexOf('@') >= 0) {
                var mentionList = document.querySelector(".cdk-overlay-pane [role='listbox'], [class*='mention-menu']");
                if (mentionList && shown(mentionList)) {
                  box.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', keyCode: 27, bubbles: true, cancelable: true }));
                }
              }
              return { success: isSamePrompt() };
            }

            function fastPrep(reqJson) {
              clearStuckLoader();
              var req = JSON.parse(reqJson);
              var curUi = ui();
              if (!curUi.projectId || (req.project_id && curUi.projectId !== req.project_id) ||
                  curUi.path !== '/project/' + curUi.projectId || curUi.agentOn ||
                  !curUi.settingsTrigger || !curUi.prompt || chipIds().length) {
                return { ok: false };
              }
              var subMode = req.video ? (req.start_frame || req.end_frame ? 'frames' : (req.references && req.references.length ? 'ingredients' : 'frames')) : 'image';
              var key = JSON.stringify([req.video, req.model, req.aspect, req.resolution, req.thinking_level || null, req.duration, req.count, subMode]);
              var cached = cachedSettings(key);
              if (!cached.matches) return { ok: false };
              if (req.budget && cached.cost != null && !req.dry_run && req.budget.used + cached.cost > req.budget.limit) {
                return { ok: false, error: 'Skipped: max_credits would be exceeded' };
              }
              if (!fastInsertPrompt(req.prompt).success) return { ok: false };
              return { ok: true, projectId: curUi.projectId, cost: cached.cost };
            }

            function uploadPrepareStart(key, name, mime, base64) {
              window.__agFlowRes[key] = { done: false };
              function finish(val, err) {
                window.__agFlowRes[key] = err ? { done: true, error: String(err) } : { done: true, value: val };
              }
              function findUpload() {
                var els = document.querySelectorAll('.sidebar-upload-btn,button[aria-label*="Upload" i],.cdk-overlay-pane button[role="menuitem"],.cdk-overlay-pane flow-menu-item button');
                for (var i = 0; i < els.length; i++) {
                  var el = els[i];
                  if (!shown(el)) continue;
                  var lblEl = el.querySelector('.label');
                  var t = cleanTextWithoutIcons(lblEl || el) || el.getAttribute('aria-label') || '';
                  if (el.classList.contains('sidebar-upload-btn') || /^upload(?: media| files)?$/i.test(t)) return el;
                }
                return null;
              }
              function switchPopoverOffCharacters() {
                var p = picker();
                if (!p) return false;
                var tabs = Array.prototype.filter.call(p.querySelectorAll('[role="tab"], mat-list-item[role="tab"], flow-add-menu-side-nav button'), shown);
                var target = tabs.find(function (t) { return /^(all|uploads)$/i.test(cleanTextWithoutIcons(t)); });
                if (target && target.getAttribute('aria-selected') !== 'true') {
                  clickEl(target);
                  return true;
                }
                return false;
              }
              function findAddBtn() {
                var a = document.querySelector('button[aria-label="Add media menu"]');
                if (a && shown(a)) return a;
                var root = promptRoot() || document;
                var list = root.querySelectorAll('button.add-menu-trigger,button[aria-label*="Add ingredients" i],flow-add-menu button');
                for (var i = 0; i < list.length; i++) if (shown(list[i])) return list[i];
                return null;
              }
              function tapRect(el) {
                var r = el.getBoundingClientRect(), v = window.visualViewport;
                var ox = v ? v.offsetLeft : 0, oy = v ? v.offsetTop : 0;
                var vw = v ? v.width : window.innerWidth, vh = v ? v.height : window.innerHeight;
                var cx = r.left + r.width / 2 - ox, cy = r.top + r.height / 2 - oy;
                return { x: Math.round(cx), y: Math.round(cy), fx: cx / vw, fy: cy / vh };
              }

              if (!findUpload()) {
                if (picker()) switchPopoverOffCharacters();
                if (!findUpload()) {
                  var add = findAddBtn();
                  if (!add) { finish(null, 'Flow Add ingredients button was not found'); return { ok: false }; }
                  clickEl(add);
                }
              }

              var switchedTab = false;
              var deadline1 = Date.now() + 6000;
              function waitUpload1() {
                var upload = findUpload();
                if (!upload && !switchedTab && picker()) {
                  switchedTab = switchPopoverOffCharacters();
                  upload = findUpload();
                }
                if (!upload) {
                  if (Date.now() < deadline1) return setTimeout(waitUpload1, 25);
                  return finish(null, 'Flow upload button did not become ready');
                }
                var before = new Set(document.querySelectorAll('input[type=file]'));
                var originalClick = HTMLInputElement.prototype.click;
                var capture = function () {
                  if (this.type === 'file') { window.__agFlowUploadInput = this; return; }
                  return originalClick.apply(this, arguments);
                };
                HTMLInputElement.prototype.click = capture;
                try { clickEl(upload); } catch (e) {}

                var deadlineInput = Date.now() + 450;
                function waitInput() {
                  var inputs = Array.prototype.slice.call(document.querySelectorAll('input[type=file]'));
                  var input = window.__agFlowUploadInput || inputs.find(function (el) { return !before.has(el); }) || inputs[inputs.length - 1];
                  if (input) {
                    if (HTMLInputElement.prototype.click === capture) HTMLInputElement.prototype.click = originalClick;
                    window.__agFlowUploadInput = input;
                    if (!base64) return finish({ injected: false });
                    try {
                      var bin = atob(base64), len = bin.length, bytes = new Uint8Array(len);
                      for (var k = 0; k < len; k++) bytes[k] = bin.charCodeAt(k);
                      var transfer = new DataTransfer();
                      transfer.items.add(new File([bytes], name, { type: mime }));
                      input.files = transfer.files;
                      input.dispatchEvent(new Event('change', { bubbles: true }));
                      return finish({ injected: true });
                    } catch (err) {
                      return finish({ injected: false, reason: err.message });
                    }
                  }
                  if (Date.now() < deadlineInput) return setTimeout(waitInput, 25);
                  if (HTMLInputElement.prototype.click === capture) HTMLInputElement.prototype.click = originalClick;
                  escape();
                  var add2 = findAddBtn();
                  if (add2) clickEl(add2);
                  var deadline2 = Date.now() + 4000;
                  function waitUpload2() {
                    var up2 = findUpload();
                    if (up2) return finish({ injected: false, tap: tapRect(up2) });
                    if (Date.now() < deadline2) return setTimeout(waitUpload2, 25);
                    return finish(null, 'Flow upload button is not ready for trusted file selection');
                  }
                  setTimeout(waitUpload2, 25);
                }
                setTimeout(waitInput, 20);
              }
              setTimeout(waitUpload1, 15);
              return { ok: true };
            }

            // ---------- RPC (batchexecute) ----------
            function parseBatch(text, id) {
              var lines = String(text || '').split('\n');
              for (var i = 0; i < lines.length; i++) {
                if (lines[i].charAt(0) !== '[') continue;
                try {
                  var arr = JSON.parse(lines[i]);
                  for (var j = 0; j < arr.length; j++) {
                    var e = arr[j];
                    if (e && e[0] === 'wrb.fr' && e[1] === id) {
                      return e[2] ? { value: JSON.parse(e[2]) } : { error: 'Flow returned error ' + JSON.stringify(e[5]) };
                    }
                  }
                } catch (err) {}
              }
              return null;
            }
            function rpc(id, args) {
              var w = window.WIZ_global_data;
              if (!w || !w.SNlM0e) return Promise.reject(new Error('Flow page is not ready (no WIZ_global_data)'));
              var q = new URLSearchParams({ rpcids: id, 'source-path': location.pathname, bl: w.cfb2h, 'f.sid': w.FdrFJe,
                hl: 'en', _reqid: String(100000 + Math.floor(Math.random() * 900000)), rt: 'c' });
              var body = new URLSearchParams({ 'f.req': JSON.stringify([[[id, JSON.stringify(args), null, 'generic']]]), at: w.SNlM0e });
              return fetch('/_/AiSandboxAngularFrontend/data/batchexecute?' + q, {
                method: 'POST', credentials: 'include', body: body,
                headers: { 'content-type': 'application/x-www-form-urlencoded;charset=UTF-8', 'x-same-domain': '1' }
              }).then(function (r) {
                return r.text().then(function (t) {
                  var res = parseBatch(t, id);
                  if (!res) throw new Error('No response for ' + id + ' (HTTP ' + r.status + ')');
                  if (res.error) throw new Error(res.error);
                  return res.value;
                });
              });
            }

            function at(x, path) {
              for (var i = 0; i < path.length; i++) { if (!Array.isArray(x)) return undefined; x = x[path[i]]; }
              return x;
            }
            function str(x) { return typeof x === 'string' ? x : null; }
            function flowUrl(x) { return typeof x === 'string' && x.indexOf('https://flow-content.google/') === 0 ? x : null; }
            function findUrl(x, depth) {
              if (x == null || depth > 10) return null;
              if (typeof x === 'string') return flowUrl(x);
              if (Array.isArray(x)) {
                for (var i = 0; i < x.length; i++) { var r = findUrl(x[i], depth + 1); if (r) return r; }
              }
              return null;
            }
            function mediaRecord(d) {
              var meta = at(d, [5]) || [];
              var video = flowUrl(at(d, [7, 0, 8]));
              var image = flowUrl(meta[10]);
              return {
                mediaId: str(at(d, [0])), projectId: str(at(d, [1])), workflowId: str(at(d, [2])),
                type: video || at(d, [7]) || /abra|veo|omni|macaron/i.test(str(at(meta, [6, 1, 0, 0])) || '') ? 'video' : 'image',
                url: video || image || findUrl(d, 0), thumbnail: video ? image : null,
                modelKey: str(at(meta, [6, 1, 0, 0])),
                status: at(meta, [8, 0]) === undefined ? null : at(meta, [8, 0]),
                title: str(meta[1]) || '', prompt: (str(meta[12]) || '').slice(0, 300),
                w: at(d, [6, 2, 0]) || 0, h: at(d, [6, 2, 1]) || 0
              };
            }
            var POST = {
              credits: function (d) { return { credits: at(d, [0]) }; },
              models: function (d) {
                function names(list) { return (Array.isArray(list) ? list : []).map(function (f) { return str(at(f, [0])); }).filter(Boolean); }
                return { image: names(at(d, [0, 5])), video: names(at(d, [0, 4])) };
              },
              projects: function (d) {
                return (at(d, [0]) || []).map(function (p) {
                  return { projectId: at(p, [0]), title: at(p, [1, 0]) || '', created: at(p, [1, 2, 0]) || null };
                });
              },
              contents: function (d) {
                var wfs = {};
                (at(d, [1]) || []).forEach(function (w) {
                  var id = str(at(w, [0]));
                  if (id) wfs[id] = { title: str(at(w, [3, 0])) || '', archived: at(w, [3, 2]) === true };
                });
                return (at(d, [2]) || []).map(function (it) {
                  var meta = at(it, [5]) || [];
                  var status = at(meta, [8, 0]);
                  var key = str(at(meta, [6, 1, 0, 0])) || '';
                  var wf = wfs[str(at(it, [2])) || ''] || {};
                  return {
                    mediaId: at(it, [0]), workflowId: str(at(it, [2])),
                    type: at(it, [7]) || /abra|veo|omni|macaron/i.test(key) ? 'video' : 'image',
                    title: wf.title || str(meta[1]) || '', trashed: !!wf.archived, modelKey: key || null,
                    prompt: (str(meta[12]) || '').slice(0, 300) || undefined, created: at(meta, [0, 0]) || null,
                    pending: status === 2 || status === 6,
                    w: at(it, [6, 2, 0]) || 0, h: at(it, [6, 2, 1]) || 0
                  };
                });
              },
              created: function (d) { return { projectId: str(at(d, [0])), title: at(d, [1, 0]) || '' }; },
              renamed: function (d) { return { title: at(d, [0]) || '' }; },
              media: mediaRecord,
              videoStatus: function (d) {
                return (at(d, [2]) || []).map(function (rec) {
                  return {
                    mediaId: str(at(rec, [0])),
                    status: at(rec, [5, 8, 0]),
                    error: str(at(rec, [5, 8, 1])) || str(at(rec, [5, 8, 2])) || str(at(rec, [5, 9])) || null
                  };
                });
              },
              concatStart: function (d) { return { job: str(at(d, [1, 0, 0])) }; },
              concatStatus: function (d, key) { var b = str(at(d, [4])); return { state: at(d, [0]), len: b ? stash(key, b) : 0, key: key }; },
              gif: function (d, key) { var b = str(at(d, [0])); return { len: b ? stash(key, b) : 0, key: key }; },
              scene: function (d) { return { sceneId: str(at(d, [0, 0])), name: str(at(d, [0, 1])) || '' }; },
              ok: function () { return { ok: true }; }
            };
            // Large base64 results (combined MP4, GIF) stay in the page and are read in chunks
            function stash(key, b64) {
              window.__agFlowBlob = window.__agFlowBlob || {};
              window.__agFlowBlob[key] = b64;
              return b64.length;
            }
            function blobChunk(key, start, len) { var b = (window.__agFlowBlob || {})[key]; return b ? b.substr(start, len) : ''; }
            function blobDrop(key) { if (window.__agFlowBlob) delete window.__agFlowBlob[key]; return { ok: true }; }

            // Async results are kept here until Kotlin collects them (evaluateJavascript cannot await)
            window.__agFlowRes = window.__agFlowRes || {};
            function rpcStart(key, id, argsJson, post) {
              var res = window.__agFlowRes;
              res[key] = { done: false };
              rpc(id, JSON.parse(argsJson)).then(function (v) {
                res[key] = { done: true, value: post && POST[post] ? POST[post](v, key) : v };
              }, function (e) {
                res[key] = { done: true, error: String((e && e.message) || e) };
              });
              return { ok: true };
            }
            function result(key) {
              var r = window.__agFlowRes[key];
              if (!r) return { done: true, error: 'unknown request' };
              if (r.done) delete window.__agFlowRes[key];
              return r;
            }

            // ---------- Send Guard ----------
            // An expectation is armed right before "Start generation" is tapped; the next generate request is
            // validated against it and blocked (never sent to Google, no credits) if anything differs.
            function expect(json) { window.__agFlowExpect = JSON.parse(json); watch(); return { ok: true }; }
            function clearExpect() { window.__agFlowExpect = null; return { ok: true }; }
            function sameList(a, b) { return JSON.stringify(a || []) === JSON.stringify(b || []); }
            function modelKeyMatches(actualKey, expectedKey) {
              if (!expectedKey) return true;
              if (actualKey === expectedKey) return true;
              // Nano Banana 3 (Dec 15 2026) supports Thinking level Low / Medium / High -> accept any BELUGA_THINKING* / BANANA_3* key when Nano Banana 3 is requested.
              if (/^BELUGA_THINKING/i.test(expectedKey) && (/^BELUGA_THINKING/i.test(actualKey) || /^BANANA_3/i.test(actualKey))) return true;
              return false;
            }
            function validate(rpc, a, exp, isDynamic) {
              var p = [];
              if (!a) return ['Could not decode the outgoing request; stopped before sending'];
              if (isDynamic) return p;
              if ((exp.rpcs || []).indexOf(rpc) < 0) return ['wrong request kind ' + rpc + ' (expected ' + (exp.rpcs || []).join('/') + ')'];
              if (rpc === UPSCALE_RPC) {
                if (a[0] !== exp.mediaId) p.push('upscale media ' + a[0] + ' != ' + exp.mediaId);
                return p;
              }
              if (rpc === EXTEND_RPC || rpc === UPSCALE_VIDEO_RPC) {
                if (JSON.stringify(a).indexOf(exp.mediaId) < 0) p.push('request does not reference ' + exp.mediaId);
                return p;
              }
              if (rpc === EDIT_RPC) {
                var ed = at(a, [0]) || [];
                if (JSON.stringify(ed).indexOf(exp.mediaId) < 0) p.push('edit request does not reference ' + exp.mediaId);
                return p;
              }
              var isImage = rpc === IMAGE_RPC, isRefs = rpc === REFS_RPC;
              var entries = isImage ? at(a, [1]) : at(a, [0]);
              if (!Array.isArray(entries) || !entries.length) return ['request has no entries'];
              if (exp.count && entries.length !== exp.count) p.push('count ' + entries.length + ' != ' + exp.count);
              entries.forEach(function (e) {
                var key = String(isImage ? e[5] : isRefs ? e[2] : e[1]);
                var aspect = isImage ? e[4] : isRefs ? e[3] : e[2];
                if (exp.modelKey && !modelKeyMatches(key, exp.modelKey)) p.push('model ' + key + ' != ' + exp.modelKey);
                (exp.keyMust || []).forEach(function (re) { if (!new RegExp(re).test(key)) p.push('model key ' + key + ' does not match ' + re); });
                (exp.keyMustNot || []).forEach(function (re) { if (new RegExp(re).test(key)) p.push('model key ' + key + ' must not match ' + re); });
                if (exp.aspect != null && aspect !== exp.aspect) p.push('aspect ' + aspect + ' != ' + exp.aspect);
                if (isImage || isRefs) {
                  var refs = isImage ? (e[2] || []).map(function (r) { return r && r[0]; }) : (e[1] || []).map(function (r) { return r && r[1]; });
                  var expRefs = exp.refs || [];
                  var allMediaIds = expRefs.every(function (x) { return /^[a-zA-Z0-9_-]{20,}$/.test(String(x || '')); });
                  if (allMediaIds) {
                    if (!sameList(refs, expRefs)) p.push('reference ids ' + JSON.stringify(refs) + ' != ' + JSON.stringify(expRefs));
                  } else if (refs.length < expRefs.length) {
                    p.push('reference count ' + refs.length + ' < ' + expRefs.length);
                  }
                }
                if (isImage && exp.workflowId && at(e, [7, 4]) !== exp.workflowId) p.push('edit targets workflow ' + at(e, [7, 4]) + ' != ' + exp.workflowId);
                if (exp.start != null && at(e, [4, 1]) !== exp.start) p.push('start frame ' + at(e, [4, 1]) + ' != ' + exp.start);
                if (exp.end != null && at(e, [5, 1]) !== exp.end) p.push('end frame ' + at(e, [5, 1]) + ' != ' + exp.end);
              });
              return p.filter(function (x, i) { return p.indexOf(x) === i; });
            }

            // ---------- capture of the page's own generate request + response ----------
            // Upgradeable hook so newer page-helpers versions replace start/finish without double-wrapping fetch/XHR.
            function watch() {
              window.__agFlowCap = window.__agFlowCap || [];
              window.__agFlowCapN = window.__agFlowCapN || 0;
              window.__agFlowAllRpcs = window.__agFlowAllRpcs || [];

              function decodeFreq(reqBody, targetId) {
                try {
                  var rawReq = (reqBody && typeof reqBody.get === 'function') ? reqBody.get('f.req') : (typeof reqBody === 'string' ? new URLSearchParams(reqBody).get('f.req') : null);
                  if (!rawReq) return null;
                  var outer = JSON.parse(rawReq);
                  var batch = Array.isArray(outer) && Array.isArray(outer[0]) ? outer[0] : [];
                  for (var i = 0; i < batch.length; i++) {
                    if (batch[i] && (!targetId || batch[i][0] === targetId) && typeof batch[i][1] === 'string') {
                      return { id: batch[i][0], args: JSON.parse(batch[i][1]) };
                    }
                  }
                  if (batch[0] && typeof batch[0][1] === 'string') return { id: batch[0][0], args: JSON.parse(batch[0][1]) };
                } catch (e) {}
                return null;
              }

              function startImpl(url, reqBody) {
                try {
                  var u = new URL(url, location.href);
                  if (u.pathname.indexOf('batchexecute') < 0) return null;
                  var rpcList = (u.searchParams.get('rpcids') || '').split(',').filter(Boolean);
                  var rpcRec = { at: Date.now(), rpcids: rpcList, path: u.pathname, status: 0 };
                  window.__agFlowAllRpcs.push(rpcRec);
                  if (window.__agFlowAllRpcs.length > 40) window.__agFlowAllRpcs.shift();

                  var id = rpcList.filter(function (r) {
                    return GEN_RPCS.indexOf(r) >= 0 || r === UPLOAD_RPC;
                  })[0];
                  var isDynamic = false;
                  var decoded = null;
                  var exp = window.__agFlowExpect;

                  if (!id && exp) {
                    // Auto-detect rotated generation RPCs when expectation is armed right before Submit.
                    var unknownIds = rpcList.filter(function (r) { return READ_ONLY_RPCS.indexOf(r) < 0 && r !== UPLOAD_RPC; });
                    for (var uiIdx = 0; uiIdx < unknownIds.length; uiIdx++) {
                      var candId = unknownIds[uiIdx];
                      var dec = decodeFreq(reqBody, candId);
                      if (!dec || !dec.args) continue;
                      var flat = JSON.stringify(dec.args);
                      var hasPrompt = exp.promptHead && exp.promptHead.length >= 4 && flat.toLowerCase().indexOf(exp.promptHead.toLowerCase()) >= 0;
                      var hasModel = /BELUGA|BANANA|GEM_PIX|HARBOR_SEAL|NARWHAL|IMAGEN|VEO_3|ABRA_|OMNI_|MACARON/i.test(flat);
                      if (hasPrompt || hasModel) {
                        id = candId;
                        decoded = dec;
                        isDynamic = true;
                        break;
                      }
                    }
                  }
                  if (!id) return { __rpcRec: rpcRec };

                  var args = decoded ? decoded.args : ((decodeFreq(reqBody, id) || {}).args || null);
                  window.__agFlowCapN++;
                  var entry = {
                    n: window.__agFlowCapN, rpc: id, args: args, dynamicRpc: isDynamic,
                    isImage: id === IMAGE_RPC || (isDynamic && !exp?.isVideo),
                    done: false, status: 0, body: '', __rpcRec: rpcRec
                  };
                  if (exp && id !== UPLOAD_RPC) {
                    if (!exp.dryRun) window.__agFlowExpect = null;
                    var problems = validate(id, args, exp, isDynamic);
                    if (exp.dryRun) problems = ['dry-run'].concat(problems);
                    entry.guarded = true;
                    if (problems.length) {
                      entry.blocked = true;
                      entry.problems = problems;
                      entry.done = true;
                    }
                  }
                  window.__agFlowCap.push(entry);
                  if (window.__agFlowCap.length > 80) window.__agFlowCap.shift();
                  return entry;
                } catch (e) { return null; }
              }
              function finishImpl(entry, status, body) {
                if (!entry) return;
                if (entry.__rpcRec) entry.__rpcRec.status = status;
                if (entry.n == null) return;
                entry.status = status;
                entry.body = String(body || '');
                entry.done = true;
              }
              window.__agFlowWatchHook = { start: startImpl, finish: finishImpl };

              if (window.__agFlowCapOn) return;
              window.__agFlowCapOn = true;

              var oo = XMLHttpRequest.prototype.open, os = XMLHttpRequest.prototype.send;
              XMLHttpRequest.prototype.open = function (m, u) { this.__agU = u; return oo.apply(this, arguments); };
              XMLHttpRequest.prototype.send = function (b) {
                var x = this, hook = window.__agFlowWatchHook;
                var entry = hook ? hook.start(x.__agU, b) : null;
                if (entry && entry.blocked) {
                  oo.call(x, 'POST', '/_/AiSandboxAngularFrontend/data/agBlocked', true);
                  return os.call(x, '');
                }
                if (entry) {
                  x.addEventListener('loadend', function () {
                    var body = '';
                    try { if (x.responseType === '' || x.responseType === 'text') body = x.responseText; } catch (e) {}
                    var h = window.__agFlowWatchHook;
                    if (h) h.finish(entry, x.status, body);
                  });
                }
                return os.apply(this, arguments);
              };
              var of = window.fetch;
              window.fetch = async function (input, init) {
                var url = typeof input === 'string' ? input : (input && input.url) || '';
                var body = init && init.body;
                if (url.indexOf('batchexecute') >= 0 && body == null && input && typeof input.clone === 'function') {
                  body = await input.clone().text();
                }
                var hook = window.__agFlowWatchHook;
                var entry = (url.indexOf('batchexecute') >= 0 && hook) ? hook.start(url, body) : null;
                if (entry && entry.blocked) throw new TypeError('Blocked by AntiGem send guard');
                var p = of.apply(window, arguments);
                if (entry) {
                  p.then(function (res) {
                    res.clone().text().then(function (t) { var h = window.__agFlowWatchHook; if (h) h.finish(entry, res.status, t); }, function () { var h = window.__agFlowWatchHook; if (h) h.finish(entry, res.status, ''); });
                  }, function () { var h = window.__agFlowWatchHook; if (h) h.finish(entry, 0, ''); });
                }
                return p;
              };
            }
            // Long strings (reCAPTCHA token, file bytes) are never handed out
            function redact(x, depth) {
              if (typeof x === 'string') return x.length > 600 ? '[' + x.length + ' chars redacted]' : x;
              if (Array.isArray(x) && depth < 12) return x.map(function (v) { return redact(v, depth + 1); });
              return x;
            }
            function capMark() { watch(); return { n: window.__agFlowCapN || 0 }; }
            function entryOf(seq) {
              var list = window.__agFlowCap || [];
              for (var i = 0; i < list.length; i++) if (list[i].n === seq) return list[i];
              return null;
            }
            // First generate request sent after mark n (ours, since submits are serialized) — what the page actually sent
            function capSent(n) {
              var list = window.__agFlowCap || [];
              for (var i = 0; i < list.length; i++) {
                var c = list[i];
                if (c.n <= n || c.rpc === UPLOAD_RPC) continue;
                var a = c.args;
                var sent = c.rpc === IMAGE_RPC
                  ? { count: (at(a, [1]) || []).length, modelKey: str(at(a, [1, 0, 5])), aspect: at(a, [1, 0, 4]), refs: (at(a, [1, 0, 2]) || []).length }
                  : c.rpc === REFS_RPC
                    ? { count: (at(a, [0]) || []).length, modelKey: str(at(a, [0, 0, 2])), aspect: at(a, [0, 0, 3]), refs: (at(a, [0, 0, 1]) || []).length }
                    : { count: (at(a, [0]) || []).length, modelKey: str(at(a, [0, 0, 1])), aspect: at(a, [0, 0, 2]) };
                if (c.problems && c.problems[0] === 'dry-run') sent.args = redact(a, 0);
                return { found: true, seq: c.n, rpc: c.rpc, sent: sent, guarded: !!c.guarded, blocked: !!c.blocked, problems: c.problems || [] };
              }
              return { found: false };
            }
            // The reply to request [seq]; lost: true when the page navigated and the entry is gone
            function capResult(seq) {
              var c = entryOf(seq);
              if (!c) return { found: false, lost: true };
              if (!c.done) return { found: true, done: false };
              var out = { found: true, done: true, rpc: c.rpc, status: c.status };
              var parsed = parseBatch(c.body, c.rpc);
              if (!parsed) { out.error = 'Flow generate request failed (HTTP ' + c.status + ')'; return out; }
              if (parsed.error) { out.error = parsed.error; return out; }
              var R = parsed.value;
              if (c.rpc === UPSCALE_RPC) {
                out.mediaId = str(at(R, [0, 0]));
                return out;
              }
              if (c.rpc === IMAGE_RPC || (c.dynamicRpc && c.isImage)) {
                out.images = (at(R, [0]) || []).map(function (it, idx) {
                  var url = flowUrl(at(it, [6, 0, 13])) || findUrl(it, 0);
                  var id = str(at(it, [0]));
                  if (!id && url) { var m = /\/image\/([^?\/#]+)/.exec(url); id = m ? m[1] : null; }
                  return { mediaId: id, url: url, title: str(at(R, [1, idx, 3, 0])) || '', w: at(it, [6, 2, 0]) || 0, h: at(it, [6, 2, 1]) || 0 };
                }).filter(function (r) { return r.mediaId; });
                if (!out.images.length && c.dynamicRpc) {
                  var seenUrls = {};
                  (function walk(x, d) {
                    if (x == null || d > 12) return;
                    if (typeof x === 'string') {
                      var u = flowUrl(x);
                      if (u && !seenUrls[u]) {
                        seenUrls[u] = true;
                        var mm = /\/(?:image|media)\/([^?\/#]+)/.exec(u);
                        if (mm) out.images.push({ mediaId: mm[1], url: u, title: '', w: 0, h: 0 });
                      }
                    } else if (Array.isArray(x)) {
                      for (var wi = 0; wi < x.length; wi++) walk(x[wi], d + 1);
                    }
                  })(R, 0);
                }
              } else {
                var ids = (at(R, [3]) || []).map(function (m) { return str(at(m, [0])); }).filter(Boolean);
                if (!ids.length) ids = (at(R, [2]) || []).map(function (w) { return str(at(w, [3, 4])); }).filter(Boolean);
                out.mediaIds = ids;
                out.creditsLeft = at(R, [1]);
              }
              return out;
            }
            function tileStats() {
              var all = document.querySelectorAll('flow-grid-tile-container, flow-tile-container, flow-media-tile, flow-video-tile, flow-image-tile');
              var gen = 0;
              for (var i = 0; i < all.length; i++) {
                var t = all[i].innerText || '';
                if (/(?:^|\s)(?:[0-9]|[1-9][0-9])%|generating|rendering|queued|starting|preparing|in queue/i.test(t) ||
                    all[i].querySelector('mat-progress-bar, mat-spinner, [role="progressbar"], .progress-bar, .generating')) {
                  gen++;
                }
              }
              return { total: all.length, generating: gen };
            }
            function recentRpcs(sinceAt) {
              var list = window.__agFlowAllRpcs || [];
              return sinceAt ? list.filter(function (r) { return r.at >= sinceAt; }) : list.slice(-15);
            }
            function uiDiagnostics() {
              clearStuckLoader();
              var path = location.pathname || '';
              var pageView = /\/character(\/|$)/i.test(path) ? 'character_studio'
                : /\/edit(\/|$)/i.test(path) ? 'asset_editor'
                : /\/tools(\/|$)/i.test(path) ? 'tools_view'
                : /\/trash(\/|$)/i.test(path) ? 'trash_view'
                : /\/project\/[^/]+/i.test(path) ? 'project_canvas'
                : 'home_or_projects';
              var st = agentState();
              var sub = submitInfo();
              var addMedia = document.querySelector('button[aria-label="Add media menu"]');
              var charFilter = document.querySelector('flow-media-filter-bar button[aria-label="Characters"]');
              var trig = byAria('Settings trigger');
              var lp = document.querySelector('flow-loading-page');
              return {
                page_view: pageView,
                mode: st.on ? 'agent' : 'standard',
                url: location.href,
                project_id: (/\/project\/([^/?#]+)/i.exec(path) || [])[1] || null,
                settings_summary: trig ? norm(trig.innerText || trig.textContent) : null,
                prompt_ready: !!promptEl(),
                prompt_len: promptValue().value.length,
                submit: sub,
                agent: st,
                character_studio_entry: {
                  add_media_menu_visible: !!(addMedia && shown(addMedia)),
                  characters_filter_visible: !!(charFilter && shown(charFilter)),
                  direct_route: (/\/project\/([^/?#]+)/i.exec(path) || [])[1] ? ('/project/' + (/\/project\/([^/?#]+)/i.exec(path))[1] + '/character') : null
                },
                tiles: tileStats(),
                stuck_loader_overlay: !!(lp && shown(lp)),
                recent_rpcs: recentRpcs(Date.now() - 30000).slice(-10)
              };
            }

            function uploadsAfter(n) {
              var ids = [], errors = [];
              (window.__agFlowCap || []).forEach(function (c) {
                if (c.n <= n || c.rpc !== UPLOAD_RPC || !c.done) return;
                var parsed = parseBatch(c.body, c.rpc);
                if (!parsed) errors.push('upload failed (HTTP ' + c.status + ')');
                else if (parsed.error) errors.push(parsed.error);
                else { var id = str(at(parsed.value, [0, 0])); if (id) ids.push(id); }
              });
              return { ids: ids, errors: errors };
            }

            return {
              viewportProfile: function () {
                var w = window.innerWidth || document.documentElement.clientWidth || 0;
                var h = window.innerHeight || document.documentElement.clientHeight || 0;
                var coarse = !!(window.matchMedia && (window.matchMedia('(pointer: coarse)').matches || window.matchMedia('(hover: none)').matches));
                var hasTouch = coarse || ('ontouchstart' in window) || ((navigator.maxTouchPoints || 0) > 0);
                var kind = w <= 640 ? 'mobile' : (hasTouch && w >= 720 ? 'desktop-in-phone' : 'desktop');
                return { kind: kind, width: w, height: h, touch: hasTouch, dpr: window.devicePixelRatio || 1 };
              },
              detectQuotaNotice: function () {
                var nodes = document.querySelectorAll('[role="alert"], [role="status"], .mat-mdc-snack-bar-label, .mat-simple-snackbar, .cdk-overlay-pane, flow-toast, [class*="toast"], [class*="error"], [class*="banner"]');
                var hits = [];
                for (var i = 0; i < nodes.length; i++) {
                  if (!shown(nodes[i])) continue;
                  var t = (nodes[i].innerText || nodes[i].textContent || '').replace(/\s+/g, ' ').trim();
                  if (t && t.length < 400 && /\b(quota|limit reached|daily limit|reached your.*limit|too many requests|rate limit|out of credits|not enough credits|insufficient credits|exceeded|try again later|credits? exhausted)\b/i.test(t) && hits.indexOf(t) < 0) hits.push(t);
                }
                return { quota_hit: hits.length > 0, messages: hits.slice(0, 5) };
              },
              v: 37,
              ui: ui, aria: aria, text: text, agentToggle: agentToggle, radio: radio, radios: radios,
              modelButton: modelButton, aspectButton: aspectButton, clickAspectButton: clickAspectButton, clickAspectOption: clickAspectOption, setThinkingLevel: setThinkingLevel, setImageResolution: setImageResolution, closeSettings: closeSettings, menuItem: menuItem, menuItems: menuItems, cost: cost, setDuration: setDuration, findPrompt: findPrompt,
              setPrompt: setPrompt, escape: escape, controls: controls, rpcStart: rpcStart, result: result,
              capMark: capMark, capSent: capSent, capResult: capResult, uploadsAfter: uploadsAfter,
              tileStats: tileStats, recentRpcs: recentRpcs, uiDiagnostics: uiDiagnostics,
              pickerButton: pickerButton, pickerSearch: pickerSearch, pickerItem: pickerItem, pickerScroll: pickerScroll,
              pickerTab: pickerTab, pickerOptions: pickerOptions, pickerOptionAt: pickerOptionAt,
              agentState: agentState, agentOff: agentOff, gridSearch: gridSearch, tileCount: tileCount, tileMenu: tileMenu,
              menuClick: menuClick, clickAria: clickAria, mainImageId: mainImageId, openHistory: openHistory,
              historyCount: historyCount, historyClick: historyClick, blurAll: blurAll, promptValue: promptValue, chipIds: chipIds, chipPoint: chipPoint, clearChips: clearChips, clearChipsKick: clearChipsKick,
              expect: expect, clearExpect: clearExpect, freezeZoom: freezeZoom, tileHover: tileHover,
              tileMoreOptions: tileMoreOptions, blobChunk: blobChunk, blobDrop: blobDrop,
              configureSettingsFast: configureSettingsFast, fastInsertPrompt: fastInsertPrompt, fastPrep: fastPrep, uploadPrepareStart: uploadPrepareStart,
              cachedSettings: cachedSettings, rememberSettings: rememberSettings,
              invalidateSettings: invalidateSettings, clearPromptFast: clearPromptFast,
              openAddMenu: openAddMenu, isAddMenuOpen: isAddMenuOpen, switchAddMenuTab: switchAddMenuTab,
              attachStart: attachStart, clickAddToPrompt: clickAddToPrompt, closeAddMenu: closeAddMenu,
              clickEl: clickEl, clickRadio: clickRadio, clickModelButton: clickModelButton, clickPickerTab: clickPickerTab, clickChip: clickChip, byText: byText, agentPill: agentPill,
              clickPickerOption: clickPickerOption, clickPickerButton: clickPickerButton, submitInfo: submitInfo,
              clickSubmit: clickSubmit, pressEnter: pressEnter, tapArm: tapArm, tapSeen: tapSeen,
              attachLibraryAssetBatch: attachLibraryAssetBatch
            };
          })();
        }
    
