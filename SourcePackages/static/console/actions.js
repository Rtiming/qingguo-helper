import {request} from "./api.js";
import {state, view} from "./store.js";
import {
  feedback, renderAccounts, renderAutoLearn, renderLogin, renderPoints, renderSnapshot, text,
} from "./render.js";

export function readSnapshot() {
  if (state.snapshotRequest) return state.snapshotRequest;
  state.snapshotRequest = request("/api/console").then(data => {
    renderSnapshot(data);
    return data;
  }).catch(error => {
    text(view.connection, "连接中断");
    view.connection.dataset.state = "offline";
    feedback(view["connection-error"], error.message, true);
    view["connection-error"].hidden = false;
    return null;
  }).finally(() => {
    state.snapshotRequest = null;
  });
  return state.snapshotRequest;
}

export function schedulePoll() {
  window.clearTimeout(state.pollTimer);
  if (!document.hidden) {
    state.pollTimer = window.setTimeout(poll, state.loginSubmitting || state.loginPending ? 1200 : 10000);
  }
}

export async function poll() {
  const data = await readSnapshot();
  if (data && state.refreshOnOpen) {
    state.refreshOnOpen = false;
    if (!data.checked_at && !data.login.pending) void refreshAccounts();
  }
  schedulePoll();
}

async function refreshAccounts() {
  const button = view["refresh-button"];
  if (button.disabled) return;
  button.disabled = true;
  feedback(view["action-feedback"], "正在查询状态和积分…");
  try {
    const accounts = await request("/api/console/refresh", {method: "POST", timeout: 15000});
    renderAccounts(accounts);
    await readSnapshot();
    if (!accounts.length) feedback(view["action-feedback"], "可以先扫码添加账号。");
    else if (accounts.some(account => account.details?.session === "active" && !account.details.points)) {
      feedback(view["action-feedback"], "会话状态已更新，部分积分暂不可读取。", true);
    } else feedback(view["action-feedback"], "状态已更新。");
  } catch (error) {
    feedback(view["action-feedback"], error.message, true);
  } finally {
    button.disabled = false;
  }
}

async function learnAll() {
  const button = view["learn-all"];
  if (button.disabled) return;
  button.disabled = true;
  feedback(view["action-feedback"], "正在检查可学习账号…");
  try {
    const result = await request("/api/learn", {timeout: 15000});
    feedback(view["action-feedback"], result);
    await readSnapshot();
  } catch (error) {
    feedback(view["action-feedback"], error.message, true);
  } finally {
    button.disabled = false;
  }
}

async function addAccount() {
  if (state.loginPending || state.loginSubmitting) return;
  state.loginSubmitting = true;
  renderLogin({pending: false});
  feedback(view["login-feedback"], "");
  schedulePoll();
  try {
    const result = await request("/api/add", {timeout: 0});
    feedback(view["login-feedback"], result);
  } catch (error) {
    feedback(view["login-feedback"], error.message, true);
  } finally {
    state.loginSubmitting = false;
    renderLogin({pending: false});
    await poll();
  }
}

async function logoutAccount(uid, button) {
  button.disabled = true;
  try {
    await request("/api/remove_cookie/" + encodeURIComponent(uid), {method: "POST"});
    await readSnapshot();
    feedback(view["action-feedback"], "已退出账号。");
  } catch (error) {
    feedback(view["action-feedback"], error.message, true);
  } finally {
    button.disabled = false;
  }
}

async function toggleUpdate() {
  const note = view["update-note"];
  note.hidden = !note.hidden;
  view["update-button"].setAttribute("aria-expanded", String(!note.hidden));
  if (note.hidden) return;
  feedback(note, "正在读取更新说明…");
  try {
    feedback(note, await request("/api/update"));
  } catch (error) {
    feedback(note, error.message, true);
  }
}

async function toggleAutoLearn(button) {
  if (button.disabled) return;
  button.disabled = true;
  try {
    const next = !(state.autoLearn && state.autoLearn.enabled);
    const data = await request("/api/auto_learn", {
      method: "POST", body: JSON.stringify({enabled: next}), timeout: 10000,
    });
    state.autoLearn = data;
    renderAutoLearn(data);
    feedback(view["action-feedback"], next ? "已开启每日自动学习。" : "已关闭每日自动学习。");
  } catch (error) {
    feedback(view["action-feedback"], error.message, true);
  } finally {
    button.disabled = false;
  }
}

export const ACTIONS = {
  "refresh-accounts": refreshAccounts,
  "learn-all": learnAll,
  "add-account": addAccount,
  "logout": ({uid, button}) => logoutAccount(uid, button),
  "toggle-update": toggleUpdate,
  "toggle-auto-learn": ({button}) => toggleAutoLearn(button),
  "toggle-remaining": () => {
    state.remainingOnly = !state.remainingOnly;
    renderPoints();
  },
  "select-account": ({value}) => {
    state.selectedAccount = value;
    renderPoints();
  },
};
