/**
 * AKASHA Prototype 2 - Tactical Vector Radar & Dynamic Oscilloscope Canvas
 * Industrial deep-tech grid with scanning radar sweep and interactive waveform
 * Distinct from particle constellation: zero floating dots.
 */

(function () {
  const canvas = document.getElementById('bg-canvas');
  if (!canvas) return;

  const ctx = canvas.getContext('2d');
  let width, height;
  let mouse = { x: -1000, y: -1000, active: false };
  let scanAngle = 0;
  let waveOffset = 0;

  function resize() {
    width = canvas.width = window.innerWidth;
    height = canvas.height = window.innerHeight;
  }

  window.addEventListener('resize', resize);
  resize();

  window.addEventListener('mousemove', (e) => {
    mouse.x = e.clientX;
    mouse.y = e.clientY;
    mouse.active = true;
  });

  window.addEventListener('mouseleave', () => {
    mouse.active = false;
  });

  // Draw tactical background grid with subtle crosshair intersections
  function drawGrid() {
    const gridSize = 48;
    ctx.strokeStyle = 'rgba(255, 255, 255, 0.025)';
    ctx.lineWidth = 1;

    // Vertical lines
    for (let x = 0; x <= width; x += gridSize) {
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, height);
      ctx.stroke();
    }

    // Horizontal lines
    for (let y = 0; y <= height; y += gridSize) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(width, y);
      ctx.stroke();
    }

    // Intersection crosshairs
    const step = gridSize * 2;
    for (let x = step; x < width; x += step) {
      for (let y = step; y < height; y += step) {
        ctx.strokeStyle = 'rgba(0, 245, 160, 0.06)';
        ctx.beginPath();
        ctx.moveTo(x - 3, y);
        ctx.lineTo(x + 3, y);
        ctx.moveTo(x, y - 3);
        ctx.lineTo(x, y + 3);
        ctx.stroke();
      }
    }
  }

  // Draw scanning radar beam centered on the top-right / hero viewport
  function drawRadarSweep() {
    scanAngle += 0.008;
    const originX = width * 0.82;
    const originY = height * 0.38;
    const radius = Math.min(width, height) * 0.45;

    // Subtle radar circles
    ctx.lineWidth = 1;
    for (let r = radius * 0.25; r <= radius; r += radius * 0.25) {
      ctx.strokeStyle = 'rgba(0, 245, 160, 0.04)';
      ctx.beginPath();
      ctx.arc(originX, originY, r, 0, Math.PI * 2);
      ctx.stroke();
    }

    // Sweep cone
    const gradient = ctx.createConicGradient(scanAngle, originX, originY);
    gradient.addColorStop(0, 'rgba(0, 245, 160, 0.12)');
    gradient.addColorStop(0.1, 'rgba(0, 210, 255, 0.03)');
    gradient.addColorStop(0.2, 'transparent');
    gradient.addColorStop(1, 'transparent');

    ctx.save();
    ctx.beginPath();
    ctx.arc(originX, originY, radius, 0, Math.PI * 2);
    ctx.fillStyle = gradient;
    ctx.fill();
    ctx.restore();

    // Radar scan needle
    ctx.strokeStyle = 'rgba(0, 245, 160, 0.25)';
    ctx.lineWidth = 1.2;
    ctx.beginPath();
    ctx.moveTo(originX, originY);
    ctx.lineTo(originX + Math.cos(scanAngle) * radius, originY + Math.sin(scanAngle) * radius);
    ctx.stroke();
  }

  // Draw interactive digital neural waveform oscilloscope at bottom
  function drawOscilloscope() {
    waveOffset += 0.03;
    const baseY = height * 0.88;
    const amplitude = mouse.active ? 24 : 14;

    ctx.lineWidth = 1.5;
    ctx.strokeStyle = 'rgba(0, 245, 160, 0.18)';
    ctx.beginPath();

    for (let x = 0; x < width; x += 4) {
      const mouseInfluence = mouse.active ? Math.max(0, 1 - Math.abs(mouse.x - x) / 250) : 0;
      const boost = 1 + mouseInfluence * 2.5;
      const y = baseY + Math.sin(x * 0.008 + waveOffset) * amplitude * boost 
                      + Math.sin(x * 0.02 - waveOffset * 0.7) * (amplitude * 0.35);

      if (x === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();

    // Secondary cyan harmonic line
    ctx.lineWidth = 1;
    ctx.strokeStyle = 'rgba(0, 210, 255, 0.12)';
    ctx.beginPath();
    for (let x = 0; x < width; x += 6) {
      const y = (baseY + 12) + Math.cos(x * 0.009 - waveOffset * 0.8) * (amplitude * 0.7);
      if (x === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();
  }

  // Draw subtle mouse targeting reticle when active
  function drawTargetingCrosshair() {
    if (!mouse.active) return;

    ctx.strokeStyle = 'rgba(0, 245, 160, 0.35)';
    ctx.lineWidth = 1;

    // Crosshairs
    const size = 14;
    ctx.beginPath();
    ctx.moveTo(mouse.x - size, mouse.y);
    ctx.lineTo(mouse.x + size, mouse.y);
    ctx.moveTo(mouse.x, mouse.y - size);
    ctx.lineTo(mouse.x, mouse.y + size);
    ctx.stroke();

    // Small boundary box
    ctx.strokeRect(mouse.x - 22, mouse.y - 22, 44, 44);

    // Coordinate telemetry text
    ctx.font = '10px "JetBrains Mono", monospace';
    ctx.fillStyle = 'rgba(0, 245, 160, 0.6)';
    ctx.fillText(`LOC: [${Math.round(mouse.x)}, ${Math.round(mouse.y)}]`, mouse.x + 28, mouse.y - 10);
    ctx.fillText('GPU: CUDA:0 AIRGAP', mouse.x + 28, mouse.y + 4);
  }

  function render() {
    ctx.clearRect(0, 0, width, height);
    drawGrid();
    drawRadarSweep();
    drawOscilloscope();
    drawTargetingCrosshair();
    requestAnimationFrame(render);
  }

  render();
})();
