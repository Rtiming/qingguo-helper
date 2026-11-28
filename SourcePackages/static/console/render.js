import {state, view} from "./store.js";

const expiryFormat = new Intl.DateTimeFormat("zh-CN", {
  month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23",
});
const pointsFormat = new Intl.NumberFormat("zh-CN", {maximumFractionDigits: 2});

export function text(element, value) {
  if (element.textContent !== value) element.textContent = value;
}

export function feedback(element, value, error = false) {
  text(element, value);
  element.dataset.state = error ? "error" : "normal";
}

function element(tag, className, label) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (label !== undefined) node.textContent = label;
  return node;
}

function accountFields(record) {
  const status = record.status || "";
  const session = status.match(/^(.*?)\s*登录剩余有效时间[：:]\s*(-?\d+(?:\.\d+)?)/);
  const score = status.match(/今日得分[：:]\s*(\d+(?:\.\d+)?)/);
  const details = record.details;
  const expiry = Number.isFinite(details?.expires_at) ? details.expires_at : null;
  const minutes = expiry === null
    ? (session ? Math.ceil(Number(session[2]) * 60) : null)
    : Math.ceil((expiry - state.snapshotEpoch) / 60);
  let accountState = details?.session === "expired" || details?.session === "logged_out" || (minutes !== null && minutes <= 0)
    ? "expired" : minutes === null ? "unknown" : minutes <= 60 ? "expiring" : "active";
  return {
    uid: String(record.uid),
    name: details?.name || session?.[1].trim() || "账号 " + record.uid,
    expiry,
    minutes,
    state: accountState,
    points: details ? details.points?.today ?? null : score ? Number(score[1]) : null,
    total: details?.points?.total ?? null,
    categories: details?.points?.categories || [],
    learning: details?.learning || null,
  };
}

function formatRemaining(minutes) {
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  return "剩余 " + (hours ? hours + "小时" : "") + (rest ? rest + "分" : "");
}

function formatPoints(value) {
  return value === null ? "—" : pointsFormat.format(value);
}

function accountRow(account) {
  const row = element("li", "account-row");
  const identity = element("div", "account-identity");
  identity.append(
    element("span", "account-name", account.name),
    element("span", "account-id muted", "UID " + account.uid),
  );

  const session = element("div", "account-session");
  const labels = {unknown: "状态待查询", active: "会话有效", expiring: "即将到期", expired: "需要重登"};
  const pill = element("span", "pill", labels[account.state]);
  pill.dataset.state = account.state;
  session.append(pill);
  if (account.learning) {
    const learning = element("span", "muted", account.learning.label);
    learning.dataset.state = account.learning.state;
    session.append(learning);
  }
  if (account.state === "active" || account.state === "expiring") {
    session.append(element("span", "muted", formatRemaining(account.minutes)));
    if (account.expiry !== null) {
      session.append(element("span", "muted", "有效至 " + expiryFormat.format(account.expiry * 1000)));
    }
  }

  const score = element("div", "account-score");
  score.append(
    element("span", "account-points", formatPoints(account.points)),
    element("span", "account-score-label muted", "今日积分"),
  );
  const logout = element("button", "button text-button", "退出");
  logout.type = "button";
  logout.dataset.action = "logout";
  logout.dataset.uid = account.uid;
  logout.setAttribute("aria-label", "退出" + account.name);
  row.append(identity, session, score, logout);
  return row;
}

export function renderAccounts(records) {
  const accounts = records.map(accountFields);
  const signature = JSON.stringify(accounts);
  if (signature === state.lastAccounts) return;
  state.lastAccounts = signature;
  state.visibleAccounts = accounts;
  const activeCount = accounts.filter(account => account.state === "active" || account.state === "expiring").length;
  text(view["account-count"], String(accounts.length));
  text(view["account-summary"], activeCount + "个有效会话");
  view["account-list"].replaceChildren(...accounts.map(accountRow));
  view["account-empty"].hidden = accounts.length !== 0;
  text(view["account-empty"], "暂无账号，可从扫码登录添加。");
  const expiring = accounts.filter(account => account.state === "expiring").length;
  const expired = accounts.filter(account => account.state === "expired").length;
  const reminders = [];
  if (expired) reminders.push(expired + "个账号需要重新扫码");
  if (expiring) reminders.push(expiring + "个账号将在1小时内到期");
  text(view["session-warning-text"], reminders.join("，"));
  view["session-warning"].hidden = reminders.length === 0;
  renderPoints();
}

function remainingPoints(category) {
  return category.earned !== null && category.limit > 0
    ? Math.max(0, category.limit - category.earned) : null;
}

function pointRow(category) {
  const row = element("li", "points-row");
  const label = element("div", "points-label", category.title);
  const remaining = remainingPoints(category);
  const caption = remaining === null ? "进度信息待查询"
    : remaining === 0 ? "已达上限" : "距上限 " + formatPoints(remaining) + " 分";
  label.append(element("small", "muted", caption));
  if (category.capability) {
    const capability = element("small", "capability", category.capability.label);
    capability.dataset.supported = String(category.capability.supported);
    label.append(capability);
  }
  row.append(label);
  if (remaining !== null) {
    const progress = element("progress", "");
    progress.max = category.limit;
    progress.value = Math.min(category.earned, category.limit);
    progress.setAttribute("aria-label", category.title + "积分进度");
    row.append(progress);
  }
  const limit = category.limit !== null ? " / " + formatPoints(category.limit) : "";
  row.append(element("strong", "points-value", formatPoints(category.earned) + limit + " 分"));
  return row;
}

export function renderPoints() {
  const picker = view["points-account"];
  const optionKey = JSON.stringify(state.visibleAccounts.map(({uid, name}) => [uid, name]));
  if (picker.dataset.accounts !== optionKey) {
    picker.dataset.accounts = optionKey;
    picker.replaceChildren(...state.visibleAccounts.map(account => {
      const option = element("option", "", account.name);
      option.value = account.uid;
      return option;
    }));
  }
  const selected = state.visibleAccounts.find(account => account.uid === state.selectedAccount) || state.visibleAccounts[0];
  state.selectedAccount = selected?.uid || "";
  picker.value = state.selectedAccount;
  view["points-account-picker"].hidden = state.visibleAccounts.length < 2;
  text(view["today-points"], formatPoints(selected?.points ?? null));
  text(view["total-points"], formatPoints(selected?.total ?? null));
  const accountLabel = state.visibleAccounts.length > 1 ? selected.name : null;
  text(view["points-summary"], accountLabel || "以平台返回为准");
  text(view["total-summary"], accountLabel || "平台累计记录");

  const categories = selected?.categories || [];
  const shown = state.remainingOnly ? categories.filter(category => remainingPoints(category) > 0) : categories;
  const filter = view["points-filter"];
  filter.hidden = !categories.length;
  filter.setAttribute("aria-pressed", String(state.remainingOnly));
  text(filter, state.remainingOnly ? "显示全部" : "只看未达上限");
  view["points-list"].replaceChildren(...shown.map(pointRow));
  const empty = view["points-empty"];
  empty.hidden = shown.length !== 0;
  if (!selected) text(empty, "扫码登录后可查看积分分类。");
  else if (!categories.length) {
    text(empty, selected.state === "expired" ? "重新扫码后可查看积分分类。" : "当前暂无分类数据，可刷新状态或打开官方积分页。");
  } else text(empty, "当前没有可确认的未达上限项目。");
}

export function renderMessages(messages) {
  const signature = JSON.stringify(messages);
  if (signature === state.lastMessages) return;
  state.lastMessages = signature;
  const items = messages.map(message => {
    const row = element("li", "message-row");
    row.append(element("time", "", message.time), element("span", "", message.text));
    return row;
  });
  view["message-list"].replaceChildren(...items);
  view["message-empty"].hidden = items.length > 0;
}

function appLoginLink(value) {
  if (!value) return "";
  try {
    const url = new URL(value);
    if (url.origin === "https://login.xuexi.cn" && !url.username && !url.password) {
      return "dtxuexi://appclient/page/study_feeds?url=" + encodeURIComponent(url.href);
    }
  } catch {
    return "";
  }
  return "";
}

export function renderLogin(login) {
  state.loginPending = login.pending;
  const busy = state.loginSubmitting || state.loginPending;
  view["add-user"].disabled = busy;
  text(view["add-user"], busy ? "等待扫码…" : "添加用户");
  view["login-code"].hidden = !busy;

  const qr = state.loginPending && /^data:image\/(?:png|jpeg);base64,[A-Za-z0-9+/=]+$/.test(login.qr || "")
    ? login.qr : "";
  const image = view["login-qr"];
  if (qr && image.getAttribute("src") !== qr) image.setAttribute("src", qr);
  if (!qr) image.removeAttribute("src");
  image.hidden = !qr;
  text(view["qr-status"], qr ? "请用学习强国App扫码。" : "正在生成二维码…");

  const appLink = state.loginPending ? appLoginLink(login.url) : "";
  const link = view["login-link"];
  link.hidden = !appLink;
  if (appLink) link.setAttribute("href", appLink);
  else link.removeAttribute("href");
}

export function renderAutoLearn(config) {
  const status = view["auto-learn-status"];
  const button = view["auto-learn-toggle"];
  if (!config) {
    text(status, "定时配置读取失败，稍后刷新再看。");
    return;
  }
  if (config.enabled) {
    text(status, "已开启：每天 " + config.time + " 自动学习" +
      (config.last_run ? "，上次 " + config.last_run : "，还没运行过") +
      (config.next_run ? "，下次 " + config.next_run : "") + "。");
    text(button, "关闭定时学习");
  } else {
    text(status, "已关闭；开启后每天 " + config.time + " 自动学习。");
    text(button, "开启定时学习");
  }
}

export function renderSnapshot(data) {
  text(view.connection, "已连接");
  view.connection.dataset.state = "online";
  view["connection-error"].hidden = true;
  text(view.version, data.version);
  view.version.hidden = !data.version;
  text(view["server-time"], data.time);
  state.snapshotEpoch = data.epoch ?? state.snapshotEpoch;
  text(view["checked-at"], data.checked_at || "—");
  state.autoLearn = data.auto_learn || null;
  renderAutoLearn(data.auto_learn);
  renderAccounts(data.accounts);
  renderMessages(data.messages);
  renderLogin(data.login);
}
