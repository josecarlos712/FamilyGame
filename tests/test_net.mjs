import assert from "node:assert/strict";
import test from "node:test";
import { connect } from "../web/js/net.js";

function setup(t) {
  const sockets = [];
  const messages = [];
  const statuses = [];
  const document = new EventTarget();
  document.visibilityState = "visible";
  class Socket {
    static OPEN = 1;
    static CLOSED = 3;
    readyState = 0;
    sent = [];
    constructor() { sockets.push(this); }
    send(message) { this.sent.push(JSON.parse(message)); }
    close() { this.readyState = 2; }
    finishClose() {
      this.readyState = Socket.CLOSED;
      this.onclose();
    }
    finishOpen() {
      this.readyState = Socket.OPEN;
      this.onopen();
    }
  }
  const globals = { WebSocket: Socket, document, location: { protocol: "http:", host: "localhost" } };
  for (const [name, value] of Object.entries(globals)) {
    const previous = Object.getOwnPropertyDescriptor(globalThis, name);
    Object.defineProperty(globalThis, name, { value, configurable: true });
    t.after(() => {
      if (previous) Object.defineProperty(globalThis, name, previous);
      else delete globalThis[name];
    });
  }
  t.mock.timers.enable({ apis: ["setTimeout"] });
  const net = connect("/ws/phone", {
    onMessage: message => messages.push(message),
    onStatus: status => statuses.push(status),
  });
  return {
    sockets, messages, statuses, net,
    show: () => document.dispatchEvent(new Event("visibilitychange")),
  };
}

test("visibility reconnects once and flushes queued messages on the new socket", t => {
  const { sockets, messages, statuses, net, show } = setup(t);
  sockets[0].finishClose();
  net.send({ type: "answer" });
  net.sendLive({ type: "heartbeat" });
  show();
  show();
  sockets[0].onopen();
  sockets[0].onmessage({ data: '{"type":"obsolete"}' });
  sockets[0].onclose();
  t.mock.timers.tick(1000);
  assert.equal(sockets.length, 2);
  sockets[1].finishOpen();
  sockets[1].onmessage({ data: '{"type":"current"}' });
  assert.deepEqual(messages, [{ type: "current" }]);
  assert.deepEqual(statuses, [false, true]);
  assert.deepEqual(sockets[0].sent, []);
  assert.deepEqual(sockets[1].sent, [{ type: "answer" }]);
});

test("close cancels a pending retry and reopen resumes the connection", t => {
  const { sockets, net, show } = setup(t);
  sockets[0].finishClose();
  net.close();
  show();
  t.mock.timers.tick(1000);
  assert.equal(sockets.length, 1);
  net.reopen();
  assert.equal(sockets.length, 2);
  net.reopen();
  show();
  assert.equal(sockets.length, 2);
  sockets[1].finishClose();
  t.mock.timers.tick(600);
  assert.equal(sockets.length, 3);
  show();
  assert.equal(sockets.length, 3);
});
