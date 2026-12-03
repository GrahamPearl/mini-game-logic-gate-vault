# LogicGate: Vault Breaker — Roadmap & Firestore Architecture Plan

**Baseline:** `logicgate_vault_breaker_v4.html` (single file, offline LAN, localStorage, Teacher Hub with JSON/CSV import).
**Goal:** Grow it into a reliable classroom *assessment* tool, with an optional online layer (Firestore) that can host several mini-games for the same school.

---

## 1. Guiding decisions

| Decision | Recommendation | Why |
|---|---|---|
| Keep offline mode? | **Yes. Ship two flavours from one codebase:** `OFFLINE` (today) and `ONLINE` (Firestore sync). | Many school labs have unreliable or no internet; the offline guarantee is a selling point. |
| Where does scoring happen online? | **Server-side (Cloud Function)**, not in the browser. | A learner can edit localStorage or the page script; the integrity hash in v4 only deters casual edits. |
| Learner identity online | **Email (login) + Admin No (field) + class**. | Email is the identifier you asked for; Admin No keeps continuity with your existing marks process. |
| Document IDs for people | **Auth UID**, with `email` stored as a field (see §5.2). | Emails change and are personal data; UIDs are stable and safe in URLs and logs. |
| One collection per mini-game | **Yes**, with a shared naming pattern (§5.3). | Keeps per-game schemas independent while schools/students/teachers are shared. |

---

## 2. Roadmap at a glance

| # | Feature | Effort | Depends on | Phase |
|---|---|---|---|---|
| 1 | Per-learner randomised variants | M | – | A |
| 2 | Formal test timer + auto-submit + lock after submit | M | – | A |
| 3 | Attempt caps in Test Mode | S | – | A |
| 4 | "Next Learner" shared-PC workflow | S | – | A |
| 5 | Class filter + printable report | S | – | A |
| 6 | Curriculum objectives + **heatmap** | M | – | B |
| 7 | New question types (predict / complete table / name gate) | L | – | B |
| 8 | Accessibility pass | M | – | B |
| 9 | Firestore online layer (auth, roster, results) | L | 2, 3 | C |
| 10 | Server-side verification (Cloud Function) | L | 9 | C |
| 11 | Roster import + teacher dashboards online | M | 9 | C |
| 12 | POPIA/data-governance checklist | S | 9 | C |

Effort: S ≈ ½ day, M ≈ 1–3 days, L ≈ 1+ week. Phases A and B work fully offline.

---

## 3. Phase A — Assessment integrity (offline)

### 3.1 Per-learner randomised variants (#1)

**Idea:** every learner gets the same *difficulty* but different labels and truth-table targets, derived deterministically from their Admin No, so the teacher can regenerate any learner's paper.

**Implementation**

1. Add a seeded PRNG module (no `Math.random()` in variant code):

```js
const Seed = (() => {
  function hash(str) { let h = 1779033703 ^ str.length; for (let i = 0; i < str.length; i++) { h = Math.imul(h ^ str.charCodeAt(i), 3432918353); h = (h << 13) | (h >>> 19); } return h >>> 0; }
  function mulberry32(a) { return () => { a |= 0; a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
  return { rng: (adminNo, levelId, testId = 'T1') => mulberry32(hash(`${testId}|${levelId}|${adminNo}`)) };
})();
```

2. Add a `variant` generator per level family (`LEVEL_TEMPLATES`) instead of fixed `LEVELS` entries for assessment mode:
   - A template defines: input count, a **pool of expression shapes** (e.g. `(A g1 B) g2 C`), allowed gate sets per shape, and a label pool.
   - `buildVariant(template, rng)` picks labels, gates and computes `targetOutputs` with `TruthEngine.evalGate`.
3. **Guarantee solvability:** each shape has a known reference circuit; run the reference through `TruthEngine.evaluateAll` inside the generator and reject (re-roll) if it fails or exceeds `maxGates`.
4. **Equal difficulty:** only vary within a shape family; keep `baseScore`, `maxGates`, `parSeconds` fixed per tier.
5. Store `{ testId, variantSeed }` in each level record so the teacher can re-create the exact paper (and Cloud Function can re-verify, §6.2).
6. In Test Mode, replace `LEVELS[i]` with `buildVariant(...)` at login; keep fixed vaults for practice.

**Acceptance:** two different Admin Nos get different labels/targets for the same vault; the same Admin No always gets the same paper; every generated paper is solvable within `maxGates`.

### 3.2 Formal test timer, auto-submit, lock (#2)

1. Teacher Hub: add `Test duration (min)` and `Test ID` inputs; persist in the hub config (later: Firestore `*_config`).
2. On learner's first action after login in Test Mode, store `testStartedAt` (ISO) in the session.
3. Show a countdown in the header; at 0:
   - run a final `verify()` for the current vault without penalty,
   - freeze the board (`pointer-events:none` on canvas, disable toolbar),
   - set `session.submittedAt`, auto-open the Export modal, and auto-download the JSON receipt.
4. If the page is reloaded, recompute remaining time from `testStartedAt` (never from a local counter).
5. Locked state: `if (session.submittedAt) → read-only UI`. Only the Teacher Hub can clear it (PIN + per-learner "Reopen").

**Acceptance:** closing/reloading the tab does not reset the clock; after submission learners cannot change the circuit.

### 3.3 Attempt caps (#3)

- Per-level `maxAttempts` (default 5 in Test Mode, unlimited in practice). Count only *verify* clicks that fail.
- At the cap: disable *Test Vault Lock* for that vault and log "Attempts exhausted".
- Keep `-5/attempt` penalty; the cap prevents brute-force wiring.

### 3.4 Next Learner workflow (#4)

Button **"Finish & Next Learner"**: auto-downloads JSON, clears `logicgate_v4_student_session`, reopens the login modal. Because v4 already keys records by Admin No (`logicgate_v4_sessions`), re-login restores prior progress if allowed.

### 3.5 Class filter & printable report (#5)

- Hub: add a `<select>` populated from distinct `classGroup` values; filter `sorted()` before rendering.
- Print: add `@media print` that hides everything except `#hubTable`, `#hubSummary` and `#hubDetail`; button `window.print()`. A per-learner page = `#hubDetail` rendered for each selected learner with `page-break-after: always`.

---

## 4. Phase B — Insight & content

### 4.1 Curriculum objectives and the heatmap (#6)

**Step 1 — Tag each vault with objectives.** Add `objectives: []` to every level:

```js
// examples
{ id: 1, objectives: ['BOOL-AND', 'TT-READ'] }
{ id: 2, objectives: ['BOOL-NOT', 'BOOL-OR', 'COMPOUND-2'] }
{ id: 3, objectives: ['BOOL-XOR', 'COMPOUND-2', 'TT-3INPUT'] }
{ id: 4, objectives: ['BOOL-NOR', 'COMPOUND-2', 'TT-3INPUT'] }
{ id: 5, objectives: ['UNIVERSAL-NAND', 'GATE-RESTRICT'] }
{ id: 6, objectives: ['SYNTH-PARITY', 'GATE-RESTRICT'] }
const OBJECTIVES = { 'BOOL-AND': 'AND logic', 'BOOL-OR': 'OR logic', /* … */ };
```

Map your own labels to CAPS Senior Phase / Cambridge syllabus statements; keep the codes short and stable (they become Firestore keys).

**Step 2 — Define a mastery score (0–1) per learner per vault**

```js
function mastery(levelDef, rec) {
  if (!rec || !rec.unlocked) return 0;
  const max = levelDef.baseScore + levelDef.maxGates * 10 + Math.round(levelDef.baseScore * 0.1);
  let m = rec.earnedScore / max;
  if (rec.solutionViewed) m = Math.min(m, 0.5);   // hint caps mastery at 50%
  return Math.max(0, Math.min(1, m));
}
```

**Step 3 — Aggregate per objective** (mean of `mastery` over vaults tagged with the objective; ignore vaults not yet attempted vs. attempted-and-failed: keep a separate `attempted` flag so "not tried" is grey, not red).

**Step 4 — Render the matrix** (rows = learners, columns = objectives or vaults):

```js
function heatColor(m) {            // 0 = red, 1 = green
  const hue = Math.round(120 * m);
  return `hsl(${hue} 65% 32%)`;
}
function renderHeatmap(list) {
  const cols = Object.keys(OBJECTIVES);
  const head = `<tr><th>Learner</th>${cols.map(c => `<th title="${esc(OBJECTIVES[c])}">${c}</th>`).join('')}</tr>`;
  const body = list.map(r => {
    const cells = cols.map(c => {
      const vs = LEVELS.filter(l => l.objectives.includes(c));
      const recs = vs.map(l => (r.levels || []).find(x => x.levelId === l.id) || {});
      const tried = recs.some(x => x.failedAttempts > 0 || x.unlocked);
      if (!tried) return `<td style="background:#1e293b;color:#64748b">–</td>`;
      const m = vs.reduce((a, l, i) => a + mastery(l, recs[i]), 0) / vs.length;
      return `<td style="background:${heatColor(m)}" title="${Math.round(m * 100)}%">${Math.round(m * 100)}</td>`;
    }).join('');
    return `<tr><td style="text-align:left">${esc(r.student.fullName)}</td>${cells}</tr>`;
  }).join('');
  return `<table>${head}${body}</table>`;
}
```

**Step 5 — Class-level heat row:** add a final row computing the column mean; sort columns ascending to put the weakest objective first.

**Accessibility:** always print the number in the cell (done above), add a legend, and offer a pattern/shade toggle for colour-blind users.

**Acceptance:** teacher can see at a glance (a) which objectives the class struggles with, (b) which learners are weak on which objective, (c) hint-dependent mastery is visibly capped.

### 4.2 New question types (#7)

Add a `type` to levels: `build` (today), `predict`, `complete-table`, `name-gate`.

- **predict:** show a fixed circuit image (reuse `CanvasView` read-only) + current input values; learner picks `0/1`. Score = base × correctness, time-weighted.
- **complete-table:** render the truth table with blank `LIVE` cells; learner clicks cells to toggle; check against `evaluateAll`.
- **name-gate:** show a mini truth table; learner picks the gate (6 buttons).
- Reuse the same record shape (`earnedScore`, `failedAttempts`, `timeSeconds`) so Hub, heatmap and CSV need no schema change; add `levelType` to the level record.

### 4.3 Accessibility pass (#8)

- Keyboard wiring: focusable nodes (list view alternative), `Enter` to select source/target.
- Signal state: add `1`/`0` labels on wires and a dashed vs. solid line style — not just green/grey.
- Respect `prefers-reduced-motion` (stop the pulse animation).
- Minimum font size and contrast checks on `--muted` text.
- A text-only "connections list" panel so screen readers can follow circuit structure.

---

## 5. Phase C — Online storage with Firestore

### 5.1 Architecture

```
 Learner browser ──(Firebase Auth)──► Firestore  ◄── Teacher dashboard (same HTML, role=teacher)
        │                                  ▲
        └── callable Cloud Function ───────┘   (verifies circuit, writes score)
 Offline fallback: JSON/CSV export (unchanged) → Teacher Hub import
```

**Single-file constraint.** The offline file has zero external requests (and `OfflineGuard` blocks them). For the online flavour you have two options:

1. **Firebase JS SDK via CDN/module import** — easiest, gives Auth + offline cache; no longer zero-dependency, so build it as a *separate* `…_online.html`.
2. **Firestore/Identity Toolkit REST via `fetch`** — keeps the file dependency-free, but you implement token refresh and retries yourself. Update `OfflineGuard` with an allow-list (`firestore.googleapis.com`, `identitytoolkit.googleapis.com`, `securetoken.googleapis.com`) enabled only when `MODE === 'ONLINE'`.

Recommendation: option 1 for speed, wrapped behind a `Storage` interface (below) so the game code never touches Firebase directly.

### 5.2 Shared collections (school directory)

Use a **school-scoped** layout so rules are simple and one project can host many schools.

```
schools/{schoolId}
  name, province, createdAt

schools/{schoolId}/teachers/{uid}
  name, surname, email, role: "teacher" | "admin", classIds: [..], createdAt

schools/{schoolId}/classes/{classId}          // e.g. "2027-9A"
  label: "9A", grade: 9, academicYear: 2027, teacherUid

schools/{schoolId}/students/{uid}
  email, name, surname, adminNo, classId, classLabel, grade,
  teacherUid, active: true, createdAt, consent: { given: true, by: "...", at: ts }
```

Notes:
- **Email uniqueness:** Firestore has no unique constraint. Keep an index doc `schools/{schoolId}/emailIndex/{emailLowercase} → { uid }` written in the same transaction as student creation (or enforce in the provisioning Cloud Function).
- **Roster-first signup:** the teacher uploads a CSV (`email,name,surname,adminNo,class`). Learners may only register if their email is in the roster (prevents stray accounts and gives you a clean class list).
- **Admin No:** keep as a field with the same 5–6 digit validation; index `(classId, adminNo)`.
- If many Grade 8–9 learners have no personal email, use the **school Google Workspace / Microsoft 365 account**, or teacher-provisioned accounts with generated sign-in codes. This is a real adoption risk — confirm with the school before building.

### 5.3 One set of collections per mini-game

Pattern: `<gameSlug>_results`, `<gameSlug>_attempts`, `<gameSlug>_config` (top-level, each document carries `schoolId`). Slugs: `logicgate`, `netbuilder`, `cyberwar`, `asteroid`, …

```
logicgate_results/{studentUid}_{testId}_{levelId}      // best result per learner per vault per test
  schoolId, classId, studentUid, adminNo, testId, levelId, levelType, variantSeed,
  unlocked, earnedScore, baseScore, gatesUsed, maxGates,
  failedAttempts, timeSeconds, parSeconds, solutionViewed,
  rowsPassed, totalRows, objectives: ["BOOL-AND", ...],
  assessmentMode: true|false, updatedAt

logicgate_attempts/{autoId}                            // append-only event log (every verify)
  schoolId, classId, studentUid, testId, levelId, passed, rowsPassed, failedRow,
  circuit: { nodes: [...], wires: [...] },             // for server verification / review
  clientElapsedMs, serverTs

logicgate_config/{schoolId}_{testId}
  testMode: true, durationMin: 40, startsAt, endsAt, maxAttempts: 5,
  allowPractice: false, levelOverrides: {...}, createdBy, updatedAt

logicgate_stats/{classId}_{testId}                      // optional pre-aggregated heatmap data
  perObjective: { "BOOL-AND": { mean: 0.82, n: 28 }, ... }, perLevel: {...}, updatedAt
```

Why denormalise `schoolId/classId/adminNo`: lets teachers query one collection with a single `where` and keeps security rules cheap (no cross-document lookups).

**Composite indexes you will need**
- `logicgate_results`: `(schoolId, classId, testId)` and `(schoolId, classId, testId, earnedScore desc)`
- `logicgate_attempts`: `(schoolId, studentUid, levelId, serverTs desc)`

### 5.4 Storage abstraction (so offline and online share one game)

```js
const Storage = {
  mode: 'OFFLINE',                          // or 'ONLINE'
  async saveResult(rec) {},                 // OFFLINE → localStorage; ONLINE → callable fn
  async logAttempt(evt) {},
  async loadClassResults(filter) {},        // OFFLINE → hub records; ONLINE → Firestore query
  async getConfig() {},                     // OFFLINE → localStorage; ONLINE → logicgate_config
};
```

`StudentSession`, `TeacherHub` and `LevelController` call only `Storage`. The ONLINE implementation queues writes in IndexedDB/Firestore offline persistence and flushes on reconnect; the **JSON export stays available** as a manual fallback when the internet drops mid-test.

### 5.5 Security rules sketch

Use **custom claims** set by a provisioning function: `{ role: 'student' | 'teacher', schoolId }`.

```
rules_version = '2';
service cloud.firestore {
  match /databases/{db}/documents {
    function signedIn() { return request.auth != null; }
    function school() { return request.auth.token.schoolId; }
    function isTeacher() { return signedIn() && request.auth.token.role == 'teacher'; }

    match /schools/{schoolId}/{sub=**} {
      allow read: if signedIn() && school() == schoolId && (isTeacher() ||
                     (sub[0] == 'students' && sub[1] == request.auth.uid));
      allow write: if isTeacher() && school() == schoolId;
    }

    match /logicgate_results/{id} {
      allow read: if signedIn() && resource.data.schoolId == school() &&
                     (isTeacher() || resource.data.studentUid == request.auth.uid);
      allow write: if false;               // written only by the Cloud Function
    }
    match /logicgate_attempts/{id} {
      allow read: if isTeacher() && resource.data.schoolId == school();
      allow write: if false;
    }
    match /logicgate_config/{id} {
      allow read: if signedIn() && id.matches(school() + '_.*');
      allow write: if isTeacher() && id.matches(school() + '_.*');
    }
  }
}
```

Test with the Firebase Emulator Suite before deploying; add rules unit tests for "student cannot read another student's result" and "student cannot write results".

---

## 6. Server-side verification (#10)

### 6.1 Flow

1. `startAttempt({ testId, levelId })` (callable) → stores `startedAt = serverTimestamp()` for that learner/level, returns the **variant** (or `variantSeed`).
2. Learner builds circuit locally.
3. `submitCircuit({ testId, levelId, nodes, wires })` (callable) →
   - re-derive the level definition from `levelId` + `variantSeed` (server code, never trust client-sent targets),
   - run the same `TruthEngine.evaluateAll`,
   - enforce banned gates, `maxGates`, attempt cap,
   - compute `timeSeconds = now − startedAt` (server time),
   - compute points with the same formula, upsert `logicgate_results`, append `logicgate_attempts`,
   - return `{ passed, rowsPassed, failedRow, earnedScore }`.
4. The client only displays what the function returns.

### 6.2 Code reuse

Move `TruthEngine`, level templates and `points()` into a small shared module (`logic-core.js`) used by both the HTML build (inlined at build time) and Cloud Functions. One source of truth means client and server cannot disagree on scoring.

### 6.3 What this removes

The local integrity hash, the "unverified/CSV" badge for online results, and most cheating vectors (edited localStorage, forged JSON, tampered `targetOutputs`).

---

## 7. Teacher dashboards online (#11)

- **Class results table:** `where('schoolId','==',S).where('classId','==',C).where('testId','==',T)` → same table renderer as the offline Hub.
- **Heatmap:** compute client-side from `logicgate_results` (28 learners × 6 vaults ≈ 168 reads) or read `logicgate_stats` if you have many classes. A Cloud Function triggered on `logicgate_results` writes (`onDocumentWritten`) can maintain `logicgate_stats` incrementally.
- **Master CSV:** keep the same exporter; data source switches to the Firestore query.
- **Roster management:** CSV upload → callable `importRoster` that creates `students` docs, `emailIndex` entries and auth accounts/claims.
- **Test control:** Hub writes `logicgate_config` (test mode, duration, attempt cap, window). Learner clients listen with `onSnapshot` so the teacher can start/stop a test for the whole class live.

---

## 8. Privacy and governance (#12)

> Not legal advice — confirm with your school's information officer.

- Learners are minors; South Africa's **POPIA** applies. Get documented consent/notice via the school, store a `consent` object on the student doc, and keep the purpose limited to assessment.
- **Data minimisation:** name, surname, email, adminNo, class — nothing else. No free-text fields from learners.
- Choose the Firestore location deliberately (a Johannesburg location is available — confirm in the console when creating the database; it cannot be changed afterwards).
- Retention: delete results after the academic year (scheduled Cloud Function); provide a teacher-initiated "delete learner" that removes the student doc, emailIndex entry, results and attempts.
- Do not put personal data in document IDs or logs where avoidable — another reason to use UIDs.
- Restrict teacher accounts to verified staff emails; enable multi-factor for admins.

---

## 9. Costs & hosting

- **Hosting:** Firebase Hosting serves the single HTML file; no server to run.
- **Plan:** Cloud Functions require the pay-as-you-go plan; verify current free quotas and pricing on Firebase's pricing page before committing — figures change.
- **Keep reads low:** one results doc per learner per vault, `onSnapshot` only for `logicgate_config`, pre-aggregated `*_stats` for dashboards, avoid listening to `logicgate_attempts`.
- Set **budget alerts** in Google Cloud on day one.

---

## 10. Suggested delivery sequence

**Sprint 1 — Phase A (offline):** variants → test timer/lock → attempt caps → Next Learner → class filter/print. *Release as v5.*

**Sprint 2 — Phase B (offline):** objectives + heatmap → accessibility → one new question type (`predict`) as a pilot. *Release as v6.*

**Sprint 3 — Foundations for online:** extract `logic-core.js`; introduce the `Storage` interface with the OFFLINE implementation behind it (no behaviour change; regression-test with v6 exports).

**Sprint 4 — Firestore pilot (one class):**
1. Create project, Firestore (chosen region), Hosting, Auth provider.
2. Seed `schools`, `teachers`, `classes`; import roster.
3. Implement `startAttempt` / `submitCircuit` functions + rules + emulator tests.
4. ONLINE `Storage` implementation; teacher dashboard queries; `logicgate_config` live control.
5. Run a pilot test with the JSON export as fallback; compare server scores with local scores.

**Sprint 5 — Roll out and extend:** stats aggregation, retention job, second mini-game reusing `schools/*` and its own `<slug>_*` collections.

---

## 11. Acceptance checklist (summary)

- [ ] Same Admin No → same paper; different Admin No → different but solvable paper
- [ ] Timer survives reload; submit is final unless teacher reopens
- [ ] Attempt cap enforced client- and server-side
- [ ] Heatmap shows objective mastery per learner and per class, with numbers and a legend
- [ ] Offline flavour still works with zero network requests
- [ ] Online scores are computed only by the Cloud Function; clients cannot write results
- [ ] Students can read only their own results; teachers only their school's
- [ ] Roster import, email index uniqueness, and consent recorded
- [ ] Retention and learner-deletion procedures documented and tested

---

## 12. Open questions to settle before Sprint 4

1. Do learners have school-issued emails (Google Workspace / Microsoft 365), or must accounts be teacher-provisioned?
2. One Firebase project per school, or one shared project with many `schools/{schoolId}`?
3. Will the school LAN allow outbound HTTPS to Google domains during tests, or is "export when online" the only route?
4. Who is the data owner/information officer for POPIA purposes?
5. Which curriculum statements (CAPS Senior Phase / Cambridge) should the objective codes map to?
