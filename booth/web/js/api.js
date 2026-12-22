// Requests to the booth's own server.

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

export async function request(method, path, body, headers = {}) {
  const isFile = body instanceof Blob;
  let response;
  try {
    response = await fetch(`/api/${path}`, {
      method,
      headers: { ...(body && !isFile ? { 'Content-Type': 'application/json' } : {}), ...headers },
      body: body && !isFile ? JSON.stringify(body) : body,
    });
  } catch {
    throw new ApiError('The booth is restarting. Try again in a moment.', 0);
  }
  if (!response.ok) {
    const answer = await response.json().catch(() => ({}));
    throw new ApiError(answer.error ?? 'Something went wrong. Try again.', response.status);
  }
  const type = response.headers.get('Content-Type') ?? '';
  if (type.startsWith('image/')) return response.blob();
  return response.status === 204 ? null : response.json();
}

// Calls back with the booth's status now and whenever it changes, or with null
// while the booth's server can't be reached.
export function watch(callback) {
  const events = new EventSource('/api/events');
  events.onmessage = (event) => callback(JSON.parse(event.data));
  events.onerror = () => callback(null);
}
