// WebSocket with automatic reconnection.
import { syncClock } from "./ui.js";

export function connect(path, { onMessage, onStatus }) {
  let ws = null;
  let retry = 0;
  let retryTimer = null;
  let queue = [];
  let closedByUs = false;

  function cancelRetry() {
    clearTimeout(retryTimer);
    retryTimer = null;
  }

  function open() {
    if (closedByUs || (ws && ws.readyState !== WebSocket.CLOSED)) return;
    cancelRetry();
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const socket = new WebSocket(`${proto}://${location.host}${path}`);
    ws = socket;
    socket.onopen = () => {
      if (ws !== socket || closedByUs || socket.readyState !== WebSocket.OPEN) return;
      retry = 0;
      onStatus?.(true);
      if (ws !== socket || closedByUs || socket.readyState !== WebSocket.OPEN) return;
      for (const m of queue) socket.send(m);
      queue = [];
    };
    socket.onmessage = (ev) => {
      if (ws !== socket || closedByUs || socket.readyState !== WebSocket.OPEN) return;
      let msg;
      try { msg = JSON.parse(ev.data); } catch { return; }
      if (msg.now) syncClock(msg.now);
      onMessage(msg);
    };
    socket.onclose = () => {
      if (ws !== socket) return;
      ws = null;
      if (!closedByUs) {
        retry = Math.min(retry + 1, 6);
        retryTimer = setTimeout(open, 300 * retry);
      }
      onStatus?.(false);
    };
  }

  // Phones sleep: reconnect as soon as the page is visible again.
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") open();
  });

  open();
  return {
    send(obj) {
      const text = JSON.stringify(obj);
      if (ws && ws.readyState === 1) ws.send(text);
      else queue.push(text);
    },
    /** Send only if the socket is open (heartbeats must not pile up while offline). */
    sendLive(obj) { if (ws && ws.readyState === 1) ws.send(JSON.stringify(obj)); },
    reopen() {
      closedByUs = false;
      if (!ws || ws.readyState === WebSocket.CLOSED) open();
      else ws.close();
    },
    close() {
      closedByUs = true;
      cancelRetry();
      ws?.close();
    },
  };
}
