export const meta = {
  name: 'run-loop',
  description: 'Drive the Planar execution loop through its agents.'
};
// Order of steps only. Run context, calls and reply fields: references/loop.md, "Workflow handoff"; agentType is the registered planar:<agent>.
const REPLY = {
  type: 'object',
  properties: {
    status: { type: 'string', enum: ['ok', 'done', 'question', 'stopped', 'refused', 'incomplete'] },
    tasks: { type: 'array', items: { type: 'string' } },
    profile: { type: 'object' },
    dispatches: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          task: { type: 'string' },
          role: { type: 'string' },
          focus: { type: 'string' },
          agentType: { type: 'string' },
          model: { type: 'string' },
          effort: { type: 'string' },
          packet: { type: 'string' },
          startRecord: { type: ['string', 'null'] },
          prompt: { type: 'string' }
        },
        required: ['task', 'role', 'agentType', 'prompt']
      }
    },
    task: { type: 'string' },
    step: { type: 'string' },
    question: { type: 'string' },
    reason: { type: 'string' }
  },
  required: ['status']
};

const incomplete = (task, step) => ({ status: 'incomplete', task, step });
const goesOn = reply => reply.status === 'ok';

// One bookkeeping step, one orchestrator call. A null, a thrown error and a
// reply that does not match the schema are each an incomplete step.
async function call(step, task, extra) {
  try {
    const reply = await agent(JSON.stringify({ context: args, step, task, ...extra }), {
      ...args.driverOptions,
      agentType: 'planar:orchestrator',
      schema: REPLY,
      label: step + ' ' + task
    });
    if (!reply || typeof reply !== 'object' || !REPLY.properties.status.enum.includes(reply.status)) {
      return incomplete(task, step);
    }
    if (goesOn(reply)) {
      const strings = v => Array.isArray(v) && v.every(x => typeof x === 'string');
      if (reply.tasks !== undefined && !strings(reply.tasks)) return incomplete(task, step);
      if (reply.dispatches !== undefined) {
        const entry = d => d && typeof d === 'object' && ['task', 'role', 'agentType', 'prompt'].every(k => typeof d[k] === 'string');
        if (!Array.isArray(reply.dispatches) || !reply.dispatches.every(entry)) return incomplete(task, step);
      }
    }
    return reply;
  } catch (e) {
    return incomplete(task, step);
  }
}

// One wave of task-step dispatches: all start together, all return before any
// is recorded. A dispatch that fails gives null.
async function wave(dispatches) {
  const results = await parallel(dispatches.map(d => async () => {
    const options = { agentType: d.agentType.startsWith('planar:') ? d.agentType : 'planar:' + d.agentType, label: d.role + ' ' + d.task };
    if (d.model) options.model = d.model;
    if (d.effort) options.effort = d.effort;
    return agent(d.prompt, options);
  }));
  return dispatches.map((d, i) => ({
    dispatch: d,
    result: results[i] === undefined ? null : results[i],
    dispatchedAs: d.model || 'unavailable',
    dispatchedEffort: d.effort || 'unavailable'
  }));
}

// Prepare, dispatch and record one stage. Returns { terminal } or { tasks }.
async function stage(name, tasks, absent) {
  const prep = await call('prepare-' + name, 'run', { tasks });
  if (!goesOn(prep)) return { terminal: prep };
  const dispatches = prep.dispatches || [];
  const live = prep.tasks || (absent === undefined ? tasks : absent);
  if (dispatches.length === 0) return { tasks: live };
  const done = await wave(dispatches);
  let missing = null;
  for (const w of done) {
    if (w.result === null || w.result === undefined) {
      if (!missing) missing = incomplete(w.dispatch.task, 'dispatch-' + name);
      continue;
    }
    const rec = await call('record-' + name, w.dispatch.task, {
      focus: w.dispatch.focus,
      result: w.result,
      dispatchedAs: w.dispatchedAs,
      dispatchedEffort: w.dispatchedEffort
    });
    if (!goesOn(rec)) return { terminal: rec };
  }
  if (missing) return { terminal: missing };
  return { tasks: live };
}

// Steps 9 to 11 are the review stage; settle each task of the round after step 12.
async function settle(tasks, pending) {
  for (const t of tasks) {
    const rec = await call('settle', t, {});
    if (rec.status === 'question') pending.push(rec);
    else if (!goesOn(rec)) return rec;
  }
  return null;
}

const boot = await call('bootstrap', 'run', {});
if (!goesOn(boot)) return boot;
let first = boot.tasks || [];

let r = await stage('plan', first);
if (r.terminal) return r.terminal;

for (;;) {
  let tasks = first;
  if (first === null) {
    const form = await call('form-round', 'run', {});
    if (!goesOn(form)) {
      if (form.status !== 'done') return form;
      break;
    }
    tasks = form.tasks || [];
  }
  first = null;
  if (tasks.length === 0) break;
  const round = tasks;
  const pending = [];

  const start = await call('start-tasks', 'run', { tasks: round });
  if (!goesOn(start)) return start;
  r = await stage('replan', start.tasks || round);
  if (r.terminal) return r.terminal;
  r = await stage('map', r.tasks);
  if (r.terminal) return r.terminal;
  r = await stage('worker', r.tasks);
  if (r.terminal) return r.terminal;
  r = await stage('checks', r.tasks);
  if (r.terminal) return r.terminal;
  const found = await call('find-unattributed', 'run', { tasks: r.tasks });
  if (!goesOn(found)) return found;
  r = await stage('review', found.tasks || r.tasks);
  if (r.terminal) return r.terminal;
  const clean = await call('settle-unattributed', 'run', { tasks: round });
  if (!goesOn(clean)) return clean;
  let end = await settle(round, pending);
  if (end) return end;

  r = await stage('rerun', round, []);
  if (r.terminal) return r.terminal;
  if (r.tasks.length > 0) {
    const rerun = r.tasks;
    r = await stage('review', rerun);
    if (r.terminal) return r.terminal;
    end = await settle(rerun, pending);
    if (end) return end;
  }
  if (pending.length > 0) return pending[0];
}

r = await stage('final', []);
if (r.terminal) return r.terminal;
return await call('finish', 'run', {});
