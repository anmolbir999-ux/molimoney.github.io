// Lightweight resource monitor (Part J hardware view, Part G resource manager). No dependencies, no polling of its own:
// every number is measured only when asked (the page asks every 20 s while the System tab is open), and the slow ones
// are cached – nvidia-smi for 30 s, the data-folder size for 10 minutes.
'use strict';
const os = require('os'), fs = require('fs'), path = require('path'), { execFile } = require('child_process');

let lastCpu = null, lastProc = null;
/** System-wide CPU use since the previous call (0–100). */
function cpuPct() {
  const t = os.cpus().reduce((a, c) => { const x = c.times; a.idle += x.idle; a.all += x.user + x.nice + x.sys + x.idle + x.irq; return a; }, { idle: 0, all: 0 });
  const prev = lastCpu; lastCpu = t;
  if (!prev || t.all === prev.all) return null;
  return Math.max(0, Math.min(100, (1 - (t.idle - prev.idle) / (t.all - prev.all)) * 100));
}
/** This program's own CPU use since the previous call, as % of the whole machine. */
function procPct() {
  const now = process.hrtime.bigint(), u = process.cpuUsage(), prev = lastProc; lastProc = { now, u };
  if (!prev) return null;
  const wall = Number(now - prev.now) / 1e3, used = (u.user - prev.u.user) + (u.system - prev.u.system);
  return wall > 0 ? Math.min(100, (used / wall / os.cpus().length) * 100) : null;
}

let gpu = { at: 0, v: null, pending: false };
/** NVIDIA GPU use and memory (null without an NVIDIA driver). Asynchronous and cached: never blocks the page. */
function gpuInfo() {
  if (!gpu.pending && Date.now() - gpu.at > 30e3) {
    gpu.pending = true;
    execFile('nvidia-smi', ['--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu', '--format=csv,noheader,nounits'], { timeout: 5000, windowsHide: true }, (err, out) => {
      gpu.pending = false; gpu.at = Date.now();
      if (err) { gpu.v = null; return; }
      const [name, util, used, total, temp] = out.trim().split('\n')[0].split(',').map((x) => x.trim());
      gpu.v = { name, util: +util, memUsedMb: +used, memTotalMb: +total, tempC: +temp };
    });
  }
  return gpu.v;
}

let disk = { at: 0, v: null };
function dirSize(dir) {
  let n = 0;
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    try { n += e.isDirectory() ? dirSize(p) : fs.statSync(p).size; } catch (x) { /* file vanished */ }
  }
  return n;
}
/** Size of the data folder and free space on its disk (cached 10 min). */
function diskInfo(DATA) {
  if (Date.now() - disk.at > 600e3) {
    disk.at = Date.now();
    let free = null, total = null;
    try { const s = fs.statfsSync(DATA); free = s.bavail * s.bsize; total = s.blocks * s.bsize; } catch (e) { /* Node < 18.15 */ }
    let data = null; try { data = dirSize(DATA); } catch (e) { /* ignore */ }
    disk.v = { dataMb: data == null ? null : data / 2 ** 20, freeGb: free == null ? null : free / 2 ** 30, totalGb: total == null ? null : total / 2 ** 30 };
  }
  return disk.v;
}

/** One sample of everything (cheap). */
function sample(DATA) {
  const mem = process.memoryUsage();
  return {
    at: new Date().toISOString(), cpus: os.cpus().length, cpuModel: (os.cpus()[0] || {}).model, cpuPct: cpuPct(), procCpuPct: procPct(),
    ramTotalGb: os.totalmem() / 2 ** 30, ramFreeGb: os.freemem() / 2 ** 30, procRssMb: mem.rss / 2 ** 20,
    load1: os.loadavg()[0], gpu: gpuInfo(), disk: diskInfo(DATA), uptimeH: process.uptime() / 3600,
  };
}

/** An independent CPU sampler (its own previous reading), for the resource manager. */
function makeSampler() {
  let lc = null, lp = null;
  return () => {
    const t = os.cpus().reduce((a, c) => { const x = c.times; a.idle += x.idle; a.all += x.user + x.nice + x.sys + x.idle + x.irq; return a; }, { idle: 0, all: 0 });
    const now = process.hrtime.bigint(), u = process.cpuUsage(), pc = lc, pp = lp; lc = t; lp = { now, u };
    if (!pc || t.all === pc.all) return null;
    const sys = (1 - (t.idle - pc.idle) / (t.all - pc.all)) * 100, wall = Number(now - pp.now) / 1e3;
    const own = wall > 0 ? ((u.user - pp.u.user) + (u.system - pp.u.system)) / wall / os.cpus().length * 100 : 0;
    return { sys: Math.max(0, Math.min(100, sys)), own: Math.max(0, Math.min(100, own)), other: Math.max(0, Math.min(100, sys - own)), freeGb: os.freemem() / 2 ** 30 };
  };
}

module.exports = { sample, cpuPct, gpuInfo, diskInfo, makeSampler };
