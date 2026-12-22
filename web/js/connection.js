import { RECONNECT } from './settings.js';

/**
 * Keeps one WebSocket open to the server and reconnects by itself.
 * `onStatus` gets "connecting", "online" or "offline".
 */
export function connect({ onMessage, onStatus }) {
  const scheme = location.protocol === 'https:' ? 'wss' : 'ws';
  const url = `${scheme}://${location.host}/ws`;
  let socket = null;
  let delay = RECONNECT.firstDelayMs;

  function open() {
    socket = new WebSocket(url);
    socket.onmessage = (event) => {
      const message = JSON.parse(event.data);
      // We are only really online once the first full picture has arrived.
      if (message.type === 'snapshot') {
        delay = RECONNECT.firstDelayMs;
        onStatus('online');
      }
      onMessage(message);
    };
    socket.onclose = () => {
      onStatus('offline');
      setTimeout(open, delay);
      // Wait a little longer after each failure, so we do not hammer a stopped server.
      delay = Math.min(delay * 2, RECONNECT.maxDelayMs);
    };
  }

  onStatus('connecting');
  open();

  return {
    send(message) {
      if (socket?.readyState !== WebSocket.OPEN) return false;
      socket.send(JSON.stringify(message));
      return true;
    },
  };
}
