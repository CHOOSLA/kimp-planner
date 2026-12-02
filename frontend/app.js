// 김프 송금 플래너 화면. 서비스 백엔드(Spring Boot /api/v1)만 부른다.
const API = ((window.KIMP_CONFIG && window.KIMP_CONFIG.API_BASE_URL) || "http://localhost:8080/api/v1").replace(/\/+$/, "");
const DIRECTION = { to_foreign: "국내→해외", to_domestic: "해외→국내" };
const STEP_LABEL = { analyze: "요청 분석", plan: "계획 수립", execute: "Tool 실행", judge: "제약 판단", respond: "응답 생성" };

// ── 공용 ───────────────────────────────────────────────────
function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === "class") node.className = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) if (c != null && c !== false) node.append(c instanceof Node ? c : String(c));
  return node;
}

const store = {
  get(k) { try { return sessionStorage.getItem(k); } catch { return null; } },
  set(k, v) { try { sessionStorage.setItem(k, v); } catch { /* 저장 불가 환경이면 새로고침 때 새 세션 */ } },
};

// ── JWT 인증 상태 (localStorage 보관 + 401 시 Refresh Token Rotation 자동 재시도) ──
const auth = {
  accessToken: localStorage.getItem("accessToken") || "",
  refreshToken: localStorage.getItem("refreshToken") || "",
  member: (() => { try { return JSON.parse(localStorage.getItem("authMember") || "null"); } catch { return null; } })(),
  refreshPromise: null,
};

function saveAuth({ accessToken, refreshToken, member }) {
  if (accessToken !== undefined) {
    auth.accessToken = accessToken || "";
    if (auth.accessToken) localStorage.setItem("accessToken", auth.accessToken);
    else localStorage.removeItem("accessToken");
  }
  if (refreshToken !== undefined) {
    auth.refreshToken = refreshToken || "";
    if (auth.refreshToken) localStorage.setItem("refreshToken", auth.refreshToken);
    else localStorage.removeItem("refreshToken");
  }
  if (member !== undefined) {
    auth.member = member || null;
    if (auth.member) localStorage.setItem("authMember", JSON.stringify(auth.member));
    else localStorage.removeItem("authMember");
  }
  renderAuthBar();
}

function clearAuth() {
  saveAuth({ accessToken: "", refreshToken: "", member: null });
}

function renderAuthBar() {
  const userSpan = document.querySelector("#auth-user");
  const refreshBtn = document.querySelector("#auth-refresh-btn");
  const logoutBtn = document.querySelector("#auth-logout-btn");
  const openBtn = document.querySelector("#auth-open-btn");
  const loggedIn = Boolean(auth.accessToken);
  userSpan.hidden = !loggedIn;
  refreshBtn.hidden = !loggedIn;
  logoutBtn.hidden = !loggedIn;
  openBtn.hidden = loggedIn;
  if (loggedIn) {
    const label = auth.member ? `${auth.member.name} (${auth.member.role})` : "로그인됨";
    userSpan.textContent = label;
  }
}

async function refreshTokens() {
  if (!auth.refreshToken) return false;
  if (auth.refreshPromise) return auth.refreshPromise;
  auth.refreshPromise = (async () => {
    try {
      const res = await fetch(API + "/auth/refresh", {
        method: "POST",
        headers: { "Refresh-Token": auth.refreshToken },
      });
      if (!res.ok) {
        clearAuth();
        return false;
      }
      const data = await res.json();
      saveAuth({ accessToken: data.accessToken, refreshToken: data.refreshToken });
      return true;
    } catch {
      return false;
    } finally {
      auth.refreshPromise = null;
    }
  })();
  return auth.refreshPromise;
}

// 실패 응답은 ProblemDetail({status, detail, code}). 화면에는 detail 만 보여 준다
async function api(path, { method = "GET", body, headers = {}, skipAuth = false, _retried = false } = {}) {
  const reqHeaders = {
    ...(body ? { "Content-Type": "application/json" } : {}),
    ...(!skipAuth && auth.accessToken ? { Authorization: `Bearer ${auth.accessToken}` } : {}),
    ...headers,
  };
  let res;
  try {
    res = await fetch(API + path, {
      method, headers: reqHeaders,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw Object.assign(new Error("서비스 서버(Spring, 8080)에 연결하지 못했습니다. 서버가 켜져 있는지 확인해 주세요."), { code: "NETWORK" });
  }
  if (res.status === 401 && !skipAuth && !_retried && auth.refreshToken) {
    const ok = await refreshTokens();
    if (ok) return api(path, { method, body, headers, skipAuth, _retried: true });
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    if (res.status === 401 && !skipAuth) openAuthDialog("login", data.detail || "로그인이 필요합니다.");
    throw Object.assign(new Error(data.detail || data.message || "요청을 처리하지 못했습니다."), { code: data.code, status: res.status, data });
  }
  return data;
}

const won = (n) => (n == null ? "-" : Number(n).toLocaleString("ko-KR") + "원");
const pct = (n) => (n == null ? "-" : `${Number(n).toFixed(2)}%`);
const uid = () => (crypto.randomUUID ? crypto.randomUUID() : String(Date.now()) + Math.random().toString(16).slice(2));

// ── 인증 모달 (로그인 / 회원가입 / 토큰 갱신 / 로그아웃) ──
const authDialog = document.querySelector("#auth-dialog");
const authForm = document.querySelector("#auth-form");
const authError = document.querySelector("#auth-error");
let authMode = "login";

function setAuthMode(mode) {
  authMode = mode;
  document.querySelectorAll("#auth-mode-seg button").forEach((b) => b.classList.toggle("on", b.dataset.mode === mode));
  document.querySelector("#auth-name-wrap").hidden = mode !== "signup";
  document.querySelector("#auth-name").required = mode === "signup";
  document.querySelector("#auth-submit-btn").textContent = mode === "signup" ? "회원가입" : "로그인";
  document.querySelector("#auth-demo-box").hidden = mode !== "login";
  authError.hidden = true;
}

function openAuthDialog(mode = "login", errMsg = "") {
  setAuthMode(mode);
  if (errMsg) {
    authError.textContent = errMsg;
    authError.hidden = false;
  }
  if (!authDialog.open) authDialog.showModal();
}

document.querySelectorAll("#auth-mode-seg button").forEach((b) =>
  b.addEventListener("click", () => setAuthMode(b.dataset.mode)));
document.querySelector("#auth-open-btn").addEventListener("click", () => openAuthDialog("login"));
document.querySelector("#auth-close-btn").addEventListener("click", () => authDialog.close());
document.querySelectorAll("[data-demo]").forEach((b) =>
  b.addEventListener("click", () => {
    document.querySelector("#auth-email").value = b.dataset.demo;
    document.querySelector("#auth-password").value = "1234";
  }));

authForm.addEventListener("submit", async (ev) => {
  ev.preventDefault();
  authError.hidden = true;
  const email = document.querySelector("#auth-email").value.trim();
  const password = document.querySelector("#auth-password").value;
  const name = document.querySelector("#auth-name").value.trim();
  try {
    if (authMode === "signup") {
      await api("/public/members", { method: "POST", body: { name, email, password }, skipAuth: true });
    }
    const res = await fetch(API + "/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: new URLSearchParams({ email, password }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || data.message || "로그인에 실패했습니다.");
    saveAuth({ accessToken: data.accessToken, refreshToken: data.refreshToken, member: data.member });
    authForm.reset();
    authDialog.close();
    const activeTab = document.querySelector(".tab.active")?.dataset.view;
    if (activeTab === "plans") loadPlans(1);
    if (activeTab === "logs") loadSessions();
  } catch (e) {
    authError.textContent = e.message;
    authError.hidden = false;
  }
});

document.querySelector("#auth-refresh-btn").addEventListener("click", async () => {
  const ok = await refreshTokens();
  const banner = document.querySelector("#banner");
  banner.hidden = false;
  banner.textContent = ok ? "Refresh Token Rotation 으로 토큰을 갱신했습니다." : "토큰 갱신에 실패했습니다. 다시 로그인해 주세요.";
  if (!ok) openAuthDialog("login");
});

document.querySelector("#auth-logout-btn").addEventListener("click", async () => {
  try {
    await fetch(API + "/auth/logout", { method: "POST", headers: { "Refresh-Token": auth.refreshToken } });
  } catch { /* 네트워크 오류여도 로컬 토큰 제거 */ }
  clearAuth();
  const activeTab = document.querySelector(".tab.active")?.dataset.view;
  if (activeTab === "plans") loadPlans(1);
  if (activeTab === "logs") loadSessions();
});

// ── 탭 ─────────────────────────────────────────────────────
document.querySelectorAll(".tab").forEach((tab) =>
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t === tab));
    document.querySelectorAll(".view").forEach((v) => (v.hidden = v.id !== `view-${tab.dataset.view}`));
    if (tab.dataset.view === "plans") loadPlans(1);
    if (tab.dataset.view === "logs") loadSessions();
  }),
);

// ── 상태 배너 (API 키 누락 · 서버 꺼짐 안내) ───────────────
async function checkHealth() {
  const banner = document.querySelector("#banner");
  try {
    const h = await api("/health", { skipAuth: true });
    const msg = h.ai?.status !== "ok" ? "AI 서버(FastAPI, 8000)에 연결되지 않았습니다. 대화는 AI 서버를 켠 뒤에 쓸 수 있습니다."
      : !h.ai.llm_configured ? "AI 모델 키가 설정되지 않았습니다. 프로젝트 루트 .env 에 OPENAI_API_KEY 를 넣고 AI 서버를 다시 시작하세요."
      : null;
    banner.hidden = !msg;
    banner.textContent = msg || "";
  } catch (e) {
    banner.hidden = false;
    banner.textContent = e.message;
  }
}

// ── 대화 ───────────────────────────────────────────────────
let sessionId = store.get("sessionId") || uid().replace(/-/g, "").slice(0, 12);
store.set("sessionId", sessionId);
document.querySelector("#session-label").textContent = sessionId;
let busy = false;

const WELCOME = document.querySelector("#messages").firstElementChild.cloneNode(true);
document.querySelector("#new-session").addEventListener("click", () => {
  sessionId = uid().replace(/-/g, "").slice(0, 12);
  store.set("sessionId", sessionId);
  document.querySelector("#session-label").textContent = sessionId;
  const welcome = WELCOME.cloneNode(true);
  welcome.querySelectorAll(".example").forEach((b) => b.addEventListener("click", () => { if (!busy) send(b.textContent); }));
  document.querySelector("#messages").replaceChildren(welcome);
});

document.querySelector("#chat-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const input = document.querySelector("#chat-input");
  const message = input.value.trim();
  if (!message || busy) return;
  input.value = "";
  await send(message);
});

async function send(message) {
  if (!auth.accessToken) {
    openAuthDialog("login", "대화와 송금 계획 기능은 로그인 후 이용할 수 있습니다.");
    return;
  }
  const box = document.querySelector("#messages");
  const sendBtn = document.querySelector("#chat-send");
  box.append(el("div", { class: "msg user" }, el("div", { class: "bubble" }, message)));
  const pending = el("div", { class: "msg bot pending" }, el("div", { class: "bubble" }, el("span", { class: "dots" }, "요청을 분석하고 Tool 을 호출하는 중")));
  box.append(pending);
  pending.scrollIntoView({ block: "end" });
  busy = true;
  sendBtn.disabled = true;
  const key = uid();
  try {
    const r = await api("/chat", { method: "POST", body: { message, session_id: sessionId, settings }, headers: { "Idempotency-Key": key } });
    pending.replaceWith(renderAnswer(r));
    const focus = Object.keys(r.insights || {}).map((k) => k.split(":")[1])[0] || r.recommended?.[0]?.symbol;
    if (focus) selectCoin(focus);
    if (r.error?.code === "NO_LLM_KEY" || r.error?.code === "INVALID_LLM_KEY") checkHealth();
  } catch (e) {
    const hint = e.code === "SESSION_BUSY" ? " (앞 질문이 끝난 뒤 다시 보내 주세요)" : e.code === "AI_BUSY" ? " (잠시 후 다시 시도)" : "";
    pending.replaceWith(el("div", { class: "msg bot error" }, el("div", { class: "bubble" }, e.message + hint)));
  } finally {
    busy = false;
    sendBtn.disabled = false;
    box.lastElementChild?.scrollIntoView({ block: "end" });
  }
}

function renderAnswer(r) {
  const wrap = el("div", { class: `msg bot${r.error ? " error" : ""}` }, el("div", { class: "bubble" }, r.answer));
  const c = r.conditions || {};
  const chips = [
    c.direction && DIRECTION[c.direction], c.amount_krw && won(c.amount_krw), c.plan_date,
    c.start_time && `${c.start_time}~${c.end_time || ""}`, c.premium_limit != null && `김프 기준 ${c.premium_limit}%`,
    r.basis?.is_estimated && "현재 시세로 추정", r.replans ? `재계획 ${r.replans}회` : null, `${(r.elapsed_ms / 1000).toFixed(1)}초`,
  ].filter(Boolean);
  const meta = el("div", { class: "meta" }, chips.map((t) => el("span", { class: `chip${String(t).startsWith("재계획") ? " warn" : ""}` }, t)));
  meta.append(verdictChip(r.verdict));
  wrap.append(meta);

  const s = r.schedule;
  if (s) {
    const text = !s.checked ? `일정을 확인하지 못했습니다: ${s.reason}`
      : s.blocked ? `송금 시간대 ${s.window} 가 일정(${s.busy.join(", ")})으로 모두 차 있습니다.`
      : s.conflict ? `일정과 겹침: ${s.busy.join(", ")} → 빈 시간 ${s.free.join(", ")}`
      : `송금 시간대 ${s.window} 에 겹치는 일정 없음 (캘린더 확인)`;
    wrap.append(el("div", { class: `notice${s.conflict || !s.checked ? " warn" : ""}` }, text));
  }

  if (r.recommended?.length) {
    const card = el("div", { class: "card" }, el("div", { class: "muted small" }, `추천 (환율 ${r.basis?.fx?.rate ?? "-"} · ${r.basis?.fx?.source ?? ""} · ${r.basis?.foreign_source ?? ""})`));
    r.recommended.forEach((x) => card.append(renderRec(x, c)));
    if (r.excluded?.length || r.unjudged?.length) {
      card.append(el("details", { class: "excluded" }, el("summary", {}, `제외 ${r.excluded.length}개 · 판단 보류 ${r.unjudged.length}개`),
        el("ul", {}, [...r.excluded, ...r.unjudged].map((x) => el("li", {}, `${x.symbol}: ${x.reason}`)))));
    }
    wrap.append(card);
  }
  for (const [key, res] of Object.entries(r.insights || {})) wrap.append(renderInsight(key, res));
  if (r.documents) wrap.append(renderDocuments(r.documents));
  if (r.saved?.plan) wrap.append(el("div", { class: `notice${r.saved.overlaps.length ? " warn" : ""}` }, savedText(r.saved)));
  wrap.append(renderTrace(r.trace || []));
  return wrap;
}

const INSIGHT_TITLE = { analyze_volatility: "시간대별 변동성", analyze_premium_trend: "김프 추이", technical_indicators: "기술 지표" };
function renderInsight(key, res) {
  const [tool, symbol] = key.split(":");
  const card = el("div", { class: "card insight" }, el("h4", {}, `${symbol} · ${INSIGHT_TITLE[tool] || tool}`));
  if (!res.ok) return card.append(el("div", { class: "muted small" }, `분석하지 못함: ${res.error.message}`)), card;
  const d = res.data;
  let kv = [], bars = null;
  if (tool === "analyze_volatility") {
    kv = [`가장 출렁: ${d.most_volatile_window.window}`, `가장 잠잠: ${d.calmest_window.window}`,
      `하루 변동성 ${d.daily_volatility_pct ?? "-"}%`, `ATR ${d.atr14_pct}%`];
    const top = new Set(d.top_hours.map((h) => parseInt(h.hour, 10)));
    bars = { values: d.hourly_profile.map((p) => p.avg_range_pct), highlight: top, unit: "%", label: "시간대별 평균 변동폭(%)" };
  } else if (tool === "analyze_premium_trend") {
    kv = [`지금 ${d.current_pct}%`, `${d.days}일 평균 ${d.mean_pct}%`, `z ${d.z_score}`, `백분위 ${d.percentile}`, d.level];
    const byHour = Array(24).fill(null);
    d.hourly_profile.forEach((p) => { byHour[p.hour] = p.avg_premium_pct; });
    bars = { values: byHour, highlight: new Set(d.good_hours_bithumb_to_binance.map((h) => h.hour)), unit: "%", digits: 2, relative: true,
      label: "시간대별 평균 김프(%) — 주황: 빗썸→바이낸스로 보내기 좋았던(김프 낮은) 시간" };
  } else if (tool === "technical_indicators") {
    kv = [`RSI ${d.rsi.value} (${d.rsi.label})`, `%B ${d.bollinger.percent_b} · ${d.bollinger.label}`, d.moving_average.label,
      d.volume_spike ? `거래대금 ${d.volume_spike.ratio}배` : null].filter(Boolean);
  }
  card.append(el("div", { class: "kv" }, kv.map((t) => el("span", {}, t))));
  if (bars) {
    const box = el("div", { class: "bars" });
    card.append(el("div", { class: "chart-label" }, bars.label), box);
    requestAnimationFrame(() => barChart(box, bars.values, bars));
  }
  card.append(el("div", { class: "muted small" }, d.source + (d.note ? ` · ${d.note}` : "")));
  return card;
}

function renderDocuments(res) {
  const card = el("div", { class: "card insight" }, el("h4", {}, "근거 문서 (공식 문서 검색)"));
  if (!res.ok) return card.append(el("div", { class: "muted small" }, `${res.error.code}: ${res.error.message}`)), card;
  card.append(el("ol", { class: "docs" }, res.data.results.map((d) => el("li", {},
    el("div", {}, `[${d.n}] `, d.source.startsWith("http") ? el("a", { href: d.source, target: "_blank", rel: "noopener" }, d.title) : d.title),
    el("div", { class: "muted small" }, `${d.source_type} · 수집 ${d.collected_at || "-"} · 관련도 ${d.score}${d.license ? ` · ${d.license}` : ""}`),
    el("details", { class: "small" }, el("summary", {}, "관련 문단"), el("div", { class: "muted" }, d.text))))));
  card.append(el("div", { class: "muted small" }, res.data.note));
  return card;
}

function verdictChip(v) {
  if (!v) return el("span", { class: "chip" }, "점검 판정 불가");
  if (v.status === "경고") return el("span", { class: "chip bad", title: JSON.stringify(v.flags) }, `점검 경고: ${v.flags.map((f) => f.rule).join(", ")}`);
  return el("span", { class: `chip${v.status === "정상" ? "" : " warn"}` }, `점검 ${v.status}`);
}

function renderRec(x, c) {
  const date = el("input", { type: "date", value: c.plan_date || "", required: true });
  const start = el("input", { type: "time", value: c.start_time || "", required: true });
  const end = el("input", { type: "time", value: c.end_time || "", required: true });
  const msg = el("span", { class: "small muted" });
  const save = async (ev) => {
    ev.preventDefault();
    try {
      const result = await api("/plans", { method: "POST", body: {
        title: `${x.symbol} ${DIRECTION[c.direction] || ""} 송금`.trim(), symbol: x.symbol, direction: c.direction || "to_foreign",
        amount_krw: c.amount_krw ?? null, plan_date: date.value, start_time: start.value, end_time: end.value, premium_pct: x.premium_pct } });
      msg.textContent = savedText(result);
    } catch (e) { msg.textContent = e.message; }
  };
  return el("div", { class: "rec" },
    el("span", { class: "sym" }, x.symbol), el("span", {}, `김프 ${pct(x.premium_pct)} · ${x.networks?.join(", ")}`),
    el("span", { class: "small muted" }, x.warnings_checked ? "경보 없음" : "경보 미확인"),
    el("span", { class: "note" }, x.effect_note || ""),
    el("form", { class: "inline-save", onsubmit: save }, date, start, end, el("button", { class: "ghost", type: "submit" }, "계획으로 저장"), msg));
}

function savedText(result) {
  const p = result.plan;
  let t = `#${p.id} ${p.plan_date} ${p.start_time}~${p.end_time} ${p.title} 저장됨.`;
  if (result.overlaps.length) t += ` 같은 날 시간이 겹치는 계획: ${result.overlaps.map((o) => `#${o.id} ${o.title}(${o.start_time}~${o.end_time})`).join(", ")}`;
  return t;
}

function traceLine(e) {
  const p = e.payload;
  switch (e.event) {
    case "step.enter": return { text: `▶ ${STEP_LABEL[p.step] || p.step}` };
    case "plan": return { text: `계획(라운드 ${p.round}): ${p.tools.join(" → ") || "Tool 없음"}` };
    case "tool.call": return { text: `  ↳ ${p.tool}(${Object.entries(p.args).map(([k, v]) => `${k}=${Array.isArray(v) ? (v.length > 3 ? `${v.length}개` : `[${v.join(",")}]`) : v}`).join(", ")})` };
    case "tool.result": return { text: `    ${p.ok ? "성공" : `실패 ${p.code}`} · ${p.duration_ms}ms`, cls: p.ok ? "" : "fail" };
    case "decision":
      if (p.kind === "replan") return { text: `⟳ 재계획 ${p.round}회차 — ${p.reason}`, cls: "replan" };
      if (p.kind === "intent") return { text: `판단: 의도=${p.intent} — ${p.reason}` };
      if (p.kind === "judge") return { text: p.calendar !== undefined ? `판단: 캘린더 등록 ${p.calendar ? "성공" : "실패"}`
        : `판단: 충족 ${p.satisfied} · 제외 ${p.excluded} · 보류 ${p.unjudged}${p.schedule?.conflict ? " · 일정 겹침" : ""}` };
      if (p.kind === "prior_verdict") return { text: `참조: 직전 실행 점검 경고 (${p.flags.map((f) => f.rule).join(", ")})`, cls: "replan" };
      if (p.kind === "error") return { text: `오류: ${p.code}`, cls: "fail" };
      return { text: `${p.kind}: ${p.reason || ""}`, cls: p.kind === "stop" ? "fail" : "" };
    default: return null;
  }
}

function renderTrace(events) {
  const node = document.querySelector("#tpl-trace").content.firstElementChild.cloneNode(true);
  const tools = events.filter((e) => e.event === "tool.call").length;
  node.querySelector("summary").textContent = `실행 과정 (이벤트 ${events.length}개 · Tool 호출 ${tools}회)`;
  const list = node.querySelector(".steps");
  let toolRun = 0;
  for (const e of events) {
    if (e.event === "tool.call" || e.event === "tool.result") {
      toolRun += e.event === "tool.call" ? 1 : 0;
      if (toolRun > 3 && e.payload.ok !== false) continue;
    } else if (toolRun > 3) {
      list.append(el("li", { class: "muted" }, `    … Tool 호출 ${toolRun - 3}회 더`));
      toolRun = 0;
    } else toolRun = 0;
    const line = traceLine(e);
    if (line) list.append(el("li", { class: line.cls || "" }, el("span", { class: "t" }, e.ts.slice(11, 23)), line.text));
  }
  return node;
}

// ── 계획 관리 (MyBatis 동적 검색 · 페이징 포함) ──────────────
const planForm = document.querySelector("#plan-form");
const planNotice = document.querySelector("#plan-notice");
const planPager = document.querySelector("#plan-pager");
let planPage = 1;

function notice(text, warn = false) {
  planNotice.hidden = !text;
  planNotice.className = `notice${warn ? " warn" : ""}`;
  planNotice.textContent = text || "";
}

async function loadPlans(page = planPage) {
  planPage = page;
  const table = document.querySelector("#plan-table");
  if (!auth.accessToken) {
    planPager.hidden = true;
    table.replaceChildren(el("tbody", {}, el("tr", {}, el("td", { class: "muted" }, "로그인하면 내 송금 계획을 조회하고 관리할 수 있습니다."))));
    return;
  }
  const q = new URLSearchParams({ currentPage: String(page), itemsPerPage: "10" });
  const sym = document.querySelector("#filter-symbol").value.trim();
  const dir = document.querySelector("#filter-direction").value;
  const kw = document.querySelector("#filter-keyword").value.trim();
  if (sym) q.set("symbol", sym);
  if (dir) q.set("direction", dir);
  if (kw) q.set("keyword", kw);

  try {
    const pageData = await api(`/plans/search?${q}`);
    const plans = pageData.list || [];
    table.replaceChildren(
      el("thead", {}, el("tr", {}, ["날짜", "시간", "코인", "방향", "금액", "김프", "제목", ""].map((h) => el("th", {}, h)))),
      el("tbody", {}, plans.length ? plans.map((p) => el("tr", {},
        el("td", {}, p.plan_date), el("td", {}, `${p.start_time}~${p.end_time}`), el("td", {}, p.symbol),
        el("td", {}, DIRECTION[p.direction]), el("td", {}, won(p.amount_krw)), el("td", {}, pct(p.premium_pct)), el("td", {}, p.title),
        el("td", { class: "actions" },
          el("button", { class: "ghost", onclick: () => openForm(p) }, "수정"),
          el("button", { class: "ghost", onclick: () => registerCalendar(p) }, "캘린더"),
          el("button", { class: "danger", onclick: () => removePlan(p) }, "삭제")))) :
        el("tr", {}, el("td", { colspan: 8, class: "muted" }, "조건에 맞는 송금 계획이 없습니다."))),
    );
    if (pageData.total_pages > 1) {
      planPager.hidden = false;
      planPager.replaceChildren(
        el("button", { class: "ghost small-btn", disabled: page <= 1, onclick: () => loadPlans(page - 1) }, "이전"),
        el("span", { class: "muted small" }, `${pageData.current_page} / ${pageData.total_pages} (총 ${pageData.total_items}건)`),
        el("button", { class: "ghost small-btn", disabled: page >= pageData.total_pages, onclick: () => loadPlans(page + 1) }, "다음"),
      );
    } else {
      planPager.hidden = true;
    }
  } catch (e) { notice(e.message, true); }
}

document.querySelector("#plan-search-form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  loadPlans(1);
});
document.querySelector("#filter-reset").addEventListener("click", () => {
  document.querySelector("#filter-symbol").value = "";
  document.querySelector("#filter-direction").value = "";
  document.querySelector("#filter-keyword").value = "";
  loadPlans(1);
});

function field(label, input) { return el("label", {}, label, input); }

function openForm(plan = null) {
  if (!auth.accessToken) {
    openAuthDialog("login", "계획을 추가하려면 먼저 로그인해 주세요.");
    return;
  }
  const v = plan || { title: "", symbol: "", direction: "to_foreign", amount_krw: "", plan_date: "", start_time: "", end_time: "", memo: "" };
  const inputs = {
    title: el("input", { value: v.title, required: true, maxlength: 100 }),
    symbol: el("input", { value: v.symbol, required: true, maxlength: 20 }),
    direction: el("select", {}, Object.entries(DIRECTION).map(([k, t]) => el("option", { value: k, selected: k === v.direction }, t))),
    amount_krw: el("input", { type: "number", min: 0, value: v.amount_krw ?? "" }),
    plan_date: el("input", { type: "date", value: v.plan_date, required: true }),
    start_time: el("input", { type: "time", value: v.start_time, required: true }),
    end_time: el("input", { type: "time", value: v.end_time, required: true }),
    memo: el("input", { value: v.memo ?? "", maxlength: 500 }),
  };
  planForm.replaceChildren(
    field("제목", inputs.title), field("코인", inputs.symbol), field("방향", inputs.direction), field("금액(원)", inputs.amount_krw),
    field("날짜", inputs.plan_date), field("시작", inputs.start_time), field("종료", inputs.end_time), field("메모", inputs.memo),
    el("div", { class: "actions" }, el("button", { type: "submit" }, plan ? "수정 저장" : "추가"),
      el("button", { type: "button", class: "ghost", onclick: () => (planForm.hidden = true) }, "닫기")),
  );
  planForm.onsubmit = async (ev) => {
    ev.preventDefault();
    const body = Object.fromEntries(Object.entries(inputs).map(([k, i]) => [k, i.value || null]));
    body.amount_krw = body.amount_krw ? Number(body.amount_krw) : null;
    body.premium_pct = plan?.premium_pct ?? null;
    if (plan) body.version = plan.version;
    try {
      const r = await api(plan ? `/plans/${plan.id}` : "/plans", { method: plan ? "PUT" : "POST", body });
      planForm.hidden = true;
      notice(savedText(r), r.overlaps.length > 0);
    } catch (e) {
      notice(e.message, true);
      if (e.code === "PLAN_CONFLICT") planForm.hidden = true;
    }
    loadPlans();
  };
  planForm.hidden = false;
}

async function registerCalendar(p) {
  try {
    const r = await api("/calendar/events", { method: "POST", body: { plan_id: p.id } });
    if (!r.ok) return notice(`캘린더 등록 실패: ${r.error.message}`, true);
    notice(`${r.data.created ? "캘린더에 등록했습니다" : "이미 캘린더에 있는 계획입니다"}: #${p.id} ${p.title} ${r.data.start.slice(0, 10)} ${r.data.start.slice(11, 16)}~${r.data.end.slice(11, 16)} (${r.data.event_id})`);
  } catch (e) { notice(e.message, true); }
}

async function removePlan(p) {
  try { await api(`/plans/${p.id}`, { method: "DELETE" }); notice(`#${p.id} ${p.title} 을(를) 삭제했습니다.`); }
  catch (e) { notice(e.message, true); }
  loadPlans();
}

document.querySelector("#plan-new").addEventListener("click", () => openForm());

// ── 실행 로그 ───────────────────────────────────────────────
async function loadSessions() {
  const list = document.querySelector("#log-sessions");
  if (!auth.accessToken) {
    list.replaceChildren(el("li", { class: "muted" }, "로그인 후 실행 로그를 볼 수 있습니다."));
    return;
  }
  try {
    const sessions = await api("/logs");
    list.replaceChildren(...(sessions.length ? sessions.map((s) => el("li", { onclick: (ev) => showSession(s.session_id, ev.currentTarget) },
      el("div", {}, el("code", {}, s.session_id), ` · 실행 ${s.runs}회`),
      el("div", { class: "muted" }, (s.first_message || "").slice(0, 40)),
      el("div", { class: "muted" }, `${s.last_at.slice(5, 19).replace("T", " ")} · Tool ${s.tool_calls ?? 0} · 재계획 ${s.replans ?? 0}`,
        s.warnings ? el("span", { class: "chip bad" }, ` 경고 ${s.warnings}`) : null))) :
      [el("li", { class: "muted" }, "실행 로그가 없습니다.")]));
  } catch (e) { list.replaceChildren(el("li", { class: "muted" }, e.message)); }
}

async function showSession(sid, item) {
  document.querySelectorAll(".log-sessions li").forEach((li) => li.classList.toggle("active", li === item));
  const box = document.querySelector("#log-detail");
  try {
    const [events, verdicts] = await Promise.all([api(`/logs/${sid}`), api(`/logs/${sid}/verdicts`).catch(() => [])]);
    box.classList.remove("muted");
    const judged = new Set(verdicts.map((v) => v.run_id));
    const runs = [...new Set(events.map((e) => e.run_id))];
    const vbox = el("div", { class: "card", style: "max-width:none;margin-bottom:10px" }, el("strong", {}, "이상 징후 점검 (로깅 Agent)"),
      el("ul", { class: "small" }, runs.map((run) => {
        const v = verdicts.find((x) => x.run_id === run);
        if (!judged.has(run)) return el("li", {}, `${run}: 판정 불가 (판정 기록 없음 — 로깅 Agent 미연결 또는 진행 중)`);
        const flags = v.flags.length && v.status === "경고" ? ` — ${v.flags.map((f) => `${f.rule}: ${JSON.stringify(f.detail)}`).join(" / ")}` : "";
        return el("li", {}, `${run}: ${v.status}${flags}`,
          v.diagnosis_status !== "없음" ? el("div", { class: "muted" }, `진단(${v.diagnosis_status}): ${v.diagnosis || "-"}`) : null);
      })));
    box.replaceChildren(
      el("div", { class: "section-head" }, el("strong", {}, `세션 ${sid} · 이벤트 ${events.length}개`),
        el("button", { class: "danger", onclick: async () => { await api(`/logs/${sid}`, { method: "DELETE" }).catch(() => {}); box.textContent = "삭제했습니다."; loadSessions(); } }, "로그 삭제")),
      vbox,
      el("table", {}, el("tbody", {}, events.map((e) => el("tr", { class: e.payload.kind === "replan" ? "replan" : "" },
        el("td", {}, e.seq), el("td", {}, e.ts.slice(11, 23)), el("td", {}, e.run_id), el("td", {}, e.event),
        el("td", { class: "p" }, JSON.stringify(e.payload)))))),
    );
  } catch (e) { box.textContent = e.message; }
}

document.querySelector("#logs-refresh").addEventListener("click", loadSessions);

// ── 지표 설정 ───────────────────────────────────────────────
const SETTINGS_DEFAULT = { days: 7, window_hours: 3, interval: "1h", rsi_period: 14, bb_period: 20, bb_k: 2, ma_short: 5, ma_long: 20 };
const SETTINGS_FIELDS = [
  ["days", "분석 기간(일)", "최근 며칠을 볼까요 (1~8)", 1, 8, 1],
  ["window_hours", "변동성 묶음(시간)", "몇 시간 단위로 '가장 출렁인 시간대'를 찾을까요", 1, 12, 1],
  ["rsi_period", "RSI 기간", "보통 14. 작을수록 민감합니다", 2, 50, 1],
  ["bb_period", "볼린저 기간", "보통 20. 평균을 낼 캔들 수", 5, 60, 1],
  ["bb_k", "볼린저 폭", "보통 2. 띠의 너비(표준편차 배수)", 0.5, 4, 0.5],
  ["ma_short", "짧은 이동평균", "보통 5", 2, 59, 1],
  ["ma_long", "긴 이동평균", "보통 20", 3, 60, 1],
];
let settings = (() => { try { return { ...SETTINGS_DEFAULT, ...JSON.parse(localStorage.getItem("settings") || "{}") }; } catch { return { ...SETTINGS_DEFAULT }; } })();

function renderSettings() {
  const form = document.querySelector("#settings-form");
  const inputs = {};
  const fields = SETTINGS_FIELDS.map(([k, label, hint, min, max, step]) => {
    inputs[k] = el("input", { type: "number", min, max, step, value: settings[k], required: true });
    return el("label", {}, label, inputs[k], el("span", { class: "hint" }, hint));
  });
  inputs.interval = el("select", {}, [["1m", "1분봉"], ["30m", "30분봉"], ["1h", "1시간봉"]].map(([v, t]) => el("option", { value: v, selected: v === settings.interval }, t)));
  const save = () => {
    try { localStorage.setItem("settings", JSON.stringify(settings)); } catch { /* 저장 불가 환경 */ }
    form.hidden = true; renderSettings(); loadChart();
  };
  form.replaceChildren(...fields, el("label", {}, "기술 지표 캔들", inputs.interval, el("span", { class: "hint" }, "RSI·볼린저를 몇 분짜리 캔들로 계산할까요")),
    el("div", { class: "actions" }, el("button", { type: "submit" }, "저장"),
      el("button", { type: "button", class: "ghost", onclick: () => { settings = { ...SETTINGS_DEFAULT }; save(); } }, "기본값"),
      el("span", { class: "hint muted" }, "Agent 는 이 값을 바꾸지 않고 그대로 씁니다")));
  form.onsubmit = (ev) => {
    ev.preventDefault();
    const next = { ...settings };
    for (const [k] of SETTINGS_FIELDS) next[k] = Number(inputs[k].value);
    next.interval = inputs.interval.value;
    if (next.ma_short >= next.ma_long) {
      form.querySelector(".err")?.remove();
      form.append(el("div", { class: "err small", style: "grid-column:1/-1;color:var(--bad)" }, "짧은 이동평균은 긴 이동평균보다 작아야 합니다."));
      return;
    }
    settings = next; save();
  };
}
document.querySelector("#settings-btn").addEventListener("click", () => {
  const f = document.querySelector("#settings-form"); f.hidden = !f.hidden;
});

// ── 김프 현황 표 · 차트 (공개 API) ──────────────────────────
let selected = null, period = "24H";

async function loadMarket() {
  const table = document.querySelector("#market-table");
  try {
    const m = await api("/market?limit=20", { skipAuth: true });
    document.querySelector("#market-basis").textContent =
      `${m.basis_time.slice(11, 16)} 기준 · 빗썸 거래대금 상위 20 · 환율 ${m.fx.rate} (${m.fx.source}) · 해외 ${m.foreign_source}`;
    const status = (r) => r.deposit_ok == null ? "?" : `${r.deposit_ok ? "입금" : "입금✕"} ${r.withdrawal_ok ? "출금" : "출금✕"}`;
    table.replaceChildren(
      el("thead", {}, el("tr", {}, ["코인", "김프", "24시간", "빗썸 가격", "입출금", "경보"].map((h) => el("th", {}, h)))),
      el("tbody", {}, m.rows.map((r) => el("tr", { "data-symbol": r.symbol, class: r.symbol === selected ? "sel" : "", onclick: () => selectCoin(r.symbol) },
        el("td", {}, el("strong", {}, r.symbol)),
        el("td", { class: r.premium_pct >= 0 ? "pos" : "neg", title: r.suspect ? "김프가 비정상적으로 커서 이름만 같은 다른 코인일 수 있습니다" : null }, `${r.premium_pct.toFixed(2)}%${r.suspect ? " ?" : ""}`),
        el("td", { class: (r.change_24h ?? 0) >= 0 ? "up" : "down" }, r.change_24h == null ? "-" : `${r.change_24h > 0 ? "+" : ""}${r.change_24h}%`),
        el("td", {}, fmt(r.krw_price)),
        el("td", { class: r.deposit_ok && r.withdrawal_ok ? "" : "pos" }, status(r)),
        el("td", { class: r.warning ? "up" : "muted" }, r.warning == null ? "?" : r.warning ? "경보" : "-")))),
    );
    if (!selected && m.rows.length) selectCoin(m.rows[0].symbol);
  } catch (e) {
    document.querySelector("#market-basis").textContent = e.message;
  }
}

function selectCoin(symbol) {
  selected = symbol.toUpperCase();
  document.querySelectorAll("#market-table tbody tr").forEach((tr) => tr.classList.toggle("sel", tr.dataset.symbol === selected));
  loadChart();
}

async function loadChart() {
  if (!selected) return;
  document.querySelector("#chart-title").textContent = `${selected} · ${{ "1H": "최근 1시간", "24H": "최근 24시간", "7D": "최근 7일" }[period]}`;
  const q = new URLSearchParams({ period, bbPeriod: settings.bb_period, bbK: settings.bb_k, rsiPeriod: settings.rsi_period });
  try {
    const c = await api(`/market/${selected}/chart?${q}`, { skipAuth: true });
    lineChart(document.querySelector("#chart-price"), c.points, { lines: [{ key: "price" }], band: { upper: "bb_upper", lower: "bb_lower" }, label: "가격" });
    lineChart(document.querySelector("#chart-premium"), c.points, { lines: [{ key: "premium", cls: "premium" }], unit: "%", digits: 2,
      refs: [{ y: 0, label: "" }], label: "김프", empty: "바이낸스에 없는 코인이라 김프를 계산할 수 없습니다." });
    lineChart(document.querySelector("#chart-rsi"), c.points, { lines: [{ key: "rsi", cls: "rsi" }], fixed: [0, 100], digits: 0,
      refs: [{ y: 70 }, { y: 30 }], label: "RSI" });
    document.querySelector("#chart-note").textContent = `볼린저 (${settings.bb_period}, ${settings.bb_k}) · RSI ${settings.rsi_period} · ${c.note}`;
  } catch (e) {
    for (const id of ["#chart-price", "#chart-premium", "#chart-rsi"]) document.querySelector(id).textContent = "";
    document.querySelector("#chart-note").textContent = e.message;
  }
}

document.querySelectorAll("#period-seg button").forEach((b) => b.addEventListener("click", () => {
  period = b.dataset.period;
  document.querySelectorAll("#period-seg button").forEach((x) => x.classList.toggle("on", x === b));
  loadChart();
}));
document.querySelectorAll(".example").forEach((b) => b.addEventListener("click", () => { if (!busy) send(b.textContent); }));
window.addEventListener("resize", () => { clearTimeout(window._rz); window._rz = setTimeout(loadChart, 200); });
setInterval(() => { if (!document.querySelector("#view-chat").hidden && !document.hidden) loadMarket(); }, 30000);

renderAuthBar();
renderSettings();
loadMarket();
checkHealth();
