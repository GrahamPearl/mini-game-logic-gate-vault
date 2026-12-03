import glob, sys

cands = glob.glob('index.html', recursive=True) + glob.glob('/versions/logicgate_vault_breaker_v3.html', recursive=True)
if not cands:
    sys.exit('source not found')
s = open(cands[0], encoding='utf-8').read()

def rep(old, new, count=1):
    global s
    assert s.count(old) == count, (s.count(old), old[:70])
    s = s.replace(old, new)

# ---- versioning / storage keys
s = s.replace('Vault Breaker v3', 'Vault Breaker v4').replace('LogicGate v3', 'LogicGate v4').replace('logicgate_v3_', 'logicgate_v4_')
s = s.replace('Offline Classroom &amp; Assessment Edition', 'Offline Classroom &amp; Assessment Edition (Secure Markbook)')

# ---- Integrity + LevelCols helpers
rep('const ArtRegistry = (() => {', r'''const Integrity = (() => {
  // Tamper-evidence for receipts: a deterrent against casual edits, not cryptographic security.
  const SALT = 'LGVB4-classroom-receipt';
  function h(str) {
    let h1 = 0xdeadbeef, h2 = 0x41c6ce57;
    for (let i = 0; i < str.length; i++) {
      const ch = str.charCodeAt(i);
      h1 = Math.imul(h1 ^ ch, 2654435761);
      h2 = Math.imul(h2 ^ ch, 1597334677);
    }
    h1 = Math.imul(h1 ^ (h1 >>> 16), 2246822507) ^ Math.imul(h2 ^ (h2 >>> 13), 3266489909);
    h2 = Math.imul(h2 ^ (h2 >>> 16), 2246822507) ^ Math.imul(h1 ^ (h1 >>> 13), 3266489909);
    return (4294967296 * (2097151 & h2) + (h1 >>> 0)).toString(36);
  }
  const body = p => JSON.stringify([p.student, p.summary, p.levels, !!p.assessmentMode, p.exportedAt]);
  return { sign: p => h(SALT + body(p)), verify: p => p.integrity === h(SALT + body(p)) };
})();

const LevelCols = {
  headers: () => LEVELS.flatMap(l => [`L${l.id}_Score`, `L${l.id}_Fails`, `L${l.id}_Secs`, `L${l.id}_Hint`]),
  values: (levels) => LEVELS.flatMap(l => {
    const r = (levels || []).find(x => x.levelId === l.id) || {};
    return [r.earnedScore || 0, r.failedAttempts == null ? '' : r.failedAttempts,
            r.timeSeconds == null ? '' : r.timeSeconds, r.solutionViewed == null ? '' : (r.solutionViewed ? 1 : 0)];
  })
};

const ArtRegistry = (() => {''')

# ---- scoring: fix double-counted time, add speed bonus
rep("    rec.timeSeconds += timeSeconds;\n", "")
rep("return Math.max(10, base + efficiencyBonus - failPenalty - timePenalty - hintPenalty);",
    "const speedBonus = (timeSeconds > 0 && timeSeconds <= level.parSeconds / 2) ? Math.round(base * 0.1) : 0;\n    return Math.max(10, base + efficiencyBonus + speedBonus - failPenalty - timePenalty - hintPenalty);")

# ---- per-admin sessions (no score carry-over between learners on one browser)
rep("const STORAGE_KEY = 'logicgate_v4_student_session';",
    "const STORAGE_KEY = 'logicgate_v4_student_session';\n  const ALL_KEY = 'logicgate_v4_sessions';")
rep("      localStorage.setItem(STORAGE_KEY, JSON.stringify(session));",
    """      localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
      if (session.student.adminNo) {
        const all = JSON.parse(localStorage.getItem(ALL_KEY) || '{}');
        all[session.student.adminNo] = session;
        localStorage.setItem(ALL_KEY, JSON.stringify(all));
      }""")
rep("    session.student = { adminNo, fullName, classGroup };\n    save();",
    """    if (adminNo !== session.student.adminNo) {
      let all = {};
      try { all = JSON.parse(localStorage.getItem(ALL_KEY) || '{}'); } catch (e) { /* ignore */ }
      session = all[adminNo] || { student: {}, records: {}, practiceCompleted: 0 };
    }
    session.student = { adminNo, fullName, classGroup };
    save();""")
rep("  function openLoginModal() {",
    "  function openLoginModal() {\n    if (TeacherHub.isAssessmentMode() && isValidAdminNo(session.student.adminNo)) { ConsoleLogger.log('Learner details are locked during Test Mode.', 'log-warn'); return; }")

# ---- signed payload
rep("  function getSummaryPayload() {",
    "  function getSummaryPayload() {\n    const p = buildPayload();\n    p.integrity = Integrity.sign(p);\n    return p;\n  }\n\n  function buildPayload() {")

# ---- student CSV: per-level fails/time/hint columns; expose triggerDownload (v3 master export crashed without it)
rep("...p.levels.map(l => `L${l.levelId}_Score`), 'ExportedAt'", "...LevelCols.headers(), 'ExportedAt'")
rep("      ...p.levels.map(l => l.earnedScore),\n      p.exportedAt", "      ...LevelCols.values(p.levels),\n      p.exportedAt")
rep("return { openExportModal, downloadJSON, downloadCSV, copyReceiptText };",
    "return { openExportModal, triggerDownload, downloadJSON, downloadCSV, copyReceiptText };")

# ---- teacher PIN no longer displayed; changeable
rep("const TEACHER_PIN = '1234';", "const PIN_KEY = 'logicgate_v4_teacher_pin';\n  const getPin = () => localStorage.getItem(PIN_KEY) || '1234';")
rep("if (pin === TEACHER_PIN) {", "if (pin === getPin()) {")
rep(" (Default PIN: <strong>1234</strong>)", "")
rep("Incorrect PIN (Default: 1234).", "Incorrect PIN.")

# ---- hub HTML
rep('accept=".json" multiple', 'accept=".json,.csv" multiple')
rep('Import Student .JSON Files (Multiple)', 'Import Student .JSON / .CSV Files (Multiple)')
rep('<button class="reset-btn" onclick="TeacherHub.clearHubRecords()">Clear Table</button>',
    '<button class="reset-btn" onclick="TeacherHub.clearHubRecords()">Clear Table</button>\n        <button onclick="TeacherHub.changePin()">🔑 Change PIN</button>')
rep('''<input id="hubPasteInput" class="ui-input" style="flex:1;" placeholder='Paste {"schemaVersion":"1.0", ...} here' />''',
    '<textarea id="hubPasteInput" class="ui-textarea" rows="2" style="flex:1;" placeholder="Paste student JSON receipt(s) or CSV rows here"></textarea>')
rep('<div style="max-height:260px; overflow:auto;', '<div id="hubSummary" class="briefing"></div>\n      <div style="max-height:260px; overflow:auto;')

# ---- Level Editor requires teacher unlock
rep("  function openEditor() {\n", "  function openEditor() {\n    if (!TeacherHub.isUnlocked()) { ConsoleLogger.log('Level Editor needs the teacher: unlock 🏫 Teacher Hub with the PIN first.', 'log-err'); return; }\n")

# ---- Teacher Hub core replaced
start = s.index("  function ingestPayload(obj) {")
end = s.index("  return {\n    init, isAssessmentMode, openHub")
NEW = r'''  const esc = v => String(v == null ? '' : v).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const csvCell = v => { let t = String(v == null ? '' : v); if (/^[=+\-@]/.test(t)) t = "'" + t; return '"' + t.replace(/"/g, '""') + '"'; };
  const stats = { added: 0, replaced: 0, kept: 0, rejected: 0 };
  let lastMsg = '';
  let selectedAdmin = null;
  const persist = () => { try { localStorage.setItem(HUB_STORAGE_KEY, JSON.stringify(recordsMap)); } catch (e) { /* ignore */ } };
  const lvl = (rec, id) => (rec.levels || []).find(x => x.levelId === id) || {};

  function isUnlocked() { return unlocked; }

  function changePin() {
    if (!unlocked) return;
    const n = prompt('New teacher PIN (4-8 digits):');
    if (n && /^\d{4,8}$/.test(n.trim())) {
      localStorage.setItem(PIN_KEY, n.trim());
      ConsoleLogger.log('Teacher PIN updated.', 'log-ok');
    } else if (n) {
      ConsoleLogger.log('PIN must be 4-8 digits. Not changed.', 'log-err');
    }
  }

  function parseCSV(text) {
    const rows = []; let row = [], cell = '', q = false;
    for (let i = 0; i < text.length; i++) {
      const c = text[i];
      if (q) {
        if (c === '"') { if (text[i + 1] === '"') { cell += '"'; i++; } else q = false; } else cell += c;
      } else if (c === '"') q = true;
      else if (c === ',') { row.push(cell); cell = ''; }
      else if (c === '\n' || c === '\r') { if (c === '\r' && text[i + 1] === '\n') i++; row.push(cell); rows.push(row); row = []; cell = ''; }
      else cell += c;
    }
    if (cell !== '' || row.length) { row.push(cell); rows.push(row); }
    return rows.filter(r => r.some(x => x.trim() !== ''));
  }

  function csvToPayloads(text) {
    const rows = parseCSV(text);
    if (rows.length < 2) return [];
    const head = rows[0].map(h => h.trim());
    return rows.slice(1).map(r => {
      const o = {};
      head.forEach((h, i) => { o[h] = (r[i] || '').trim(); });
      const n = k => Number(o[k]) || 0;
      const opt = k => (o[k] === undefined || o[k] === '') ? null : Number(o[k]);
      const levels = LEVELS.map(l => ({
        levelId: l.id, title: l.title, maxGates: l.maxGates, parSeconds: l.parSeconds,
        earnedScore: n(`L${l.id}_Score`), unlocked: n(`L${l.id}_Score`) > 0,
        failedAttempts: opt(`L${l.id}_Fails`), timeSeconds: opt(`L${l.id}_Secs`),
        solutionViewed: opt(`L${l.id}_Hint`) === null ? null : opt(`L${l.id}_Hint`) === 1
      }));
      return {
        schemaVersion: '1.0', source: 'csv', exportedAt: o.ExportedAt || '',
        assessmentMode: /TEST/.test(o.AssessmentMode || o.Mode || ''),
        student: { adminNo: o.AdminNo, fullName: o.FullName, classGroup: o.ClassGroup },
        summary: {
          totalScore: n('TotalScore'), vaultsUnlocked: n('VaultsUnlocked'), totalVaults: n('TotalVaults') || LEVELS.length,
          totalFailedAttempts: n('FailedAttempts'), totalTimeSeconds: n('TotalTimeSeconds'), solutionsViewedCount: n('SolutionsViewed')
        },
        levels
      };
    }).filter(p => p.student.adminNo);
  }

  // Dedupe rule: one record per Admin No; the most recent export wins.
  function ingestPayload(obj) {
    if (!obj || !obj.student || !/^\d{5,6}$/.test(String(obj.student.adminNo || '').trim()) || !obj.summary) { stats.rejected++; return false; }
    obj.student.adminNo = String(obj.student.adminNo).trim();
    obj.verified = !!(obj.integrity && obj.source !== 'csv' && Integrity.verify(obj));
    const key = obj.student.adminNo, old = recordsMap[key];
    if (old) {
      if (String(obj.exportedAt) < String(old.exportedAt)) { stats.kept++; return true; }
      stats.replaced++;
    } else stats.added++;
    recordsMap[key] = obj;
    persist();
    return true;
  }

  function ingestText(text) {
    const t = text.trim();
    if (!t) return;
    if (t[0] === '{' || t[0] === '[') {
      let j;
      try { j = JSON.parse(t); }
      catch (e) {
        try { j = JSON.parse('[' + t.replace(/}\s*{/g, '},{') + ']'); } catch (e2) { stats.rejected++; return; }
      }
      (Array.isArray(j) ? j : [j]).forEach(ingestPayload);
    } else {
      csvToPayloads(t).forEach(ingestPayload);
    }
  }

  function resetStats() { stats.added = stats.replaced = stats.kept = stats.rejected = 0; }
  function reportImport(sources) {
    lastMsg = `Last import (${sources} source${sources === 1 ? '' : 's'}): ${stats.added} new, ${stats.replaced} updated, ${stats.kept} older duplicate(s) ignored, ${stats.rejected} rejected.`;
    ConsoleLogger.log(lastMsg, stats.rejected ? 'log-warn' : 'log-ok');
    renderTable();
  }

  function importFiles(event) {
    const files = Array.from(event.target.files || []);
    if (!files.length) return;
    resetStats();
    Promise.all(files.map(f => new Promise(res => {
      const r = new FileReader();
      r.onload = () => { try { ingestText(String(r.result)); } catch (e) { stats.rejected++; } res(); };
      r.onerror = () => { stats.rejected++; res(); };
      r.readAsText(f);
    }))).then(() => { event.target.value = ''; reportImport(files.length); });
  }

  function importPastedJson() {
    const raw = document.getElementById('hubPasteInput').value.trim();
    if (!raw) return;
    resetStats();
    try { ingestText(raw); } catch (e) { stats.rejected++; }
    document.getElementById('hubPasteInput').value = '';
    reportImport(1);
  }

  function loadCurrentLearnerIntoHub() {
    const p = StudentSession.getSummaryPayload();
    if (!p.student.adminNo) { ConsoleLogger.log('Current browser learner has not signed in yet.', 'log-err'); return; }
    resetStats();
    ingestPayload(p);
    reportImport(1);
  }

  function clearHubRecords() {
    if (!confirm('Remove ALL imported learner records from the Teacher Hub?')) return;
    recordsMap = {};
    selectedAdmin = null;
    localStorage.removeItem(HUB_STORAGE_KEY);
    renderTable();
  }

  function removeRecord(adm) {
    delete recordsMap[adm];
    selectedAdmin = null;
    persist();
    renderTable();
  }

  const sortedList = () => Object.values(recordsMap).sort((a, b) =>
    b.summary.totalScore - a.summary.totalScore || a.summary.totalTimeSeconds - b.summary.totalTimeSeconds);

  function showDetail(adm) { selectedAdmin = adm; renderDetail(); }

  function renderDetail() {
    let box = document.getElementById('hubDetail');
    if (!box) {
      document.getElementById('teacherScoresTable').parentElement.insertAdjacentHTML('afterend', '<div id="hubDetail" class="briefing" style="display:none;"></div>');
      box = document.getElementById('hubDetail');
    }
    const rec = recordsMap[selectedAdmin];
    if (!rec) { box.style.display = 'none'; return; }
    box.style.display = 'block';
    const dash = v => (v === null || v === undefined) ? '–' : v;
    const rows = LEVELS.map(l => {
      const r = lvl(rec, l.id);
      return `<tr><td>V${l.id}</td><td>${r.unlocked ? '<span class="ok">Unlocked</span>' : '<span class="bad">Not yet</span>'}</td>` +
        `<td>${dash(r.earnedScore)} / ${l.baseScore}</td><td>${r.gatesUsed ? r.gatesUsed + '/' + l.maxGates : '–'}</td>` +
        `<td>${dash(r.failedAttempts)}</td><td>${r.timeSeconds == null ? '–' : r.timeSeconds + 's / ' + l.parSeconds + 's'}</td>` +
        `<td>${r.solutionViewed == null ? '–' : (r.solutionViewed ? '💡 Yes' : 'No')}</td></tr>`;
    }).join('');
    box.innerHTML = `<strong>${esc(rec.student.fullName)}</strong> (#${rec.student.adminNo}, ${esc(rec.student.classGroup)}) &mdash; exported ${esc(rec.exportedAt)} ` +
      `${rec.verified ? '<span class="ok">✔ verified</span>' : '<span class="warn">⚠ unverified</span>'} ` +
      `<button onclick="TeacherHub.removeRecord('${rec.student.adminNo}')">Remove</button>` +
      `<table class="hs-table" style="margin-top:6px;"><thead><tr><th>Vault</th><th>Status</th><th>Score</th><th>Gates</th><th>Fails</th><th>Time / Par</th><th>Hint</th></tr></thead><tbody>${rows}</tbody></table>`;
  }

  function renderTable() {
    const list = sortedList();
    const total = list.length;
    document.querySelector('#teacherScoresTable thead').innerHTML =
      '<tr><th>Rank</th><th>Admin No</th><th>Learner</th><th>Class</th><th>Total</th>' +
      LEVELS.map(l => `<th title="${esc(l.title)}">V${l.id}</th>`).join('') +
      '<th>Fails</th><th>Time</th><th>Hints</th><th>Mode</th><th>Src</th></tr>';

    const tbody = document.querySelector('#teacherScoresTable tbody');
    if (!total) {
      tbody.innerHTML = '<tr><td colspan="16" style="color:var(--muted); padding:12px;">No student receipts imported yet.</td></tr>';
    } else {
      tbody.innerHTML = list.map((rec, idx) => {
        const s = rec.summary;
        const cells = LEVELS.map(l => {
          const r = lvl(rec, l.id);
          return `<td class="${r.unlocked ? 'ok' : ''}">${r.earnedScore || '–'}${r.solutionViewed ? ' 💡' : ''}</td>`;
        }).join('');
        const src = rec.verified ? '<span class="ok" title="Integrity hash verified">✔</span>' : (rec.source === 'csv' ? '<span class="warn" title="CSV import (no integrity check)">CSV</span>' : '<span class="bad" title="Receipt modified or unsigned">⚠</span>');
        return `<tr class="tt-row" onclick="TeacherHub.showDetail('${rec.student.adminNo}')"><td><strong>#${idx + 1}</strong></td><td>${rec.student.adminNo}</td>` +
          `<td style="text-align:left;">${esc(rec.student.fullName)}</td><td>${esc(rec.student.classGroup)}</td><td class="ok"><strong>${s.totalScore}</strong></td>${cells}` +
          `<td>${s.totalFailedAttempts}</td><td>${s.totalTimeSeconds}s</td><td>${s.solutionsViewedCount}</td><td>${rec.assessmentMode ? 'TEST' : 'PRACT'}</td><td>${src}</td></tr>`;
      }).join('');
    }

    const avg = total ? Math.round(list.reduce((a, r) => a + r.summary.totalScore, 0) / total) : 0;
    const unver = list.filter(r => !r.verified).length;
    const analytics = LEVELS.map(l => {
      const rs = list.map(r => lvl(r, l.id));
      const done = rs.filter(x => x.unlocked).length;
      const mean = k => { const v = rs.map(x => x[k]).filter(x => typeof x === 'number'); return v.length ? Math.round(v.reduce((a, b) => a + b, 0) / v.length) : '–'; };
      return `<tr><td>V${l.id}</td><td>${done}/${total}</td><td>${total ? Math.round(100 * done / total) : 0}%</td><td>${mean('failedAttempts')}</td><td>${mean('timeSeconds')}</td><td>${rs.filter(x => x.solutionViewed).length}</td></tr>`;
    }).join('');
    document.getElementById('hubSummary').innerHTML =
      `<strong>Class summary:</strong> ${total} learner(s) &bull; average score ${avg} &bull; ${unver} unverified/CSV record(s)` +
      (lastMsg ? `<div style="color:var(--muted); font-size:0.74rem;">${esc(lastMsg)}</div>` : '') +
      `<table class="hs-table" style="margin-top:6px;"><thead><tr><th>Vault</th><th>Completed</th><th>Rate</th><th>Avg Fails</th><th>Avg Secs</th><th>Hints</th></tr></thead><tbody>${analytics}</tbody></table>` +
      `<div style="color:var(--muted); font-size:0.72rem; margin-top:4px;">Click a learner row for per-vault detail. Duplicate Admin Nos: the newest export wins.</div>`;
    renderDetail();
  }

  function exportMasterCSV() {
    const list = sortedList();
    if (!list.length) { ConsoleLogger.log('No records in Teacher Hub to export.', 'log-err'); return; }
    const headers = ['Rank', 'AdminNo', 'FullName', 'ClassGroup', 'TotalScore', 'VaultsUnlocked', 'TotalVaults', 'FailedAttempts',
      'TotalTimeSeconds', 'SolutionsViewed', 'AssessmentMode', 'Verified', ...LevelCols.headers(), 'ExportedAt'];
    const rows = list.map((p, idx) => {
      const s = p.summary;
      return [idx + 1, p.student.adminNo, csvCell(p.student.fullName), csvCell(p.student.classGroup), s.totalScore, s.vaultsUnlocked,
        s.totalVaults, s.totalFailedAttempts, s.totalTimeSeconds, s.solutionsViewedCount, p.assessmentMode ? 'TEST_MODE' : 'PRACTICE',
        p.verified ? 'YES' : 'NO', ...LevelCols.values(p.levels), csvCell(p.exportedAt)].join(',');
    });
    const stamp = new Date().toISOString().slice(0, 10);
    ExportManager.triggerDownload(`LogicGate_Class_Markbook_${stamp}.csv`, 'text/csv', headers.join(',') + '\n' + rows.join('\n'));
    ConsoleLogger.log(`Exported Master Class Markbook (${list.length} learners).`, 'log-ok');
  }

'''
s = s[:start] + NEW + s[end:]
rep("clearHubRecords, exportMasterCSV\n  };", "clearHubRecords, exportMasterCSV,\n    isUnlocked, changePin, showDetail, removeRecord\n  };")

open('logicgate_vault_breaker_v4.html', 'w', encoding='utf-8').write(s)
print('patched from', cands[0], len(s))