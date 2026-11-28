export const view = Object.fromEntries([
  "connection", "version", "connection-error", "learn-all", "refresh-button",
  "account-count", "account-summary", "today-points", "points-summary", "total-points", "total-summary",
  "points-account-picker", "points-account", "points-filter", "points-list", "points-empty",
  "session-warning", "session-warning-text", "action-feedback",
  "checked-at", "server-time", "account-list", "account-empty",
  "add-user", "login-feedback", "login-code", "login-qr", "qr-status", "login-link",
  "update-button", "update-note", "message-list", "message-empty",
  "auto-learn-status", "auto-learn-toggle",
].map(id => [id, document.getElementById(id)]));

export const state = {
  snapshotRequest: null,
  pollTimer: null,
  lastAccounts: null,
  lastMessages: null,
  refreshOnOpen: true,
  loginPending: false,
  loginSubmitting: false,
  snapshotEpoch: Math.floor(Date.now() / 1000),
  visibleAccounts: [],
  selectedAccount: "",
  remainingOnly: false,
  autoLearn: null,
};
