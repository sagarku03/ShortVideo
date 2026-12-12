// DeepX Agent Mode page helper (MAIN world). Ported from the DeepX Chrome extension
// (service-worker.js agent functions + content-script-isolated.js autopilot watcher).
// Injected lazily by flow_agent_controller.js through chrome.scripting.executeScript({files}).
//
// Flow UI map (Google help "Use the Google Flow Agent", support.google.com/flow/answer/17093911, Nov 2026):
//   Agent on/off ........ prompt box -> "Agent" (select again to turn off; prompt box changes when on)
//   Full chat ........... prompt box -> "Expand" -> expanded Agent side panel
//   Sessions ............ expanded side panel -> top "Menu" -> "Create a new session" / select / More > Rename|Delete
//   Agent Instructions .. bottom of prompt box -> "Agent Instructions" -> "Add instruction" -> "Done"
//   Settings ............ bottom of prompt box -> "Settings" (icon labelled "Options")
//       Confirm before generating: Always | Never
//       Image generation: default aspect ratio, number of outputs, image model
//       Video generation: default orientation, number of outputs, video model
//   References .......... bottom of prompt box -> "Add" (or drag assets into the prompt box)
(function () {
  var VERSION = 19; // v19: Nano Banana 3 exact match, TrustedHTML-safe clear/fill, verified radio click, spark guard
  if (window.__deepxAgent && window.__deepxAgent.v === VERSION) return;

  var BLOCK_RE = /unusual (?:activity|traffic|behaviou?r|request|usage)|suspicious (?:activity|traffic|request)|automated (?:queries|requests|traffic|software|access)|(?:browser )?extensions? (?:is|are|may be|might be)? ?(?:interfering|blocking|not (?:allowed|supported))|unsupported (?:browser|extension)|disable (?:your |any )?(?:browser )?extensions?|verify (?:that )?(?:you(?:'|’)re|you are) (?:a )?human|not a robot|re-?captcha|captcha (?:failed|required|verification)|couldn(?:'|’)t verify|PUBLIC_ERROR_UNUSUAL|UNUSUAL_ACTIVITY|PERMISSION_DENIED|request (?:was )?blocked by google/i;
  var NOTICE_SEL = 'mat-snack-bar-container, simple-snack-bar, .mdc-snackbar, .mat-mdc-snack-bar-container, [role="alert"], [role="status"], flow-toast, .toast, .error-message, .error, flow-grid-tile-container, flow-tile-container, [class*="error"], [class*="failed"]';

  function sleep(ms) { return new Promise(function (r) { setTimeout(r, ms); }); }
  async function until(fn, maxMs, stepMs) {
    var end = Date.now() + (maxMs || 1500), step = stepMs || 50, v;
    do {
      v = await fn();
      if (v) return v;
      if (Date.now() >= end) break;
      await sleep(step);
    } while (Date.now() < end);
    return null;
  }
  function norm(t) { return String(t || '').replace(/\s+/g, ' ').trim(); }
  function shown(el) {
    if (!el || !el.getBoundingClientRect) return false;
    var r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) return false;
    var s = getComputedStyle(el);
    return s.display !== 'none' && s.visibility !== 'hidden' && parseFloat(s.opacity) !== 0;
  }
  function shownEditor(el) {
    if (shown(el)) return true;
    if (!el || !el.getBoundingClientRect) return false;
    var s = getComputedStyle(el);
    if (s.display === 'none' || s.visibility === 'hidden' || parseFloat(s.opacity) === 0) return false;
    var r = el.getBoundingClientRect();
    if (r.height >= 12) {
      var host = el.closest && el.closest('flow-rich-text-editor, flow-prompt-box, flow-base-prompt-box, flow-agent-prompt-box, .agent-panel-prompt-box');
      if (host && shown(host)) return true;
    }
    return false;
  }
  function clearStuckLoader() {
    try {
      var lp = document.querySelector('flow-loading-page.loading-page-fade-out');
      if (!lp) return;
      var w = window.WIZ_global_data;
      if (!(w && w.SNlM0e)) return;
      if (!document.querySelector('flow-base-prompt-box, flow-prompt-box, button.settings-trigger-button, [aria-label="Settings trigger"], [aria-label="Flow agent"]')) return;
      lp.style.pointerEvents = 'none';
      try { lp.dispatchEvent(new Event('animationend', { bubbles: true })); } catch (e) {}
      try { lp.dispatchEvent(new Event('transitionend', { bubbles: true })); } catch (e) {}
    } catch (e) {}
  }
  function isDisabled(el) { return !el || !!el.disabled || el.getAttribute('aria-disabled') === 'true'; }
  function mdcClick(el) {
    if (!el) return false;
    try {
      el.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, cancelable: true, pointerType: 'mouse' }));
      el.dispatchEvent(new MouseEvent('mousedown', { bubbles: true, cancelable: true }));
      if (typeof el.focus === 'function') el.focus();
      el.click();
      el.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, cancelable: true, pointerType: 'mouse' }));
      el.dispatchEvent(new MouseEvent('mouseup', { bubbles: true, cancelable: true }));
    } catch (e) { try { el.click(); } catch (_) {} }
    return true;
  }
  function tapPoint(el) {
    clearStuckLoader();
    try { el.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'instant' }); } catch (e) {}
    var r = el.getBoundingClientRect();
    var v = window.visualViewport;
    var vw = v ? v.width : innerWidth, vh = v ? v.height : innerHeight;
    var ox = v ? v.offsetLeft : 0, oy = v ? v.offsetTop : 0;
    var cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    var hit = document.elementFromPoint(cx, cy);
    return { x: Math.round(cx), y: Math.round(cy), fx: (cx - ox) / vw, fy: (cy - oy) / vh, canTap: !!hit && (hit === el || el.contains(hit)) };
  }

  // ---------- Agent toggle ----------
  // Nov 2026 Flow UI: the Agent is a "spark" switch INSIDE the prompt box, next to the generate
  // button. Older UI: an "Agent" pill/chip. Both are supported; the spark switch is tried first.
  function iconText(el) {
    var out = '';
    var ics = el.querySelectorAll ? el.querySelectorAll('mat-icon, .material-symbols-outlined, .material-symbols-rounded, .google-symbols, i') : [];
    for (var i = 0; i < ics.length; i++) out += ' ' + norm(ics[i].textContent);
    return out.toLowerCase();
  }
  var SIDE_PANEL_SEL = '.agent-panel-animation-container, .agent-panel-wrapper, flow-agent-side-panel, flow-agent-chat, .agent-side-panel, [class*="agent-side-panel"]';
  var PROMPT_ROOT_SEL = '.agent-panel-prompt-box, flow-prompt-box, flow-base-prompt-box, flow-agent-prompt-box, .agent-prompt-box, div.prompt-box';
  var MAIN_PROMPT_ROOT_SEL = 'flow-prompt-box, flow-base-prompt-box, flow-agent-prompt-box, .agent-prompt-box, div.prompt-box';
  function isPromptBoxHost(el) {
    return !!(el && el.matches && el.matches('.agent-panel-prompt-box, flow-prompt-box, flow-base-prompt-box, flow-agent-prompt-box, .agent-prompt-box, div.prompt-box, [class*="prompt-box"]'));
  }
  function isPanelSlideOut(el) {
    return !!(el && ((el.classList && el.classList.contains('agent-panel-slide-out')) || (el.closest && el.closest('.agent-panel-slide-out'))));
  }
  function isAgentPanelOpen() {
    var list = document.querySelectorAll(SIDE_PANEL_SEL + ', [class*="agent-chat"]');
    for (var i = 0; i < list.length; i++) {
      var el = list[i];
      if (isPromptBoxHost(el) || !shown(el) || isPanelSlideOut(el)) continue;
      var r = el.getBoundingClientRect();
      if (r.width >= 120 && r.height >= 80) return true;
    }
    return false;
  }
  function openSidePanelEl() {
    var list = document.querySelectorAll(SIDE_PANEL_SEL + ', [class*="agent-chat"]');
    for (var i = 0; i < list.length; i++) {
      var el = list[i];
      if (isPromptBoxHost(el) || !shown(el) || isPanelSlideOut(el)) continue;
      var r = el.getBoundingClientRect();
      if (r.width >= 120 && r.height >= 80) return el;
    }
    return null;
  }
  function firstShown(selector, root) {
    var list = (root || document).querySelectorAll(selector);
    for (var i = 0; i < list.length; i++) {
      if (shown(list[i])) return list[i];
    }
    return null;
  }
  function mainPromptRoot() {
    var list = document.querySelectorAll(MAIN_PROMPT_ROOT_SEL);
    for (var i = 0; i < list.length; i++) {
      if (shown(list[i]) && !list[i].closest(SIDE_PANEL_SEL)) return list[i];
    }
    for (var j = 0; j < list.length; j++) {
      if (shown(list[j])) return list[j];
    }
    var pb = promptBox();
    if (pb) return pb.closest('form, [class*="prompt-box"], [class*="composer"]');
    return list[0] || null;
  }
  function promptRoot(preferMain) {
    if (!preferMain) {
      var panel = openSidePanelEl();
      if (panel) {
        var inSide = firstShown(PROMPT_ROOT_SEL, panel);
        if (inSide) return inSide;
      }
    }
    var list = document.querySelectorAll(preferMain ? MAIN_PROMPT_ROOT_SEL : PROMPT_ROOT_SEL);
    for (var i = 0; i < list.length; i++) {
      if (shown(list[i]) && !list[i].closest(SIDE_PANEL_SEL) && (!preferMain || !list[i].matches('.agent-panel-prompt-box, flow-agent-prompt-box'))) return list[i];
    }
    for (var j = 0; j < list.length; j++) {
      if (shown(list[j]) && (!preferMain || !list[j].closest(SIDE_PANEL_SEL))) return list[j];
    }
    var pb = promptBox(preferMain);
    if (pb) return pb.closest('form, [class*="prompt-box"], [class*="composer"]');
    return list[0] || null;
  }
  // Text the user sees on a control, without Material icon ligature names ("tune", "spark", ...)
  function visibleText(el) {
    var t = norm(el.innerText || el.textContent);
    var ics = el.querySelectorAll ? el.querySelectorAll('mat-icon, .material-symbols-outlined, .material-symbols-rounded, .google-symbols, i') : [];
    for (var i = 0; i < ics.length; i++) { var it = norm(ics[i].textContent); if (it) t = t.replace(it, ' '); }
    return norm(t);
  }
  function ariaOf(el) {
    return norm(el.getAttribute('aria-label') || el.getAttribute('mattooltip') || el.getAttribute('data-tooltip') || el.getAttribute('title') || '');
  }
  // Find a control by its label (aria-label / tooltip / visible text) or icon, searching the prompt box first.
  function findControl(labelRe, iconRe, root) {
    var scopes = root ? [root] : [promptRoot(), document];
    for (var s = 0; s < scopes.length; s++) {
      if (!scopes[s]) continue;
      var list = scopes[s].querySelectorAll("button, [role='button'], [role='switch'], a[role='menuitem'], mat-chip, mat-chip-option");
      var byIcon = null;
      for (var i = 0; i < list.length; i++) {
        var b = list[i];
        if (!shown(b)) continue;
        if (labelRe && (labelRe.test(ariaOf(b)) || labelRe.test(visibleText(b)))) return b;
        if (!byIcon && iconRe && iconRe.test(iconText(b).trim())) byIcon = b;
      }
      if (byIcon) return byIcon;
    }
    return null;
  }
  // Smallest visible overlay/panel whose text matches re (settings, instructions, side panel).
  function containerWithText(re) {
    var list = document.querySelectorAll(".cdk-overlay-pane, mat-dialog-container, [role='dialog'], aside, flow-agent-panel, flow-agent-settings, flow-agent-side-panel, [class*='side-panel'], [class*='settings'], [class*='instructions'], [class*='panel']");
    var best = null, bestLen = Infinity;
    for (var i = 0; i < list.length; i++) {
      var el = list[i];
      if (!shown(el)) continue;
      var t = el.innerText || '';
      if (re.test(t) && t.length < bestLen) { best = el; bestLen = t.length; }
    }
    return best;
  }
  function uniqueRoots(arr) {
    var out = [];
    for (var i = 0; i < arr.length; i++) {
      if (arr[i] && out.indexOf(arr[i]) < 0) out.push(arr[i]);
    }
    return out;
  }
  function isNoiseContainer(el) {
    return !!(el && el.closest && el.closest('flow-agent-chat-message, flow-agent-message, .agent-message-container, flow-grid-tile-container, flow-tile-container, .cdk-overlay-pane, mat-dialog-container, nav, header'));
  }
  function sparkSwitch(noPosFallback) {
    var roots = uniqueRoots([mainPromptRoot(), promptRoot(), document]);
    for (var r = 0; r < roots.length; r++) {
      var isDoc = roots[r] === document;
      var sel = isDoc
        ? "button[role='switch'], [role='switch'], mat-slide-toggle, mat-mdc-slide-toggle, .mat-mdc-slide-toggle, .mdc-switch, button.agent-toggle, button.spark-toggle, [class*='agent-switch'], [class*='agent-toggle'], [class*='spark-switch'], [class*='spark-toggle'], button[aria-pressed]"
        : "button[role='switch'], [role='switch'], mat-slide-toggle, mat-mdc-slide-toggle, .mat-mdc-slide-toggle, .mdc-switch, button.agent-toggle, button.spark-toggle, [class*='agent-switch'], [class*='agent-toggle'], [class*='spark-switch'], [class*='spark-toggle'], button[aria-pressed], button, [role='button']";
      var list = roots[r].querySelectorAll(sel);
      for (var i = 0; i < list.length; i++) {
        var el = list[i];
        if (!shown(el) || (isDoc && isNoiseContainer(el))) continue;
        var aria = norm(ariaOf(el)).toLowerCase();
        var ic = iconText(el), cls = String(el.className || '').toLowerCase();
        if (/instruction|setting|option|expand|collapse|close|session|menu|history|approve|reject|add ingredient|add media/i.test(aria)) continue;
        if (/article_spark|tune|settings|arrow_forward|send|arrow_upward/.test(ic) && !/agent/.test(aria)) continue;
        if (/agent|spark|brainstorm/.test(aria) || /(^|\s)(spark|auto_awesome|magic_button|wand_stars)(\s|$)/.test(ic) || /(agent|spark)[-_]?(switch|toggle)/.test(cls)) {
          var inner = el.matches("button, [role='switch'], [role='button']") ? el : (el.querySelector("button[role='switch'], [role='switch'], button, input[type='checkbox']") || el);
          return inner;
        }
      }
      if (!noPosFallback && !isDoc && roots[r]) {
        // Positional fallback: an icon-only toggle sitting right next to the generate button
        var sb = submitButton(false, true);
        if (sb && sb.parentElement) {
          var sibs = sb.parentElement.parentElement ? sb.parentElement.parentElement.querySelectorAll('button') : [];
          for (var k = 0; k < sibs.length; k++) {
            var b = sibs[k];
            if (b === sb || !shown(b)) continue;
            if (/(^|\s)(spark|auto_awesome)(\s|$)/.test(iconText(b))) return b;
          }
        }
      }
    }
    return null;
  }
  // Current location (Google help, Nov 2026): a control labelled "Agent" inside the prompt box.
  // Must NOT match "Agent Instructions" / "Agent settings" / "Expand agent", hence the guarded regex.
  var AGENT_LABEL_RE = /^(?:agent(?:\s*\(?beta\)?|\s*new)?|agent mode|flow agent|google flow agent|(?:turn (?:on|off)|toggle|enable|disable|enter|exit|use|switch (?:to|off|out of)) (?:the )?(?:flow )?agent(?: mode)?|turn (?:flow )?agent (?:on|off))$/i;
  var AGENT_REJECT_RE = /instruction|setting|option|expand|collapse|close|session|menu|history|chat|approve|reject|add ingredient|add media|generate|submit/i;
  function isAgentToggleControl(b) {
    if (!b || !shown(b)) return false;
    var aria = ariaOf(b), vis = visibleText(b);
    if (AGENT_REJECT_RE.test(aria) || AGENT_REJECT_RE.test(vis)) return false;
    return AGENT_LABEL_RE.test(aria) || AGENT_LABEL_RE.test(vis);
  }
  function agentButton() {
    var roots = uniqueRoots([mainPromptRoot(), promptRoot()]);
    for (var r = 0; r < roots.length; r++) {
      var list = roots[r].querySelectorAll("button, [role='button'], [role='switch'], mat-chip, mat-chip-option, mat-button-toggle");
      for (var i = 0; i < list.length; i++) {
        var b = list[i];
        if (!isAgentToggleControl(b)) continue;
        return b.matches("button, [role='switch'], [role='button']") ? b : (b.querySelector("button, [role='switch']") || b);
      }
    }
    return null;
  }
  function agentPill() {
    var ab = agentButton();
    if (ab) return ab;
    var sw = sparkSwitch();
    if (sw) return sw;
    var directs = document.querySelectorAll('button.agent-mode-chip, button.agent-chip, [class*="agent-mode-chip"]');
    for (var d = 0; d < directs.length; d++) {
      if (shown(directs[d])) return directs[d];
    }
    var roots = uniqueRoots([mainPromptRoot(), promptRoot()]);
    for (var r = 0; r < roots.length; r++) {
      var btns = roots[r].querySelectorAll('button, [role="switch"], [role="button"]');
      for (var i = 0; i < btns.length; i++) {
        var b = btns[i];
        if (!shown(b)) continue;
        var txt = visibleText(b), aria = ariaOf(b);
        if (AGENT_REJECT_RE.test(txt) || AGENT_REJECT_RE.test(aria)) continue;
        if (/(^|\s)agent(\s+mode)?\s*$/i.test(txt) || /^agent(\s+mode)?$/i.test(aria)) return b;
      }
    }
    var docBtns = document.querySelectorAll('button.agent-mode-chip, button[aria-pressed]');
    for (var j = 0; j < docBtns.length; j++) {
      var db = docBtns[j];
      if (!shown(db) || isNoiseContainer(db)) continue;
      if (isAgentToggleControl(db) || String(db.className || '').indexOf('agent-mode-chip') >= 0) return db;
    }
    return null;
  }
  function pillActive(p) {
    if (!p) return !!(instructionsButton() || firstShown('flow-agent-prompt-box, .agent-prompt-box'));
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
    // Help page: "the prompt box changes when Agent is on" -> the Agent-only controls appear.
    return !!(instructionsButton() || expandButton() || firstShown('flow-agent-prompt-box, .agent-prompt-box'));
  }
  function agentActive() {
    if (isAgentPanelOpen()) return true;
    var p = agentPill();
    if (p) return pillActive(p);
    return !!(instructionsButton() || firstShown('flow-agent-prompt-box, .agent-prompt-box'));
  }
  function standardTriggerShown() {
    return !!firstShown("button.settings-trigger-button, button[aria-label='Settings trigger']");
  }
  function status() {
    clearStuckLoader();
    var panelOpen = isAgentPanelOpen();
    var p = agentPill();
    var cr = compactReply();
    var isActive = agentActive();
    var isFound = !!p || panelOpen || isActive;
    var subView = isSubEditorView();
    return {
      found: isFound,
      active: isActive,
      label: panelOpen ? 'Google Flow Agent (Side Panel Active)' : (p ? norm(ariaOf(p) || visibleText(p) || 'Agent') : (isActive ? 'Google Flow Agent' : null)),
      control: panelOpen ? 'agent_panel' : (p ? (agentButton() === p ? 'agent_button' : sparkSwitch() === p ? 'spark_switch' : 'agent_pill') : null),
      location: panelOpen ? 'agent side panel (open)' : 'prompt box -> "Agent"',
      compact_reply: cr ? norm(cr.innerText).slice(0, 300) : null,
      full_chat_open: panelOpen || fullChatOpen(),
      expand_button: !!expandButton(),
      instructions_button: !!instructionsButton(),
      settings_button: !!settingsButton(),
      standard_trigger: standardTriggerShown(),
      prompt_box: !!promptBox(),
      sub_editor: subView,
      in_project: /\/projects?\//i.test(location.href || ''),
      busy: busy().isBusy,
      url: location.href
    };
  }
  async function closeAgentSidePanel() {
    var panel = openSidePanelEl();
    if (!panel) return true;
    var header = panel.querySelector('.agent-panel-header, header, [class*="header"]') || panel;
    var closeBtn = header.querySelector('button[aria-label="Close"], button[aria-label*="close" i], button[aria-label*="collapse" i]') ||
      Array.prototype.find.call(header.querySelectorAll('button, [role="button"]'), function (b) {
        if (!shown(b)) return false;
        var ic = iconText(b), aria = ariaOf(b);
        return /right_panel_close|left_panel_close|collapse_content|close/.test(ic) || /^(close|collapse|back|minimize)$/i.test(aria);
      });
    if (closeBtn) {
      mdcClick(closeBtn);
      await until(function () { return !isAgentPanelOpen(); }, 1800, 50);
    }
    return !isAgentPanelOpen();
  }
  async function setAgent(desired) {
    var before = agentActive();
    var p = agentPill();
    var want = desired == null ? !before : !!desired;

    if (before === want) {
      return { success: true, found: !!p || isAgentPanelOpen() || before, active: before, changed: false, panelOpen: isAgentPanelOpen() };
    }

    if (isSubEditorView()) {
      return { success: false, found: false, active: before, changed: false, reason: 'Flow is inside Character/Edit sub-view; exit back to the project canvas first.' };
    }

    // Clear any open settings / instructions / dropdown backdrop so it doesn't swallow clicks
    await closePanels().catch(function () {});

    if (!want) {
      // Switching Agent Mode -> Standard Mode:
      // 1) Close the expanded Agent side panel if open
      if (isAgentPanelOpen()) {
        await closeAgentSidePanel();
      }
      // 2) If Agent Mode is STILL active on the prompt box (compact Agent mode), toggle the Agent pill/switch OFF
      if (agentActive()) {
        p = agentPill();
        if (p) {
          mdcClick(p);
          await until(function () { return !agentActive(); }, 2000, 50);
        } else {
          var exitBtn = textButton(/^(exit agent|turn off agent|standard mode|back to standard)$/i);
          if (exitBtn) {
            mdcClick(exitBtn);
            await until(function () { return !agentActive(); }, 2000, 50);
          }
        }
      }
      // Wait briefly for Standard Mode prompt box / settings trigger to finish mounting
      if (!agentActive()) {
        await until(function () { return standardTriggerShown() || promptBox(); }, 1000, 40);
      }
    } else {
      // Switching Standard Mode -> Agent Mode:
      p = agentPill();
      if (p) {
        mdcClick(p);
        await until(function () { return agentActive(); }, 2000, 50);
      } else {
        var exp = expandButton();
        if (exp) {
          mdcClick(exp);
          await until(function () { return agentActive(); }, 2000, 50);
        }
      }
      // Give Angular a moment to mount Agent controls (Settings / Agent Instructions / prompt box)
      if (agentActive()) {
        await until(function () { return settingsButton() || instructionsButton() || promptBox(); }, 900, 40);
      }
    }

    var now = agentActive();
    var found = !!agentPill() || isAgentPanelOpen() || now;
    var reason = null;
    if (now !== want) {
      reason = !found
        ? 'Google Flow is not showing its "Agent" button on this page.'
        : (want ? 'Google Flow did not switch into Agent Mode.' : 'Google Flow stayed in Agent Mode; could not return to Standard Mode.');
    }
    return {
      success: now === want,
      found: found,
      active: now,
      changed: before !== now,
      panelOpen: isAgentPanelOpen(),
      prompt_box: !!promptBox(),
      standard_trigger: standardTriggerShown(),
      reason: reason
    };
  }

  // ---------- Agent settings (Autopilot / models / ratio / quality) ----------
  function modelMatch(uiText, modelStr) {
    if (!uiText || !modelStr) return false;
    var txt = String(uiText).toLowerCase().replace(/[^\w\s\.]/g, ' ');
    var tm = String(modelStr).toLowerCase().replace(/[^\w\s\.]/g, ' ');
    var txtCompact = txt.replace(/\s+/g, '');
    var tmCompact = tm.replace(/\s+/g, '');
    if (tm.indexOf('1.2') >= 0) return txt.indexOf('1.2') >= 0;
    if (tm.indexOf('1.1') >= 0) return txt.indexOf('1.1') >= 0; // Omni Flash 1.1 retires Dec 5 2026
    // Unversioned "omni"/"omni flash" = current Omni Flash (1.2 is the default since Nov 5 2026)
    if (tm.indexOf('omni') >= 0) return txt.indexOf('omni') >= 0 && txt.indexOf('1.1') < 0;
    if (tm.indexOf('quality') >= 0) return txt.indexOf('quality') >= 0;
    if (tm.indexOf('lite') >= 0 && tmCompact.indexOf('banana') < 0) return txt.indexOf('lite') >= 0 && txtCompact.indexOf('banana') < 0;
    if (tm.indexOf('fast') >= 0) return txt.indexOf('fast') >= 0;
    if (/\b(?:nano\s*)?banana\s*3(?:\.0)?\b(?!\.\d)/.test(tm) || tm === '3' || tmCompact === 'nanobanana3' || tmCompact === 'banana3') {
      return /\bbanana\s*3(?:\.0)?\b(?!\.\d)/.test(txt) && txt.indexOf('2.1') < 0 && txt.indexOf('lite') < 0;
    }
    if (tm.indexOf('2.1') >= 0) return txt.indexOf('2.1') >= 0;
    if (tm.indexOf('pro') >= 0 && tm.indexOf('project') < 0) return txt.indexOf('pro') >= 0 && txt.indexOf('project') < 0;
    if (tmCompact.indexOf('banana') >= 0 && (tm.indexOf('lite') >= 0 || /\bbanana\s*2\b/.test(tm)) && tm.indexOf('2.1') < 0) return (txt.indexOf('banana 2') >= 0 || txt.indexOf('lite') >= 0) && txt.indexOf('2.1') < 0;
    if (tmCompact.indexOf('nanobanana') >= 0 || tmCompact.indexOf('banana') >= 0) return txtCompact.indexOf('banana') >= 0 && (txt.indexOf('3') >= 0 || txt.indexOf('2.1') >= 0 || txtCompact.indexOf('nanobanana') >= 0);
    if (tm.indexOf('imagen') >= 0 || tm.indexOf('narwhal') >= 0) return txt.indexOf('imagen') >= 0 || txt.indexOf('narwhal') >= 0;
    return tm.split(/\s+/).filter(function (w) { return w.length > 2; }).some(function (w) { return txt.indexOf(w) >= 0; });
  }
  // Settings: "At the bottom of your project's prompt box, select Settings" (icon labelled "Options").
  function isStandardSettingsTrigger(b) {
    if (!b) return false;
    return !!(b.matches && b.matches('button.settings-trigger-button, [aria-label="Settings trigger"]'));
  }
  function settingsButton() {
    var roots = uniqueRoots([promptRoot(), mainPromptRoot()]);
    for (var r = 0; r < roots.length; r++) {
      var list = roots[r].querySelectorAll("button, [role='button'], mat-chip, mat-chip-option");
      var byIcon = null;
      for (var i = 0; i < list.length; i++) {
        var b = list[i];
        if (!shown(b) || isStandardSettingsTrigger(b)) continue;
        var aria = ariaOf(b), vis = visibleText(b), ic = iconText(b).trim();
        if (/^(settings|options|agent settings|agent options|prompt settings)$/i.test(aria) || /^(settings|options|agent settings|agent options|prompt settings)$/i.test(vis)) {
          return b;
        }
        if (!byIcon && /^(tune|settings|more_vert|page_info)$/.test(ic) && !/instruction/i.test(aria + ' ' + vis)) {
          byIcon = b;
        }
      }
      if (byIcon) return byIcon;
    }
    return Array.prototype.slice.call(document.querySelectorAll('button.agent-action-button')).find(function (x) {
      return shown(x) && !isStandardSettingsTrigger(x) && /tune|settings/.test(iconText(x));
    }) || null;
  }
  function settingsPanel() {
    var candidates = document.querySelectorAll("flow-agent-panel, flow-agent-settings, .agent-panel-animation-container, [class*='agent-settings-panel']");
    for (var i = 0; i < candidates.length; i++) {
      var p = candidates[i];
      if (shown(p) && !isPanelSlideOut(p) && /confirm before generating|image generation|video generation|image defaults|video defaults/i.test(p.innerText || '')) return p;
    }
    var alt = containerWithText(/confirm before generating|image defaults|video defaults/i);
    return (alt && !isPanelSlideOut(alt)) ? alt : null;
  }
  function isOn(el) {
    if (!el) return false;
    var input = el.matches && el.matches('input') ? el : (el.querySelector && el.querySelector("input[type='radio'], input[type='checkbox']"));
    if (input && input.checked) return true;
    var a = el.getAttribute('aria-checked') || el.getAttribute('aria-pressed') || el.getAttribute('aria-selected');
    if (a === 'true') return true;
    var host = el.closest && el.closest('mat-radio-button, mat-button-toggle, mat-chip-option, mat-option, label.radio-option');
    if (/radio_button_checked/.test(iconText(host || el))) return true;
    return /mat-mdc-radio-checked|mat-button-toggle-checked|mdc-evolution-chip--selected|mat-mdc-option-active|mdc-list-item--selected|radio-option-selected/.test(String((host || el).className || ''));
  }
  // The block under a heading such as "Image generation" / "Video generation" / "Confirm before generating".
  function sectionOf(panel, headRe, stopRe) {
    var nodes = panel.querySelectorAll("h1, h2, h3, h4, h5, h6, [role='heading'], legend, label, span, div, p");
    var head = null;
    for (var i = 0; i < nodes.length; i++) {
      var t = norm(nodes[i].innerText);
      if (t.length < 48 && nodes[i].childElementCount <= 3 && headRe.test(t)) { head = nodes[i]; break; }
    }
    if (!head) return null;
    var s = head;
    while (s.parentElement && s.parentElement !== panel && !(stopRe && stopRe.test(s.parentElement.innerText || ''))) s = s.parentElement;
    return s;
  }
  var OPTION_SEL = "[role='option'], [role='menuitem'], [role='menuitemradio'], [role='radio'], mat-option, flow-menu-item, .mat-mdc-menu-item, label.radio-option, mat-button-toggle button, mat-chip-option, button";
  function closeOverlay() {
    var bd = document.querySelector('.cdk-overlay-backdrop');
    if (bd) bd.click(); else document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', bubbles: true, cancelable: true }));
  }
  // Set one setting: either click an inline option (radio / toggle / chip) or open its dropdown and pick.
  async function pickSetting(scope, labelRe, test, name, applied) {
    if (!scope) return false;
    var inline = Array.prototype.slice.call(scope.querySelectorAll("label.radio-option, mat-button-toggle button, [role='radio'], mat-radio-button, mat-chip-option, button[aria-pressed]")).filter(shown);
    var hit = inline.find(function (b) { return test(b); });
    if (hit) {
      if (!isOn(hit)) {
        try { hit.scrollIntoView({ block: 'center', inline: 'center', behavior: 'instant' }); } catch (e) {}
        var target = hit.querySelector("input[type='radio']") || hit;
        mdcClick(target);
        await sleep(90);
        if (!isOn(hit)) {
          try { target.click(); } catch (e) {}
          try { if (target !== hit) hit.click(); } catch (e) {}
          await sleep(110);
        }
        applied.push(name + (isOn(hit) ? ' set' : ' unverified'));
      }
      else applied.push(name + ' ok');
      return true;
    }
    var triggers = Array.prototype.slice.call(scope.querySelectorAll("mat-select, [role='combobox'], button[aria-haspopup], button.mat-mdc-menu-trigger, button[class*='picker'], button[class*='select'], button[class*='dropdown']")).filter(shown);
    var trig = triggers.find(function (t) {
      var lab = ariaOf(t) + ' ' + norm((t.closest('label, .mat-mdc-form-field, [class*="row"], [class*="setting"]') || t).innerText);
      return labelRe.test(lab);
    }) || (triggers.length === 1 ? triggers[0] : null);
    if (!trig) { applied.push(name + ' control not found'); return false; }
    if (test(trig)) { applied.push(name + ' ok'); return true; }
    mdcClick(trig);
    var opt = await until(function () {
      var pane = document.querySelectorAll(".cdk-overlay-pane, [role='listbox'], [role='menu'], .mat-mdc-menu-panel, .flow-model-picker-panel");
      for (var p = pane.length - 1; p >= 0; p--) {
        if (!shown(pane[p]) || scope.contains(pane[p])) continue;
        var hitOpt = Array.prototype.slice.call(pane[p].querySelectorAll(OPTION_SEL)).filter(shown).find(function (o) { return test(o); });
        if (hitOpt) return hitOpt;
      }
      return null;
    }, 900, 60);
    if (opt) { mdcClick(opt.querySelector('button') || opt); applied.push(name + ' set'); await sleep(120); return true; }
    closeOverlay(); applied.push(name + ' not offered'); return false;
  }
  function textTest(re) { return function (el) { return re.test(visibleText(el)) || re.test(ariaOf(el)); }; }
  function ratioTest(ratio) {
    var clean = String(ratio).replace('_', ':'), icon = 'crop_' + clean.replace(':', '_');
    var cleanRe = new RegExp('(?:^|[^0-9])' + clean.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '(?:$|[^0-9])');
    var named = { '16:9': /landscape|horizontal|widescreen/i, '9:16': /portrait|vertical|stories/i, '1:1': /square|profile/i, '4:3': /standard|\btv\b/i, '3:4': /portrait/i };
    return function (el) {
      var t = visibleText(el) + ' ' + ariaOf(el), ic = iconText(el);
      return cleanRe.test(t) || ic.indexOf(icon) >= 0 || (clean === '1:1' && ic.indexOf('crop_square') >= 0) || (!!named[clean] && named[clean].test(t) && !/\d+:\d+/.test(t.replace(clean, '')));
    };
  }
  function orientationTest(o) {
    var land = /^(land|horiz|16)/i.test(String(o));
    var re = land ? /landscape|horizontal|16:9/i : /portrait|vertical|9:16/i;
    return function (el) { return re.test(visibleText(el) + ' ' + ariaOf(el)) || iconText(el).indexOf(land ? 'crop_landscape' : 'crop_portrait') >= 0 || iconText(el).indexOf(land ? 'crop_16_9' : 'crop_9_16') >= 0; };
  }
  function countTest(n) {
    var re = new RegExp('^(?:[x×]\\s?' + n + '|' + n + '\\s?[x×]?|' + n + ' (?:outputs?|images?|videos?|results?))$', 'i');
    return function (el) { return re.test(visibleText(el)) || re.test(ariaOf(el)); };
  }
  function modelTest(model) { return function (el) { return modelMatch(visibleText(el) || ariaOf(el), model); }; }
  async function pickModel(panel, selector, model, applied, section) {
    if (!model) return;
    var picker = panel.querySelector(selector);
    if (!picker) { await pickSetting(section || panel, /model/i, modelTest(model), 'model ' + model, applied); return; }
    if (modelMatch(norm(picker.innerText), model)) { applied.push('model ok: ' + model); return; }
    mdcClick(picker);
    var opts = await until(function () {
      var list = Array.prototype.slice.call(document.querySelectorAll(".flow-model-picker-panel flow-menu-item, .mat-mdc-menu-panel flow-menu-item, flow-menu-item.model-select-option, [role='menuitem'], [role='option'], mat-option, .mat-mdc-menu-item, flow-menu-item"));
      return list.length ? list : null;
    }, 600, 25) || [];
    var target = opts.find(function (m) { return modelMatch(m.innerText, model); });
    if (!target && opts.length) {
      var isVidWant = /omni|veo/i.test(String(model || ''));
      target = opts.find(function (m) {
        var t = norm(m.innerText);
        return isVidWant ? (/omni.*1\.2|veo.*lite/i.test(t) && !/leaving/i.test(t)) : /nano banana|imagen/i.test(t);
      }) || opts[0];
    }
    if (target) {
      mdcClick(target.querySelector('button') || target);
      applied.push('model set: ' + norm(target.innerText || model));
      await until(function () { return modelMatch(norm(picker.innerText), model) || !document.querySelector('.flow-model-picker-panel'); }, 400, 25);
    } else {
      closeOverlay();
      applied.push('model not offered: ' + model);
    }
  }
  async function openSettings() {
    var panel = settingsPanel();
    if (panel) return panel;
    var btn = settingsButton() || await until(function () { return settingsPanel() ? '__panel__' : settingsButton(); }, 1500, 60);
    panel = settingsPanel();
    if (panel) return panel;
    if (!btn || btn === '__panel__') return null;
    mdcClick(btn);
    panel = await until(settingsPanel, 1800, 50);
    if (panel) await sleep(180);
    return panel;
  }
  // Veo 3.1 Fast / Veo 3.1 Quality / Omni Flash 1.1 retire Dec 5 2026 -> fall back to Omni Flash 1.2.
  function liveVideoModel(m, applied) {
    if (!m) return m;
    var t = String(m).toLowerCase();
    if (Date.now() >= Date.UTC(2026, 11, 5) && (/veo.*(fast|quality)/.test(t) || /1\.1/.test(t) || /^veo[-_ ]omni$/.test(t))) {
      applied.push('model "' + m + '" retired Dec 5 2026 -> Omni Flash 1.2');
      return 'Omni Flash 1.2';
    }
    return m;
  }
  async function inDefaultsSubpage(panel, rowSelector, wantRe, fn) {
    var row = panel.querySelector(rowSelector);
    if (!row || !shown(row)) return false;
    var checkSub = function () {
      var p = settingsPanel();
      return (p && wantRe.test(p.innerText || '') && (!row.isConnected || !shown(row) || !/confirm before generating/i.test(p.innerText || ''))) ? p : null;
    };
    mdcClick(row);
    var sub = await until(checkSub, 450, 40);
    if (!sub && row.isConnected && shown(row)) {
      try { row.click(); } catch (e) { mdcClick(row); }
      sub = await until(checkSub, 1100, 40);
    }
    if (!sub) return false;
    await sleep(80);
    await fn(sub);
    var back = backButtonIn(sub);
    if (back) {
      mdcClick(back);
      await until(function () {
        var mainP = settingsPanel();
        return mainP && /confirm before generating/i.test(mainP.innerText || '');
      }, 1500, 40);
    }
    return true;
  }
  async function configure(cfg) {
    cfg = Object.assign({}, cfg || {});
    if (isSubEditorView()) {
      return { success: false, agentActive: false, reason: 'Flow is inside Character/Edit sub-view; exit back to the project canvas first.' };
    }
    var applied = [];
    cfg.agentVideoModel = liveVideoModel(cfg.agentVideoModel, applied);
    if (!agentActive()) {
      var actRes = await setAgent(true);
      if (!actRes || !actRes.active) {
        return { success: false, agentActive: false, reason: (actRes && actRes.reason) || 'Could not switch Flow into Agent Mode.' };
      }
    }
    var panel = await openSettings();
    if (!panel) {
      return {
        success: false,
        agentActive: agentActive(),
        settingsMissing: true,
        reason: 'Agent Settings could not be opened. Location: bottom of the prompt box -> "Settings" (Options icon), with Agent turned on.'
      };
    }

    // Confirm before generating: Always | Never (autopilot = Never)
    var confirmWant = cfg.confirmBeforeGenerating ? String(cfg.confirmBeforeGenerating).toLowerCase() : (cfg.autopilot === false ? 'always' : 'never');
    var confirmScope = sectionOf(panel, /^confirm before generating$/i, /image generation|video generation|defaults/i) || panel;
    await pickSetting(confirmScope, /confirm before generating/i, textTest(confirmWant === 'always' ? /^always$/i : /^never$/i), 'confirm before generating: ' + confirmWant, applied);

    var forImg = cfg.mediaType !== 'video' || !!(cfg.imageOutputs || cfg.agentImageModel || cfg.imageAspectRatio);
    var imgRatio = cfg.imageAspectRatio || (forImg ? cfg.aspectRatio : null);
    var needImg = forImg && !!(imgRatio || cfg.imageOutputs || cfg.agentImageModel);
    var usedImgSub = needImg && await inDefaultsSubpage(panel, 'button.image-defaults-row', /image defaults/i, async function (sub) {
      if (imgRatio) await pickSetting(sub, /aspect|ratio/i, ratioTest(imgRatio), 'image aspect ' + imgRatio, applied);
      if (cfg.imageOutputs) await pickSetting(sub, /output|number|count/i, countTest(cfg.imageOutputs), 'image outputs x' + cfg.imageOutputs, applied);
      if (cfg.agentImageModel) await pickModel(sub, "button.image-model-picker-button, button[aria-label='Image generation default model']", cfg.agentImageModel, applied, sub);
    });
    if (!usedImgSub && needImg) {
      var imgSec = sectionOf(panel, /^image generation$/i, /video generation|confirm before generating/i);
      if (imgRatio) await pickSetting(imgSec || panel, /aspect|ratio/i, ratioTest(imgRatio), 'image aspect ' + imgRatio, applied);
      if (cfg.imageOutputs) await pickSetting(imgSec || panel, /output|number|count/i, countTest(cfg.imageOutputs), 'image outputs x' + cfg.imageOutputs, applied);
      await pickModel(panel, "button.image-model-picker-button, button[aria-label='Image generation default model']", cfg.agentImageModel, applied, imgSec);
    }

    var forVid = cfg.mediaType !== 'image' || !!(cfg.videoOutputs || cfg.agentVideoModel || cfg.quality || cfg.orientation);
    var orient = cfg.orientation || (forVid ? (cfg.aspectRatio === '9:16' ? 'portrait' : cfg.aspectRatio === '16:9' ? 'landscape' : null) : null);
    var needVid = forVid && !!(orient || cfg.videoOutputs || cfg.agentVideoModel || cfg.quality);
    var usedVidSub = needVid && await inDefaultsSubpage(panel, 'button.video-defaults-row', /video defaults/i, async function (sub) {
      if (orient) await pickSetting(sub, /orientation|aspect|ratio/i, orientationTest(orient), 'video orientation ' + orient, applied);
      if (cfg.videoOutputs) await pickSetting(sub, /output|number|count/i, countTest(cfg.videoOutputs), 'video outputs x' + cfg.videoOutputs, applied);
      if (cfg.agentVideoModel) await pickModel(sub, "button.video-model-picker-button, button[aria-label='Video generation default model']", cfg.agentVideoModel, applied, sub);
    });
    if (!usedVidSub && needVid) {
      var vidSec = sectionOf(panel, /^video generation$/i, /image generation|confirm before generating/i);
      if (orient && vidSec) await pickSetting(vidSec, /orientation|aspect|ratio/i, orientationTest(orient), 'video orientation ' + orient, applied);
      if (cfg.videoOutputs) await pickSetting(vidSec || panel, /output|number|count/i, countTest(cfg.videoOutputs), 'video outputs x' + cfg.videoOutputs, applied);
      await pickModel(panel, "button.video-model-picker-button, button[aria-label='Video generation default model']", cfg.agentVideoModel, applied, vidSec);
      if (cfg.quality) {
        var q = String(cfg.quality).toLowerCase();
        var want = /1080|2k|4k|high/.test(q) ? /^(high|1080p?|2k|4k)$/i : /720|med|standard/.test(q) ? /^(medium|720p?)$/i : /low|360/.test(q) ? /^(low|360p?)$/i : null;
        if (want) await pickSetting(vidSec || panel, /quality|resolution/i, textTest(want), 'quality ' + cfg.quality, applied);
      }
    }

    var save = panel.querySelector('button.settings-save-button') || Array.prototype.slice.call(panel.querySelectorAll('button')).find(function (b) { return /^save$/i.test(norm(b.innerText)); });
    if (save && !isDisabled(save)) { mdcClick(save); applied.push('saved'); await sleep(140); }
    var back = backButtonIn(panel);
    if (back) mdcClick(back);
    else document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', bubbles: true, cancelable: true }));
    await sleep(100);
    var cl = await closePanels(); // v6: never leave Settings covering the prompt box
    if (cl.closed.length) applied.push('panel closed: ' + cl.closed.join('+'));
    return { success: true, agentActive: agentActive(), applied: applied, prompt_box: cl.prompt_box };
  }

  // ---------- Custom instructions (article_spark panel) ----------
  // "At the bottom of your project's prompt box, select Agent Instructions" -> "Add instruction" -> "Done"
  function instructionsButton() {
    var roots = uniqueRoots([promptRoot(), mainPromptRoot(), openSidePanelEl()]);
    var labelRe = /instruction|guideline/i;
    var iconRe = /article_spark|article|description|receipt_long|history_edu|contract|sticky_note_2|edit_note|assignment|notes|rule/i;

    for (var s = 0; s < roots.length; s++) {
      var scope = roots[s];
      if (!scope) continue;
      var list = scope.querySelectorAll("button, [role='button'], mat-chip, mat-chip-option, a[role='button'], div[role='button']");
      for (var i = 0; i < list.length; i++) {
        var b = list[i];
        if (!shown(b) || isDisabled(b) || isNoiseContainer(b)) continue;
        var aria = ariaOf(b);
        var txt = visibleText(b);
        var raw = norm(b.innerText || b.textContent);
        var ic = iconText(b);
        var cls = String(b.className || '').toLowerCase();

        // 1. Text or aria match
        if (labelRe.test(aria) || labelRe.test(txt) || labelRe.test(raw)) {
          if (!/close|delete|trash|remove/i.test(aria) && !/close|delete|trash|remove/i.test(txt)) return b;
        }

        // 2. Icon match (strictly scoped to prompt box / side panel)
        if (iconRe.test(ic)) {
          if (!/tune|settings|more|arrow|expand|close|mic|send|spark\b/i.test(ic)) return b;
        }

        // 3. Class match
        if (cls.indexOf('agent-action-button') >= 0 && (iconRe.test(ic) || labelRe.test(raw))) return b;
      }
    }
    var docBtns = document.querySelectorAll("button, [role='button']");
    for (var j = 0; j < docBtns.length; j++) {
      var db = docBtns[j];
      if (!shown(db) || isDisabled(db) || isNoiseContainer(db)) continue;
      var dAria = ariaOf(db), dVis = visibleText(db), dIc = iconText(db);
      if (/^(?:agent\s+)?instructions?$/i.test(dAria) || /^(?:agent\s+)?instructions?$/i.test(dVis) || /(^|\s)article_spark(\s|$)/.test(dIc)) {
        return db;
      }
    }
    return null;
  }
  function instructionsPanel() {
    var direct = document.querySelector('.instructions-container, flow-agent-instructions, flow-agent-instructions-panel, [class*="instructions-container"], [class*="instructions-panel"], [class*="agent-instructions"]');
    if (direct && shown(direct)) return direct;
    var overlays = document.querySelectorAll(".cdk-overlay-pane, mat-dialog-container, [role='dialog'], aside, flow-agent-panel, flow-agent-side-panel, [class*='side-panel'], [class*='panel']");
    for (var i = 0; i < overlays.length; i++) {
      var el = overlays[i];
      if (!shown(el)) continue;
      var t = (el.innerText || el.textContent || '').toLowerCase();
      if (t.includes('instruction') && (t.includes('add instruction') || t.includes('add an instruction') || el.querySelector('input, textarea, button.done-button, button.add-instruction-button'))) {
        return el;
      }
    }
    return null;
  }
  function setValue(el, val) {
    if (!el) return;
    var proto = el instanceof HTMLInputElement ? HTMLInputElement.prototype : HTMLTextAreaElement.prototype;
    var d = Object.getOwnPropertyDescriptor(proto, 'value');
    if (d && d.set) d.set.call(el, val); else el.value = val;
    el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: val }));
    el.dispatchEvent(new Event('input', { bubbles: true }));
    el.dispatchEvent(new Event('change', { bubbles: true }));
  }
  async function syncInstructions(data) {
    data = data || {};
    var titleVal = data.title || "DeepX Master Autopilot Director";
    var textVal = data.text || data.instructionsText || "";

    // 1. If panel is ALREADY open, use it directly without finding/clicking button
    var box = instructionsPanel();

    // 2. If not open, locate and click the instructions button
    if (!box) {
      var btn = instructionsButton();
      if (!btn) {
        if (!agentActive()) {
          await setAgent(true);
          await sleep(150);
        }
        var waitInstrMs = settingsButton() ? 350 : 1800;
        await until(function () {
          box = instructionsPanel();
          if (box) return true;
          btn = instructionsButton();
          return !!btn;
        }, waitInstrMs, 80);
      }

      if (!box && btn) {
        mdcClick(btn);
        box = await until(instructionsPanel, 2200, 80);
      }
    }

    // 3. Fallback: Nov/Dec 2026 Memory section inside Agent settings (when article_spark panel is absent)
    if (!box) {
      var memPanel = await openSettings();
      if (memPanel) {
        var memAdd = memPanel.querySelector('button.add-new-button') || textButton(/^(?:\+ ?)?add new$/i, memPanel);
        var memTitleSel = 'input[aria-label="Memory title"], input.card-title';
        var memDescSel = 'textarea[aria-label="Memory description"], textarea.card-description';
        var mTitles = memPanel.querySelectorAll(memTitleSel);
        var mExisting = Array.prototype.slice.call(mTitles).some(function (inp) { return norm(inp.value) === norm(titleVal); });
        if (!mExisting && memAdd) {
          mdcClick(memAdd);
          await until(function () { return memPanel.querySelectorAll(memDescSel).length > mTitles.length; }, 1200, 60);
        }
        mTitles = memPanel.querySelectorAll(memTitleSel);
        var mDescs = memPanel.querySelectorAll(memDescSel);
        var mIdx = mTitles.length - 1;
        if (mExisting) {
          for (var mt = 0; mt < mTitles.length; mt++) {
            if (norm(mTitles[mt].value) === norm(titleVal)) { mIdx = mt; break; }
          }
        }
        var mTitle = mTitles[mIdx], mDesc = mDescs[mIdx];
        if (mTitle || mDesc) {
          if (mTitle) setValue(mTitle, titleVal);
          if (mDesc) setValue(mDesc, textVal);
          if (mDesc) try { mDesc.blur(); } catch (e) {}
          await sleep(150);
          var clMem = await closePanels();
          window.__deepxInstructions = { title: titleVal, text: textVal, syncedAt: Date.now() };
          return {
            success: true,
            instructionsSynced: true,
            memory_entry: true,
            reused_entry: mExisting,
            prompt_box: clMem ? clMem.prompt_box : !!promptBox()
          };
        }
        await closePanels();
      }
      window.__deepxInstructions = { title: titleVal, text: textVal, syncedAt: Date.now() };
      return {
        success: true,
        instructionsSynced: true,
        stored: true,
        reason: "Instructions stored in session (UI instructions button not exposed by Google Flow in this view)"
      };
    }

    var titleSel = 'input.editable-text-input, input[placeholder*="title" i], input[aria-label*="title" i], input[type="text"], input:not([type])';
    var descSel = 'textarea.description-input, textarea[placeholder*="instruction" i], textarea[aria-label*="instruction" i], textarea, div[contenteditable="true"]';

    var titles = box.querySelectorAll(titleSel);
    var existing = Array.prototype.slice.call(titles).some(function (inp) { return norm(inp.value) === norm(titleVal); });

    if (!existing) {
      var add = box.querySelector('button.add-instruction-button, [class*="add-instruction"]') ||
                textButton(/^(\+ ?)?add (an )?instruction$/i, box) ||
                textButton(/^(\+ ?)?add (an )?instruction$/i);
      if (add) {
        mdcClick(add);
        await until(function () { return box.querySelector(descSel); }, 1200, 80);
        await sleep(100);
      }
    }

    titles = box.querySelectorAll(titleSel);
    var descs = box.querySelectorAll(descSel);
    var title = titles[titles.length - 1], desc = descs[descs.length - 1];

    if (existing) {
      for (var t = 0; t < titles.length; t++) {
        if (norm(titles[t].value) === norm(titleVal)) {
          title = titles[t];
          desc = descs[t] || desc;
          break;
        }
      }
    }

    if (title) setValue(title, titleVal);
    if (desc) setValue(desc, textVal);
    await sleep(150);

    var done = box.querySelector('button.done-button, [class*="done-button"], [class*="save-button"]') ||
               textButton(/^(done|save|confirm|apply)$/i, box);
    if (done && !isDisabled(done)) {
      mdcClick(done);
      await sleep(150);
    }

    var close = document.querySelector(".agent-panel-animation-container button[aria-label='Close'], button.header-action[aria-label='Close'], [role='dialog'] button[aria-label='Close']") ||
                findControl(/^close$/i, /^close$/, box) ||
                backButtonIn(box);
    if (close && shown(close)) {
      mdcClick(close);
      await sleep(80);
    }

    var cl = await closePanels();
    window.__deepxInstructions = { title: titleVal, text: textVal, syncedAt: Date.now() };
    return {
      success: !!(title || desc),
      instructionsSynced: !!(title || desc),
      reused_entry: existing,
      prompt_box: cl ? cl.prompt_box : !!promptBox()
    };
  }

  // ---------- Compact Agent replies (Nov 2026) ----------
  // Quick answers now appear right above the prompt box with "Read more" / "Use side panel".
  function textButton(re, root) {
    var list = (root || document).querySelectorAll("button, a, [role='button']");
    for (var i = 0; i < list.length; i++) if (shown(list[i]) && re.test(norm(list[i].innerText || list[i].getAttribute('aria-label')))) return list[i];
    return null;
  }
  function compactReply() {
    var direct = document.querySelector("flow-agent-quick-reply, flow-agent-inline-response, flow-agent-preview, [class*='agent-quick'], [class*='quick-answer'], [class*='agent-inline'], [class*='agent-preview']");
    if (direct && shown(direct)) return direct;
    var b = textButton(/^(read more|use side panel|open (in )?side panel)$/i);
    if (!b) return null;
    var el = b;
    for (var i = 0; i < 6 && el.parentElement; i++) { el = el.parentElement; if (norm(el.innerText).length > 40) break; }
    return el;
  }
  // "To open the expanded Agent side panel, select Expand" (in the Agent prompt box).
  var CHAT_SEL = '.agent-panel-animation-container, .agent-panel-wrapper, flow-agent-chat, flow-agent-side-panel, flow-agent-chat-message, flow-agent-message, .agent-message-container, .agent-side-panel, [class*="agent-side-panel"]';
  function fullChatOpen() {
    if (isAgentPanelOpen()) return true;
    var list = document.querySelectorAll(CHAT_SEL);
    for (var i = 0; i < list.length; i++) {
      var el = list[i];
      if (isPromptBoxHost(el) || !shown(el) || isPanelSlideOut(el)) continue;
      var r = el.getBoundingClientRect();
      if (r.width >= 120 && r.height >= 80) return true;
    }
    return false;
  }
  function expandButton() {
    var roots = uniqueRoots([promptRoot(), mainPromptRoot()]);
    for (var r = 0; r < roots.length; r++) {
      var found = findControl(/^(expand|expand agent|expand (agent )?(side )?panel|open (agent )?side panel)$/i, /^(open_in_full|expand_content|right_panel_open|left_panel_open|open_in_new_down|fullscreen|expand)$/, roots[r]);
      if (found) return found;
    }
    return textButton(/^(expand|use side panel|open (in )?side panel)$/i) || textButton(/^read more$/i);
  }
  async function openFullChat() {
    if (fullChatOpen()) return { open: true, already: true };
    var b = expandButton();
    if (!b) return { open: false, reason: 'Expand button not found. Location: Agent prompt box -> "Expand".' };
    mdcClick(b);
    if (await until(fullChatOpen, 1800, 60)) return { open: true, via: norm(ariaOf(b) || visibleText(b)) };
    return { open: false, clicked: norm(ariaOf(b) || visibleText(b)) };
  }

  // ---------- Sessions (expanded side panel -> Menu) ----------
  function sidePanel() {
    var open = openSidePanelEl();
    if (open) return open;
    var list = document.querySelectorAll('.agent-panel-animation-container, .agent-panel-wrapper, flow-agent-side-panel, flow-agent-chat, .agent-side-panel, [class*="agent-side-panel"], flow-agent-panel');
    for (var i = 0; i < list.length; i++) {
      if (shown(list[i]) && !isPanelSlideOut(list[i])) return list[i];
    }
    return null;
  }
  async function openSessionMenu() {
    var o = await openFullChat();
    if (!o.open) return { ok: false, reason: o.reason || 'Expanded Agent side panel did not open.' };
    if (textButton(/^create a new session$|^new session$/i)) return { ok: true };
    var sp = sidePanel();
    var menu = findControl(/^(menu|sessions|session history|show sessions|open session history)$/i, /^(menu|history|view_list|forum)$/, sp || undefined);
    if (!menu) return { ok: false, reason: 'Session "Menu" not found at the top of the expanded Agent side panel.' };
    mdcClick(menu);
    if (await until(function () { return textButton(/^create a new session$|^new session$/i); }, 1200, 60)) return { ok: true };
    return { ok: true, partial: true };
  }
  async function newSession() {
    var m = await openSessionMenu();
    if (!m.ok) return { success: false, reason: m.reason };
    var b = textButton(/^create a new session$|^new session$/i);
    if (!b) return { success: false, reason: '"Create a new session" not found in the session Menu.' };
    mdcClick(b);
    await sleep(250);
    return { success: true };
  }
  async function listSessions() {
    var m = await openSessionMenu();
    if (!m.ok) return { success: false, reason: m.reason };
    var pane = containerWithText(/create a new session/i) || sidePanel() || document;
    var items = Array.prototype.slice.call(pane.querySelectorAll("[role='menuitem'], [role='option'], [role='listitem'], li, a, button")).filter(shown)
      .map(function (el) { return visibleText(el); })
      .filter(function (t, i, arr) { return t && t.length < 120 && !/^(create a new session|new session|more|rename|delete|menu|close)$/i.test(t) && arr.indexOf(t) === i; });
    closeOverlay();
    return { success: true, sessions: items.slice(0, 50) };
  }
  async function openSession(name) {
    var m = await openSessionMenu();
    if (!m.ok) return { success: false, reason: m.reason };
    var want = norm(name).toLowerCase();
    var pane = containerWithText(/create a new session/i) || sidePanel() || document;
    var hit = Array.prototype.slice.call(pane.querySelectorAll("[role='menuitem'], [role='option'], [role='listitem'], li, a, button")).filter(shown)
      .find(function (el) { return visibleText(el).toLowerCase() === want; }) ||
      Array.prototype.slice.call(pane.querySelectorAll("[role='menuitem'], [role='option'], [role='listitem'], li, a, button")).filter(shown)
      .find(function (el) { return visibleText(el).toLowerCase().indexOf(want) >= 0; });
    if (!hit) { closeOverlay(); return { success: false, reason: 'Session not found: ' + name }; }
    mdcClick(hit);
    await sleep(250);
    return { success: true, opened: visibleText(hit) };
  }

  // ---------- Autopilot approvals + question resolver ----------
  var handled = new WeakSet();
  function approve(keywords, allowReply) {
    // Compact strip may hide approval cards / questions: expand it into the full side-panel chat.
    var cr = !fullChatOpen() && compactReply();
    if (cr && !handled.has(cr)) {
      handled.add(cr); // expand once per reply; never toggle it back and forth
      var sp = expandButton();
      if (sp) mdcClick(sp);
    }
    var cards = Array.prototype.slice.call(document.querySelectorAll('flow-agent-chat-message, flow-agent-message, .agent-message-container, .choice-container, flow-agent-approval-card, [class*="approval"], flow-agent-quick-reply, flow-agent-inline-response, [class*="agent-quick"], [class*="quick-answer"], [class*="agent-inline"]'));
    var scope = cards.length ? cards : [document];
    for (var c = 0; c < scope.length; c++) {
      var buttons = Array.prototype.slice.call(scope[c].querySelectorAll("button, [role='button'], div.option-row")).filter(shown);
      var always = buttons.find(function (b) { return !isDisabled(b) && !b.classList.contains('read-only') && /always approve/i.test(b.innerText || ''); });
      if (always) { mdcClick(always); return { approved: true, type: 'always_approve', label: norm(always.innerText) }; }
      var appr = buttons.find(function (b) { var t = norm(b.innerText).toLowerCase(); return !isDisabled(b) && !b.classList.contains('read-only') && /^(✓ )?approve( and generate)?$/.test(t); });
      if (appr) { mdcClick(appr); return { approved: true, type: 'approve', label: norm(appr.innerText) }; }
    }
    var choices = document.querySelectorAll(".choice-container, [class*='choice-container']");
    for (var i = 0; i < choices.length; i++) {
      var box = choices[i];
      if (handled.has(box) || box.getAttribute('data-deepx-handled') === 'true') continue;
      var opts = Array.prototype.slice.call(box.querySelectorAll(".option-row:not(.read-only):not(.selected), mat-radio-button:not(.mat-mdc-radio-checked), [role='radio'][aria-checked='false']"));
      if (!opts.length) continue;
      var best = null;
      if (keywords && keywords.length > 2) {
        var kw = keywords.toLowerCase().split(/\s+/).filter(function (w) { return w.length > 2; });
        best = opts.find(function (o) { var t = (o.innerText || '').toLowerCase(); return kw.some(function (k) { return t.indexOf(k) >= 0; }); });
      }
      var pick = best || opts[0];
      handled.add(box); box.setAttribute('data-deepx-handled', 'true');
      mdcClick(pick.querySelector("input[type='radio']") || pick);
      return { approved: true, type: 'interactive_choice', label: norm(pick.innerText).replace(/radio_button_\w+/g, '').trim() || 'Option 1' };
    }
    var confirm = document.querySelector('.cdk-overlay-pane button.mat-primary, .cdk-overlay-pane button.mat-mdc-unelevated-button');
    if (confirm && /confirm|continue|generate/i.test(confirm.innerText || '') && !isDisabled(confirm)) { mdcClick(confirm); return { approved: true, type: 'dialog_confirm', label: norm(confirm.innerText) }; }

    var msgs = document.querySelectorAll('flow-agent-chat-message, flow-agent-message, .agent-message-container');
    var last = msgs[msgs.length - 1] || compactReply();
    if (allowReply !== false && last && !handled.has(last) && last.getAttribute('data-deepx-handled') !== 'true' && !busy().isBusy) {
      var isUser = last.classList.contains('user-message') || !!last.querySelector('.user-message, [data-author="user"]');
      var text = norm(last.innerText);
      if (!isUser && text.length > 15) {
        var limitQ = /\b(?:up to 24|exceeds this 24|24-item limit|24 items per request|would you like to start with|first set of)\b/i.test(text);
        var generalQ = /\?/.test(text) && /\b(?:start|proceed|generate|first set|which option|should I|do you want|shall I|would you like)\b/i.test(text);
        if (limitQ || generalQ) {
          var reply = 'Yes, proceed now exactly as requested. Generate every listed item immediately without further questions.';
          var m = text.match(/(\d+\s*(?:letters?|images?|items?|videos?|clips?)\s*(?:\([^\)]+\))?)/i);
          if (limitQ && m) reply = 'Yes, start with ' + norm(m[1]) + ' now. Do not ask again; the remaining items will be sent in the next message.';
          handled.add(last); last.setAttribute('data-deepx-handled', 'true');
          return { approved: false, needs_reply: true, type: 'text_question', question: text.slice(0, 240), reply: reply };
        }
      }
    }
    return { approved: false };
  }

  // ---------- Prompt box + submit ----------
  var PANEL_SEL = '.instructions-container, flow-agent-settings, [class*="agent-settings"], [class*="settings-panel"], .cdk-overlay-pane, mat-dialog-container, flow-character-editor, flow-character-studio, flow-character-prompt-box, [class*="character-editor"]';
  function inPanel(el) { return !!(el && el.closest && el.closest(PANEL_SEL)); }
  function isSubEditorView() {
    if (/\/(character|edit|studio)(\/|$|\?|#)/i.test(location.href || '')) return true;
    var charEl = document.querySelector("flow-character-editor, flow-character-studio, flow-character-prompt-box, [class*='character-editor'], textarea[placeholder*='character acts' i]");
    return !!(charEl && shown(charEl));
  }
  function promptBox(preferMain) {
    if (isSubEditorView()) return null;
    if (!preferMain) {
      var side = openSidePanelEl();
      if (side) {
        var sideBoxes = side.querySelectorAll("div.ProseMirror[contenteditable='true'], flow-rich-text-editor div[role='textbox'], [contenteditable='true'][role='textbox'], textarea");
        for (var s = 0; s < sideBoxes.length; s++) if (shownEditor(sideBoxes[s]) && !inPanel(sideBoxes[s])) return sideBoxes[s];
      }
    }
    var pm = document.querySelectorAll('div.ProseMirror[contenteditable="true"]');
    for (var i = 0; i < pm.length; i++) {
      if (shownEditor(pm[i]) && !inPanel(pm[i]) && (!preferMain || (!pm[i].closest(SIDE_PANEL_SEL) && !pm[i].closest('.agent-panel-prompt-box, flow-agent-prompt-box')))) return pm[i];
    }
    var sel = preferMain
      ? "flow-prompt-box [contenteditable='true'], flow-base-prompt-box [contenteditable='true'], flow-rich-text-editor div[role='textbox'], [contenteditable='true'][role='textbox'], flow-prompt-box textarea, flow-base-prompt-box textarea"
      : "flow-rich-text-editor div[role='textbox'], flow-prompt-box [contenteditable='true'], flow-base-prompt-box [contenteditable='true'], .agent-panel-prompt-box [contenteditable='true'], [contenteditable='true'][role='textbox'], flow-prompt-box textarea, flow-base-prompt-box textarea, .agent-panel-prompt-box textarea";
    var list = document.querySelectorAll(sel);
    for (var j = 0; j < list.length; j++) {
      if (shownEditor(list[j]) && !inPanel(list[j]) && (!preferMain || (!list[j].closest(SIDE_PANEL_SEL) && !list[j].closest('.agent-panel-prompt-box, flow-agent-prompt-box')))) return list[j];
    }
    return null;
  }
  // Close Agent Settings / Agent Instructions / any overlay that covers the prompt box.
  function backButtonIn(root) {
    if (!root) return null;
    return Array.prototype.slice.call(root.querySelectorAll('button')).find(function (b) {
      if (!shown(b)) return false;
      var ic = iconText(b), aria = (b.getAttribute('aria-label') || '').toLowerCase();
      return /arrow_back|chevron_left|close/.test(ic) || /^(back|close|go back|done)$/.test(aria);
    }) || null;
  }
  async function closePanels() {
    var closed = [];
    for (var round = 0; round < 4; round++) {
      var sp = settingsPanel(), ip = document.querySelector('.instructions-container');
      var open = (sp && shown(sp) && !isPanelSlideOut(sp) && /confirm before generating|image defaults|video defaults/i.test(sp.innerText || '')) ? sp : (ip && shown(ip) ? ip : null);
      var bd = document.querySelector('.cdk-overlay-backdrop');
      if (!open && !(bd && shown(bd)) && promptBox()) break;
      if (bd && shown(bd)) { bd.click(); closed.push('overlay'); }
      else if (open) {
        var host = open.closest('.agent-panel-animation-container, .agent-panel-wrapper, flow-agent-side-panel, [class*="agent-panel"]') || open;
        var save = open.querySelector('button.settings-save-button');
        if (save && !isDisabled(save)) { mdcClick(save); closed.push('save'); await sleep(80); }
        var back = backButtonIn(open) || backButtonIn(host);
        if (back) { mdcClick(back); closed.push('back'); }
        else { document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', keyCode: 27, bubbles: true, cancelable: true })); closed.push('escape'); }
      } else {
        document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', keyCode: 27, bubbles: true, cancelable: true })); closed.push('escape');
      }
      await until(function () { return !!promptBox(); }, 500, 50);
    }
    return { closed: closed, prompt_box: !!promptBox() };
  }
  async function ensurePromptBox(preferMain) {
    var el = promptBox(preferMain);
    if (el) return el;
    await closePanels();
    return await until(function () { return promptBox(preferMain); }, 1000, 50);
  }
  function isNonSubmitButton(x) {
    if (!x) return true;
    var aria = norm((x.getAttribute('aria-label') || '') + ' ' + (x.getAttribute('mattooltip') || x.getAttribute('title') || '')).toLowerCase();
    var ic = iconText(x);
    var cls = String(x.className || '').toLowerCase();
    var txt = norm(x.innerText || x.textContent || '').toLowerCase();
    if (x.getAttribute('role') === 'switch' || /(agent|spark)[-_]?(switch|toggle)/.test(cls)) return true;
    if (/^(add|close|clear|cancel|settings|tune|expand|collapse|stop|microphone|mic|attach|help|spark|auto_awesome|wand)$/.test(ic.trim())) return true;
    if (/add ingredient|add media|settings|clear|close|dismiss|expand|minimize|collapse|instructions|spark|agent mode|stop/i.test(aria) || txt === 'agent') return true;
    if (txt === '×' || txt === 'x' || txt === '+') return true;
    return false;
  }
  function submitButton(preferMain, skipSwitchLookup) {
    var sw = skipSwitchLookup ? null : sparkSwitch(true);
    var pb = promptBox(preferMain);
    var boxSel = preferMain ? 'flow-prompt-box, flow-base-prompt-box, form, div.prompt-box' : '.agent-panel-prompt-box, flow-agent-prompt-box, flow-prompt-box, flow-base-prompt-box, .agent-prompt-box, form, div.prompt-box';
    var near = pb && pb.closest(boxSel);
    var roots = [];
    if (near) roots.push(near);
    // Also inspect immediate composer ancestors of pb (up to 5 levels, avoiding whole chat history)
    var cur = pb && pb.parentElement;
    for (var lvl = 0; lvl < 5 && cur && cur !== document.body; lvl++, cur = cur.parentElement) {
      if (cur.querySelector('.agent-message-container, flow-agent-chat-message') && roots.length > 0) break;
      if (roots.indexOf(cur) < 0 && cur.querySelector('button')) roots.push(cur);
    }
    var fallbackBox = document.querySelector(preferMain ? 'flow-prompt-box, flow-base-prompt-box' : '.agent-panel-prompt-box, flow-agent-prompt-box, flow-prompt-box, flow-base-prompt-box, .agent-prompt-box');
    if (fallbackBox && shown(fallbackBox) && (!preferMain || !fallbackBox.closest(SIDE_PANEL_SEL)) && roots.indexOf(fallbackBox) < 0) roots.push(fallbackBox);
    if (!preferMain || roots.length === 0) roots.push(document);

    var firstDisabled = null;
    for (var r = 0; r < roots.length; r++) {
      if (!roots[r]) continue;
      var btns = Array.prototype.filter.call(roots[r].querySelectorAll('button'), function (x) { return shown(x) && x !== sw; });
      var pick = btns.find(function (x) {
        return !isNonSubmitButton(x) && !isDisabled(x) && x.matches("button.generate-icon-button, button[aria-label='Start generation'], button[aria-label*='generat' i], button[aria-label*='send' i], button[aria-label*='submit' i], button[aria-label*='create' i], div.submit-controls button[type='submit'], button.submit-button");
      }) || btns.find(function (x) {
        if (isNonSubmitButton(x) || isDisabled(x)) return false;
        var ic = iconText(x);
        return /(^|\s)(arrow_forward|arrow_right_alt|east|send|arrow_upward)(\s|$)/.test(ic);
      });
      if (pick) return pick;

      if (r <= 2) {
        var candidates = btns.filter(function (x) { return !isNonSubmitButton(x) && !isDisabled(x) && (x.querySelector('svg, mat-icon, i') || x.type === 'submit'); });
        if (candidates.length) {
          candidates.sort(function (a, c) { return c.getBoundingClientRect().right - a.getBoundingClientRect().right; });
          return candidates[0];
        }
      }
      if (!firstDisabled) {
        firstDisabled = btns.find(function (x) {
          return !isNonSubmitButton(x) && (x.matches("button.generate-icon-button, button[aria-label='Start generation'], button[aria-label*='generat' i], button[aria-label*='send' i], button[aria-label*='submit' i], button[aria-label*='create' i], div.submit-controls button[type='submit'], button.submit-button") || /(^|\s)(arrow_forward|arrow_right_alt|east|send|arrow_upward)(\s|$)/.test(iconText(x)));
        }) || null;
      }
    }
    return firstDisabled;
  }
  function normPasted(t) { return String(t || '').replace(/[\u200B-\u200D\uFEFF]/g, '').replace(/\s+/g, ' ').trim(); }
  function boxValue(el) { return normPasted(el.tagName === 'TEXTAREA' || el.tagName === 'INPUT' ? el.value : (el.innerText || el.textContent)); }
  function pasted(el, text, keepChips) {
    var v = boxValue(el), t = normPasted(text);
    if (!t) return true;
    var maxRatio = keepChips ? 2.2 : 1.15;
    var maxSlack = keepChips ? 120 : 8;
    if (v.length < t.length * 0.85 || v.length > t.length * maxRatio + maxSlack) return false;
    var head = t.slice(0, Math.min(28, t.length)), tail = t.slice(-Math.min(24, t.length));
    return v.indexOf(head) >= 0 && (v.indexOf(tail) >= 0 || t.indexOf('@') >= 0);
  }
  function clearBox(el, keepInlineChips) {
    el.focus();
    if (el.tagName === 'TEXTAREA' || el.tagName === 'INPUT') { el.select(); document.execCommand('delete', false); if (el.value) setValue(el, ''); return; }
    var chipSel = 'flow-ingredient-chip, [data-type="mention"], [contenteditable="false"]';
    if (keepInlineChips && el.querySelector(chipSel)) {
      Array.prototype.slice.call(el.childNodes).forEach(function (node) {
        var hasChip = node.nodeType === 1 && (node.matches(chipSel) || node.querySelector(chipSel));
        if (!hasChip) node.remove();
      });
      var pTail = document.createElement('p');
      pTail.appendChild(document.createElement('br'));
      el.appendChild(pTail);
      var rangeTail = document.createRange(); rangeTail.selectNodeContents(pTail); rangeTail.collapse(true);
      var selTail = getSelection(); selTail.removeAllRanges(); selTail.addRange(rangeTail);
      return;
    }
    var range = document.createRange(); range.selectNodeContents(el);
    var sel = getSelection(); sel.removeAllRanges(); sel.addRange(range);
    document.execCommand('delete', false);
    if (boxValue(el).length > 0) {
      if (typeof el.replaceChildren === 'function') el.replaceChildren();
      else while (el.firstChild) el.removeChild(el.firstChild);
      var pEmpty = document.createElement('p');
      pEmpty.appendChild(document.createElement('br'));
      el.appendChild(pEmpty);
      var r2 = document.createRange(); r2.selectNodeContents(pEmpty); r2.collapse(true);
      sel.removeAllRanges(); sel.addRange(r2);
    }
  }
  function selectAll(el) {
    el.focus();
    if (el.tagName === 'TEXTAREA' || el.tagName === 'INPUT') { el.select(); return; }
    var range = document.createRange(); range.selectNodeContents(el);
    var sel = getSelection(); sel.removeAllRanges(); sel.addRange(range);
  }
  // Instant paste with safe clearing of prior text (preserves inline chips when keepChips=true; external Flow ingredient chips are outside ProseMirror)
  async function fillPrompt(text, opts) {
    opts = opts || {};
    var keepChips = !!opts.keepChips;
    var preferMain = !!opts.preferMain;
    window.__agFlowExpect = null;
    text = String(text || '');
    var el = await ensurePromptBox(preferMain);
    if (!el) return { ok: false, error: 'Prompt box not found on the Flow canvas (a panel may be covering it).' };
    try { el.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'instant' }); } catch (e) {}
    var method = 'none';
    if (el.tagName === 'TEXTAREA' || el.tagName === 'INPUT') {
      el.focus(); el.select(); document.execCommand('insertText', false, text); method = 'insertText';
      if (!pasted(el, text, keepChips)) { setValue(el, text); method = 'setValue'; }
    } else {
      clearBox(el, keepChips);
      var dt = new DataTransfer(); dt.setData('text/plain', text);
      el.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true }));
      method = 'paste';
      if (!pasted(el, text, keepChips)) await sleep(15);
      if (!pasted(el, text, keepChips)) {
        clearBox(el, keepChips);
        el.focus();
        document.execCommand('insertText', false, text);
        if (!pasted(el, text, keepChips)) {
          el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: text }));
        }
        method = 'insertText';
        if (!pasted(el, text, keepChips)) await sleep(20);
      }
      if (!pasted(el, text, keepChips)) {
        clearBox(el, keepChips);
        var chipSel = 'flow-ingredient-chip, [data-type="mention"], [contenteditable="false"]';
        var preserved = keepChips ? Array.prototype.filter.call(el.childNodes, function (n) { return n.nodeType === 1 && (n.matches(chipSel) || n.querySelector(chipSel)); }) : [];
        if (!preserved.length) {
          if (typeof el.replaceChildren === 'function') el.replaceChildren();
          else while (el.firstChild) el.removeChild(el.firstChild);
        }
        text.split('\n').forEach(function (line) {
          var pEl = document.createElement('p');
          if (line) pEl.textContent = line; else pEl.appendChild(document.createElement('br'));
          el.appendChild(pEl);
        });
        el.dispatchEvent(new InputEvent('beforeinput', { bubbles: true, cancelable: true, inputType: 'insertFromPaste', data: text }));
        el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertFromPaste', data: text }));
        el.dispatchEvent(new Event('change', { bubbles: true }));
        method = 'dom';
        if (!pasted(el, text, keepChips)) await sleep(20);
      }
      el.dispatchEvent(new Event('input', { bubbles: true }));
    }
    var ok = pasted(el, text, keepChips);
    return { ok: ok, length: boxValue(el).length, expected: normPasted(text).length, method: method, error: ok ? null : 'Prompt text did not stick in the Flow prompt box.' };
  }
  async function submitPoint(opts) {
    var preferMain = !!(opts && opts.preferMain);
    var btn = null, nudged = false, end = Date.now() + 2400;
    while (Date.now() < end) {
      btn = submitButton(preferMain);
      if (btn && !isDisabled(btn)) break;
      if (!nudged) {
        nudged = true;
        var pb = promptBox(preferMain);
        if (pb) {
          pb.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: '' }));
          pb.dispatchEvent(new KeyboardEvent('keyup', { key: ' ', code: 'Space', bubbles: true }));
        }
      }
      await sleep(25);
    }
    if (!btn) return { found: false, error: 'Submit button not found.' };
    if (isDisabled(btn)) return { found: true, disabled: true, error: 'Submit button stayed disabled.' };
    var p = tapPoint(btn);
    p.found = true; p.disabled = false;
    return p;
  }
  async function clickSubmit(waitMs, opts) {
    var preferMain = !!(opts && opts.preferMain);
    var btn = null, nudged = false, end = Date.now() + (waitMs || 2500);
    while (Date.now() < end) {
      btn = submitButton(preferMain);
      if (btn && !isDisabled(btn)) break;
      if (!nudged) {
        nudged = true;
        var pb = promptBox(preferMain);
        if (pb) {
          pb.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: '' }));
          pb.dispatchEvent(new KeyboardEvent('keyup', { key: ' ', code: 'Space', bubbles: true }));
        }
      }
      await sleep(25);
    }
    if (!btn) return { ok: false, error: 'Submit button not found.' };
    if (isDisabled(btn)) return { ok: false, disabled: true, error: 'Submit button remained disabled.' };
    try { btn.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'instant' }); } catch (e) {}
    mdcClick(btn);
    return { ok: true, label: norm(ariaOf(btn) || visibleText(btn) || iconText(btn)) };
  }
  function pressEnter(opts) {
    var preferMain = !!(opts && opts.preferMain);
    var el = promptBox(preferMain) || document.activeElement || document.body;
    var ev = { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true, cancelable: true };
    try { if (el.focus) el.focus(); } catch (e) {}
    el.dispatchEvent(new KeyboardEvent('keydown', ev));
    el.dispatchEvent(new KeyboardEvent('keypress', ev));
    el.dispatchEvent(new KeyboardEvent('keyup', ev));
    return { ok: true };
  }
  function tileStats() {
    var tiles = document.querySelectorAll('flow-grid-tile-container, flow-tile-container, flow-media-tile, flow-video-tile, flow-image-tile');
    var genTileCount = 0;
    for (var i = 0; i < tiles.length; i++) {
      var t = tiles[i].innerText || '';
      if (/(?:^|\s)(?:[0-9]|[1-9][0-9])%|generating|rendering|queued|starting|preparing|in queue/i.test(t) || tiles[i].querySelector('mat-progress-bar, mat-spinner, .progress-bar, .generating')) {
        genTileCount++;
      }
    }
    return { tileCount: tiles.length, genTileCount: genTileCount, hasGenTile: genTileCount > 0 };
  }
  function busy(opts) {
    var preferMain = !!(opts && opts.preferMain);
    var stop = document.querySelector("button.stop-icon-button, button.stop-button, button[aria-label*='stop' i]");
    var streaming = !!document.querySelector('flow-agent-message.streaming, .agent-streaming, flow-agent-chat mat-spinner, flow-agent-chat mat-progress-spinner, [class*="agent-quick"] mat-spinner, [class*="agent-quick"] mat-progress-spinner, [class*="agent-inline"] mat-progress-bar, [class*="thinking"]');
    var sb = submitButton(preferMain);
    var box = promptBox(preferMain);
    var boxText = box ? norm(box.tagName === 'TEXTAREA' || box.tagName === 'INPUT' ? box.value : box.innerText) : '';
    var ts = tileStats();
    var cr = compactReply();
    return {
      isBusy: !!(stop && shown(stop)) || streaming,
      hasSubmit: !!sb && !isDisabled(sb),
      boxEmpty: !boxText,
      boxText: boxText.slice(0, 200),
      hasGenTile: ts.hasGenTile,
      genTileCount: ts.genTileCount,
      tileCount: ts.tileCount,
      compactReply: cr ? norm(cr.innerText).slice(0, 300) : null,
      agentMessages: document.querySelectorAll('flow-agent-chat-message, flow-agent-message, .agent-message-container').length
    };
  }

  // ---------- "Unusual activity / extension" block detector ----------
  function noticeTexts() {
    var out = [];
    var nodes = document.querySelectorAll(NOTICE_SEL);
    for (var i = 0; i < nodes.length && out.length < 60; i++) {
      var t = norm(nodes[i].innerText || nodes[i].textContent);
      if (t && t.length < 600 && BLOCK_RE.test(t) && out.indexOf(t) < 0) out.push(t);
    }
    return out;
  }
  function blockMark() { return { texts: noticeTexts(), at: Date.now() }; }
  function blockScan(mark) {
    var before = (mark && mark.texts) || [];
    var now = noticeTexts();
    var fresh = now.filter(function (t) { return before.indexOf(t) < 0; });
    return { blocked: fresh.length > 0, texts: fresh.slice(0, 5), all: now.slice(0, 5) };
  }
  function isBlockText(t) { return BLOCK_RE.test(String(t || '')); }

  // ---------- Project asset search (Nov 2026: exact matches first, then "Similar results") ----------
  function rawSearchInput() {
    var list = document.querySelectorAll("input.search-input, input[type='search'], input[placeholder*='search' i], input[aria-label*='search' i], textarea[placeholder*='search' i]");
    for (var i = 0; i < list.length; i++) if (!list[i].closest('flow-add-menu-popover-content, .cdk-overlay-pane')) return list[i];
    return null;
  }
  function searchInput() {
    var el = rawSearchInput();
    if (!el) return null;
    return shown(el) ? el : null;
  }
  function tileInfo(t) {
    var img = t.querySelector('img'), vid = t.querySelector('video');
    var link = t.querySelector('a[href]');
    var href = link ? link.getAttribute('href') : '';
    var idm = (href || '').match(/\/(?:edit|media|asset|tile)s?\/([\w-]{6,})/i);
    return {
      id: t.getAttribute('data-tile-id') || t.getAttribute('data-media-id') || (idm && idm[1]) || null,
      type: vid ? 'video' : 'image',
      name: norm(t.getAttribute('aria-label') || t.getAttribute('title') || (img && img.alt) || t.innerText).slice(0, 160) || null,
      thumbnail: (img && img.src) || (vid && (vid.poster || vid.src)) || null,
      href: href || null
    };
  }
  async function searchAssets(query, opts) {
    opts = opts || {};
    var input = searchInput();
    if (!input) {
      var container = document.querySelector('.search-input-container');
      var btn = container || Array.prototype.slice.call(document.querySelectorAll('button')).find(function (b) {
        return shown(b) && (/search/i.test(b.getAttribute('aria-label') || '') || /^search$/.test(iconText(b).trim()));
      });
      if (btn) mdcClick(btn);
      var raw = rawSearchInput();
      if (raw) { try { raw.focus(); } catch (_) {} }
      for (var i = 0; i < 6 && !input; i++) {
        await sleep(50);
        input = searchInput();
        if (!input && raw && raw.getBoundingClientRect().width > 10) input = raw;
      }
    }
    if (!input) return { success: false, error: 'Project search box not found. Open a Flow project first.' };
    input.focus();
    setValue(input, String(query || ''));
    var ev = { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true, cancelable: true };
    input.dispatchEvent(new KeyboardEvent('keydown', ev)); input.dispatchEvent(new KeyboardEvent('keyup', ev));
    var wait = Math.max(450, Math.min(15000, opts.waitMs || 1800));
    var t0 = Date.now(), lastCount = -1, stable = 0;
    var tileSel = 'flow-grid-tile-container, flow-tile-container, [data-tile-id], [data-media-id]';
    while (Date.now() - t0 < wait) { // wait until results settle
      await sleep(150);
      var c = document.querySelectorAll(tileSel).length;
      if (c === lastCount) { if (++stable >= 2 && Date.now() - t0 > 450) break; } else { stable = 0; lastCount = c; }
    }
    var tiles = Array.prototype.filter.call(document.querySelectorAll(tileSel), shown);
    // Find a "Similar results" heading: tiles after it in document order are similar, before it exact.
    var heading = null;
    var hs = document.querySelectorAll('h1, h2, h3, h4, h5, [role="heading"], .section-header, [class*="section-title"], [class*="similar"], span, div');
    for (var h = 0; h < hs.length; h++) {
      var tx = norm(hs[h].childElementCount <= 2 ? hs[h].innerText : '');
      if (/^similar( results)?$/i.test(tx) && shown(hs[h])) { heading = hs[h]; break; }
    }
    var exact = [], similar = [];
    for (var k = 0; k < tiles.length && exact.length + similar.length < (opts.limit || 60); k++) {
      var info = tileInfo(tiles[k]);
      var after = heading && (heading.compareDocumentPosition(tiles[k]) & Node.DOCUMENT_POSITION_FOLLOWING);
      (after ? similar : exact).push(info);
    }
    var empty = /no (results|assets) found/i.test(norm(document.body.innerText));
    return { success: true, query: query, exact: exact, similar: similar, similar_section_found: !!heading, no_results: empty || !tiles.length };
  }
  function clearSearch() {
    var input = searchInput();
    if (!input) return { cleared: false };
    setValue(input, '');
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', code: 'Escape', bubbles: true, cancelable: true }));
    return { cleared: true };
  }

  function getCompletedTiles(mediaType) {
    var tiles = document.querySelectorAll("flow-grid-tile-container, flow-video-tile, flow-image-tile, cdk-virtual-scroll-viewport [role='gridcell'], [class*='tile-container']");
    var list = [];
    for (var i = 0; i < tiles.length; i++) {
      var info = tileInfo(tiles[i]);
      var text = (tiles[i].innerText || "").trim();
      var isGenerating = /generating|rendering|queued|starting|preparing|in queue/i.test(text) ||
        /(?:^|\s)(?:[0-9]|[1-9][0-9])%/.test(text) ||
        !!tiles[i].querySelector("mat-progress-bar, mat-spinner, [role='progressbar'], .progress-bar, .spinner, .generating");
      var isFailed = /failed|error|unable to generate|policy|violat/i.test(text);
      if (!isGenerating && !isFailed) {
        if (!mediaType || info.type === mediaType) {
          list.push(info);
        }
      }
    }
    return list;
  }

  window.__deepxAgentRes = window.__deepxAgentRes || {};
  function invoke(key, method, args) {
    var api = window.__deepxAgent;
    var fn = api && api[method];
    if (typeof fn !== 'function') return { done: true, error: 'Unknown agent method: ' + method };
    try {
      var out = fn.apply(null, args || []);
      if (out && typeof out.then === 'function') {
        window.__deepxAgentRes[key] = { done: false };
        out.then(function (val) {
          window.__deepxAgentRes[key] = { done: true, value: val };
        }, function (err) {
          window.__deepxAgentRes[key] = { done: true, error: String((err && err.message) || err) };
        });
        return { done: false };
      }
      return { done: true, value: out };
    } catch (e) {
      return { done: true, error: String((e && e.message) || e) };
    }
  }
  function poll(key) {
    var r = window.__deepxAgentRes && window.__deepxAgentRes[key];
    if (!r) return { done: true, error: 'unknown agent request' };
    if (r.done) delete window.__deepxAgentRes[key];
    return r;
  }

  window.__deepxAgent = {
    v: VERSION, invoke: invoke, poll: poll,
    status: status, setAgent: setAgent, configure: configure, syncInstructions: syncInstructions,
    approve: approve, fillPrompt: fillPrompt, submitPoint: submitPoint, clickSubmit: clickSubmit,
    pressEnter: pressEnter, busy: busy, blockMark: blockMark, blockScan: blockScan, isBlockText: isBlockText,
    openFullChat: openFullChat, compactReply: function () { var c = compactReply(); return c ? norm(c.innerText).slice(0, 2000) : null; },
    searchAssets: searchAssets, clearSearch: clearSearch, getCompletedTiles: getCompletedTiles, closePanels: closePanels, ensurePromptBox: function () { return ensurePromptBox().then(function (el) { return { ok: !!el }; }); },
    openSettings: function () { return openSettings().then(function (p) { return { open: !!p }; }); },
    newSession: newSession, listSessions: listSessions, openSession: openSession,
    agentToggle: agentPill, agentActive: agentActive
  };
})();
