import {ACTIONS, poll} from "./console/actions.js";
import {state} from "./console/store.js";

function dispatch(event) {
  const target = event.target.closest("[data-action]");
  if (!target) return;
  const action = ACTIONS[target.dataset.action];
  if (!action) return;
  event.preventDefault();
  void action({uid: target.dataset.uid, value: target.value, button: target});
}

document.addEventListener("click", dispatch);
document.addEventListener("change", event => {
  if (event.target.matches("select[data-action]")) dispatch(event);
});
document.addEventListener("visibilitychange", () => {
  window.clearTimeout(state.pollTimer);
  if (!document.hidden) void poll();
});
void poll();
