import { BUTTONS, RECONNECT } from './settings.js';

/**
 * Keeps one WebSocket open to the server and reconnects by itself.
 * `onStatus` gets "connecting", "online" or "offline".
 */
export function connect({ onMessage, onStatus }) {
  const scheme = location.protocol === 'https:' ? 'wss' : 'ws';
  const url = `${scheme}://${location.host}/ws`;
  let socket = null;
  let delay = RECONNECT.firstDelayMs;
  let lastRef = 0;
  const waiting = new Map(); // requests without an answer yet: ref -> function that ends the wait

  function open() {
    socket = new WebSocket(url);
    socket.onmessage = (event) => {
      const message = JSON.parse(event.data);
      // We are only really online once the first full picture has arrived.
      if (message.type === 'snapshot') {
        delay = RECONNECT.firstDelayMs;
        onStatus('online');
      }
      waiting.get(message.ref)?.(message.type === 'done' ? 'done' : 'refused');
      onMessage(message);
    };
    socket.onclose = () => {
      onStatus('offline');
      for (const finish of [...waiting.values()]) finish('offline');
      setTimeout(open, delay);
      // Wait a little longer after each failure, so we do not hammer a stopped server.
      delay = Math.min(delay * 2, RECONNECT.maxDelayMs);
    };
  }

  onStatus('connecting');
  open();

  function send(message) {
    if (socket?.readyState !== WebSocket.OPEN) return false;
    socket.send(JSON.stringify(message));
    return true;
  }

  /** Send and wait for the answer: "done", "refused", "offline" or "timeout". */
  function request(message) {
    const ref = ++lastRef;
    return new Promise((resolve) => {
      if (!send({ ...message, ref })) {
        resolve('offline');
        return;
      }
      const timer = setTimeout(() => finish('timeout'), BUTTONS.answerTimeoutMs);
      const finish = (result) => {
        clearTimeout(timer);
        waiting.delete(ref);
        resolve(result);
      };
      waiting.set(ref, finish);
    });
  }

  return { send, request };
}
