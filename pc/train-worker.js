/* A training thread: runs training jobs on the past and sends every record back to the main thread (which alone
 * writes files and the shared learning). Started by moli-pc.js – see startPool(). */
'use strict';
process.env.MOLI_WORKER = '1';
const { parentPort } = require('worker_threads');
const M = require('./moli-pc.js');
parentPort.on('message', async (job) => { parentPort.postMessage(await M.trainInWorker(job)); });
