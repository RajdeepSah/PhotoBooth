// The camera. It is only on between open() and close(), and its own light shows it.

let stream = null;
let opening = null;
let openings = 0;

export class CameraError extends Error {}

const problems = {
  NotFoundError: 'The camera is unplugged',
  NotAllowedError: 'The camera is not allowed',
  NotReadableError: 'The camera is busy',
};

export function open() {
  opening ??= start().catch((error) => {
    opening = null;
    throw new CameraError(problems[error.name] ?? 'The camera is not working');
  });
  return opening;
}

async function start() {
  const mine = ++openings;
  if (!navigator.mediaDevices) throw new DOMException('', 'NotAllowedError');
  const got = await navigator.mediaDevices.getUserMedia({
    audio: false,
    video: { width: { ideal: 1920 }, height: { ideal: 1080 }, frameRate: { ideal: 30 } },
  });
  if (mine !== openings) {  // closed again while the camera was starting
    for (const track of got.getTracks()) track.stop();
    throw new DOMException('', 'AbortError');
  }
  stream = got;
  return stream;
}

export function close() {
  for (const track of stream?.getTracks() ?? []) track.stop();
  stream = opening = null;
  openings++;
}

export async function isPresent() {
  const devices = await navigator.mediaDevices?.enumerateDevices().catch(() => []);
  return devices?.some((device) => device.kind === 'videoinput') ?? false;
}

export function onPlugged(callback) {
  navigator.mediaDevices?.addEventListener('devicechange', callback);
}

// The whole frame the camera sees right now, the right way round, as a JPEG.
export async function photograph(video) {
  const canvas = document.createElement('canvas');
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
  if (!canvas.width) throw new CameraError(problems.NotFoundError);
  canvas.getContext('2d').drawImage(video, 0, 0);
  return new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.95));
}
