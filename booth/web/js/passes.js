// Shows a sheet being printed the way a dye-sub printer does it: the whole
// picture in yellow, then again in magenta and in cyan, then a clear coat.

const PASSES = ['yellow', 'magenta', 'cyan', 'coating'];

export class Passes {
  constructor(canvas, picture) {
    this.canvas = canvas;
    this.stage = null;
    this.since = 0;
    this.passSeconds = 10;
    this.layers = null;
    this.running = true;
    createImageBitmap(picture).then((image) => {
      this.layers = separate(image);
      canvas.width = image.width;
      canvas.height = image.height;
      this.draw();
    });
  }

  update(stage, sheetSeconds) {
    this.passSeconds = sheetSeconds / 5;
    if (stage === this.stage) return;
    this.stage = stage;
    this.since = performance.now();
  }

  stop() {
    this.running = false;
  }

  draw() {
    if (!this.running) return;
    const { canvas, layers } = this;
    const context = canvas.getContext('2d');
    const pass = PASSES.indexOf(this.stage);
    const done = Math.min((performance.now() - this.since) / 1000 / this.passSeconds, 1);
    context.fillStyle = '#fff';
    context.fillRect(0, 0, canvas.width, canvas.height);
    if (!this.stage) {  // nothing is moving yet: a faint picture of what is to come
      context.globalAlpha = 0.3;
      context.drawImage(layers[2], 0, 0);
      context.globalAlpha = 1;
    }
    if (pass > 0) context.drawImage(layers[pass - 1], 0, 0);
    if (pass >= 0) {
      const along = Math.max(Math.round(canvas.width * done), 1);
      context.drawImage(layers[pass], 0, 0, along, canvas.height, 0, 0, along, canvas.height);
      if (done < 1) {
        context.fillStyle = ['#FFC52E', '#E5338A', '#17A7D6', '#FFFFFF'][pass];
        context.fillRect(along - 3, 0, 6, canvas.height);
      }
    }
    requestAnimationFrame(() => this.draw());
  }
}

// What the paper looks like after each pass. Yellow dye holds back blue light,
// magenta holds back green and cyan holds back red.
function separate(image) {
  const canvas = new OffscreenCanvas(image.width, image.height);
  const context = canvas.getContext('2d', { willReadFrequently: true });
  context.drawImage(image, 0, 0);
  const full = context.getImageData(0, 0, image.width, image.height);
  const layer = (hiddenChannels) => {
    const data = new ImageData(new Uint8ClampedArray(full.data), full.width, full.height);
    for (let i = 0; i < data.data.length; i += 4) {
      for (const channel of hiddenChannels) data.data[i + channel] = 255;
    }
    const out = new OffscreenCanvas(image.width, image.height);
    out.getContext('2d').putImageData(data, 0, 0);
    return out;
  };
  const coated = layer([]);
  const shine = coated.getContext('2d');
  const light = shine.createLinearGradient(0, 0, image.width, image.height);
  light.addColorStop(0.35, 'rgba(255,255,255,0)');
  light.addColorStop(0.5, 'rgba(255,255,255,.28)');
  light.addColorStop(0.65, 'rgba(255,255,255,0)');
  shine.fillStyle = light;
  shine.fillRect(0, 0, image.width, image.height);
  return [layer([0, 1]), layer([0]), layer([]), coated];
}
