export async function request(path, {method = "GET", timeout = 7000, body = null} = {}) {
  const controller = new AbortController();
  const options = {method, cache: "no-store", signal: controller.signal};
  if (body !== null) {
    options.body = body;
    options.headers = {"Content-Type": "application/json"};
  }
  const timer = timeout ? window.setTimeout(() => controller.abort(), timeout) : null;
  try {
    const response = await fetch(path, options);
    const payload = await response.json().catch(() => ({}));
    if (!response.ok || payload.code !== 200) {
      throw new Error(payload.msg || "服务暂时不可用，请稍后重试。");
    }
    return payload.data;
  } catch (error) {
    if (error.name === "AbortError") throw new Error("请求超时，请稍后重试。");
    if (error instanceof TypeError) throw new Error("无法连接到服务，请检查网络。");
    throw error;
  } finally {
    window.clearTimeout(timer);
  }
}
